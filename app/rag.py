"""Document reading, chunking and search.

The business documents live in Chroma. Websites from Try mode are searched in
memory instead: with many collections open, Chroma 1.5.9 can lose access to a
small collection until restart, which would break the main chatbot.
"""
from __future__ import annotations

import hashlib
import io
import logging
import re
import threading
import uuid
from pathlib import Path

import chromadb
import numpy as np
from chromadb.config import Settings as ChromaSettings
from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

from . import db
from .config import DATA, KNOWLEDGE, MODEL, UPLOADS

log = logging.getLogger("rag")
CHUNK = 750
MAX_TEXT = 300_000
MAX_PAGES = 100
MIN_SCORE = 0.2
STOP = set("a an and are at be by can do does for from have how i in is it me my of on or our the there to "
           "we what when where which who will with you your much many offer get any this that".split())

_chroma = None
_embed = None
_lock = threading.RLock()
_temporary: dict[str, dict[str, tuple]] = {}  # workspace > document > (vectors, texts, metas)


class BadDocument(Exception):
    """Message is safe to show to the person who uploaded the file."""


def _db():
    global _chroma, _embed
    with _lock:
        if _chroma is None:
            DATA.mkdir(parents=True, exist_ok=True)
            _chroma = chromadb.PersistentClient(
                path=str(DATA / "chroma"), settings=ChromaSettings(anonymized_telemetry=False))
            if (MODEL / "onnx" / "model.onnx").exists():
                ONNXMiniLM_L6_V2.DOWNLOAD_PATH = MODEL
            _embed = ONNXMiniLM_L6_V2(preferred_providers=["CPUExecutionProvider"])
        return _chroma


def _collection():
    return _db().get_or_create_collection("documents", embedding_function=_embed, metadata={"hnsw:space": "cosine"})


def _vectors(texts: list[str]) -> np.ndarray:
    _db()  # makes sure the model is loaded
    found = np.asarray(_embed(texts), dtype=np.float32)
    return found / np.maximum(np.linalg.norm(found, axis=1, keepdims=True), 1e-9)


# ---------- reading ----------

def read_text(name: str, raw: bytes) -> list[tuple[str, str]]:
    """Return (section, text) pairs from a PDF, TXT or MD file."""
    kind = Path(name).suffix.lower()
    if kind == ".pdf":
        if not raw.startswith(b"%PDF-"):
            raise BadDocument("This file is named .pdf but is not a PDF.")
        from pypdf import PdfReader
        try:
            reader = PdfReader(io.BytesIO(raw))
            if reader.is_encrypted:
                raise BadDocument("This PDF has a password. Remove it and upload again.")
            if len(reader.pages) > MAX_PAGES:
                raise BadDocument(f"This PDF has more than {MAX_PAGES} pages. Split it and upload the parts.")
            pages = [(f"Page {i}", page.extract_text() or "") for i, page in enumerate(reader.pages, 1)]
        except BadDocument:
            raise
        except Exception as error:
            log.warning("PDF could not be read: %s", type(error).__name__)
            raise BadDocument("This PDF could not be read. It may be damaged.") from error
        if sum(len(t.strip()) for _, t in pages) < 20:
            raise BadDocument("No text found in this PDF. Scanned pages need text recognition first.")
        return pages
    if kind not in (".txt", ".md"):
        raise BadDocument("Only PDF, TXT and MD files are supported.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise BadDocument("This file is not UTF-8 text. Save it as UTF-8 and upload again.") from None
    if "\x00" in text:
        raise BadDocument("This file does not contain plain text.")
    if len(text.strip()) < 20:
        raise BadDocument("This file is empty or too short to use.")
    return split_headings(text)


def split_headings(text: str) -> list[tuple[str, str]]:
    sections, title, lines = [], "", []
    for line in text.replace("\r\n", "\n").split("\n"):
        heading = re.match(r"#{1,4}\s+(.+)", line)
        if heading:
            sections.append((title, "\n".join(lines)))
            title, lines = heading.group(1).strip()[:120], []
        else:
            lines.append(line)
    sections.append((title, "\n".join(lines)))
    return [(t, b.strip()) for t, b in sections if b.strip()]


def pack(text: str) -> list[str]:
    """Split long text on paragraph, line, then word limits."""
    out, current = [], ""
    for block in re.split(r"\n\s*\n|\n(?=[-*] )", text):
        block = re.sub(r"[ \t]+", " ", block).strip()
        while len(block) > CHUNK:
            cut = max(block.rfind(". ", 0, CHUNK) + 1, block.rfind("\n", 0, CHUNK))
            cut = cut if cut > CHUNK // 3 else (block.rfind(" ", 0, CHUNK) if " " in block[:CHUNK] else CHUNK)
            cut = cut or CHUNK
            out.append(block[:cut].strip())
            block = block[cut:].strip()
        if len(current) + len(block) > CHUNK:
            out.append(current)
            current = ""
        current = f"{current}\n{block}".strip()
    return [c for c in out + [current] if c]


def title_of(name: str) -> str:
    return re.sub(r"[-_]+", " ", Path(name).stem).strip().capitalize() or "Document"


# ---------- writing ----------

def index(workspace: str, doc_id: str, title: str, sections: list[tuple[str, str]], url: str = "") -> int:
    texts, metas = [], []
    total = 0
    for section, body in sections:
        for part in pack(body):
            total += len(part)
            if total > MAX_TEXT:
                raise BadDocument("This file has too much text. Split it into smaller files.")
            texts.append(part)
            metas.append({"doc": doc_id, "title": title, "section": section, "url": url})
    if not texts:
        raise BadDocument("No text found in this file.")
    full = [f"{m['title']}: {m['section']}\n{t}" for t, m in zip(texts, metas)]
    if workspace != "default":
        _temporary.setdefault(workspace, {})[doc_id] = (_vectors(full), full, metas)
        return len(texts)
    with _lock:
        store = _collection()
        old = store.get(where={"doc": doc_id}, include=[])["ids"]
        for i in range(0, len(texts), 64):
            store.upsert(
                ids=[f"{doc_id}:{n}" for n in range(i, min(i + 64, len(texts)))],
                documents=full[i:i+64],
                metadatas=metas[i:i+64])
        extra = [x for x in old if int(x.rsplit(":", 1)[1]) >= len(texts)]
        if extra:
            store.delete(ids=extra)
    return len(texts)


def remove(doc_id: str) -> None:
    with _lock:
        _collection().delete(where={"doc": doc_id})


def drop_workspace(workspace: str) -> None:
    _temporary.pop(workspace, None)


def add_document(name: str, raw: bytes, origin: str) -> dict:
    """Index a file for the main business. A file with the same name is replaced."""
    sections = read_text(name, raw)
    digest = hashlib.sha256(raw).hexdigest()
    old = db.one("SELECT * FROM documents WHERE name = ?", name)
    doc_id = old["id"] if old else uuid.uuid4().hex
    title = title_of(name)
    chunks = index("default", doc_id, title, sections)
    if origin == "upload":
        UPLOADS.mkdir(parents=True, exist_ok=True)
        (UPLOADS / f"{doc_id}{Path(name).suffix.lower()}").write_bytes(raw)
    db.run("INSERT OR REPLACE INTO documents VALUES (?,?,?,?,?,?,?)",
           doc_id, name, origin, len(raw), chunks, digest, db.now())
    log.info("Indexed %s (%d passages)", name, chunks)
    return db.one("SELECT * FROM documents WHERE id = ?", doc_id)


def remove_document(doc_id: str) -> bool:
    doc = db.one("SELECT * FROM documents WHERE id = ?", doc_id)
    if not doc:
        return False
    remove(doc_id)
    db.run("DELETE FROM documents WHERE id = ?", doc_id)
    (UPLOADS / f"{doc_id}{Path(doc['name']).suffix.lower()}").unlink(missing_ok=True)
    return True


def sync_knowledge() -> None:
    """Make the index match the knowledge folder. Runs at start."""
    files = {p.name: p for p in sorted(KNOWLEDGE.glob("*")) if p.suffix.lower() in (".md", ".txt", ".pdf")}
    known = {d["name"]: d for d in db.rows("SELECT * FROM documents")}
    indexed = {m["doc"] for m in _collection().get(include=["metadatas"])["metadatas"]}
    for name, doc in known.items():
        if doc["origin"] == "folder" and name not in files:
            remove_document(doc["id"])
    for name, path in files.items():
        raw = path.read_bytes()
        doc = known.get(name)
        if doc and doc["origin"] == "upload":
            continue  # an uploaded replacement wins over the folder copy
        if not doc or doc["digest"] != hashlib.sha256(raw).hexdigest() or doc["id"] not in indexed:
            try:
                add_document(name, raw, "folder")
            except BadDocument as error:
                log.error("Skipped %s: %s", name, error)
    for doc in db.rows("SELECT * FROM documents WHERE origin = 'upload'"):
        path = UPLOADS / f"{doc['id']}{Path(doc['name']).suffix.lower()}"
        if doc["id"] not in indexed and path.exists():
            add_document(doc["name"], path.read_bytes(), "upload")
    # Passages with no document row are leftovers from an interrupted change.
    live = {d["id"] for d in db.rows("SELECT id FROM documents")}
    for orphan in indexed - live:
        remove(orphan)


# ---------- search ----------

def _words(text: str) -> set[str]:
    return {re.sub(r"(ing|s)$", "", w) for w in re.findall(r"[^\W_]{2,}", text.lower()) if w not in STOP}


def search(workspace: str, query: str, limit: int = 5) -> list[dict]:
    if workspace == "default":
        with _lock:
            store = _collection()
            count = store.count()
            if not count:
                return []
            got = store.query(query_texts=[query[:600]], n_results=min(12, count))
        found = list(zip(got["documents"][0], got["metadatas"][0], (1 - d for d in got["distances"][0])))
    else:
        wanted_vector = _vectors([query[:600]])[0]
        found = [(text, meta, float(score)) for vectors, texts, metas in list(_temporary.get(workspace, {}).values())
                 for text, meta, score in zip(texts, metas, vectors @ wanted_vector)]
        found = sorted(found, key=lambda f: -f[2])[:12]
    wanted = _words(query)
    hits = []
    for text, meta, similarity in found:
        shared = len(wanted & _words(text)) / len(wanted) if wanted else 0
        body = text.split("\n", 1)[1] if "\n" in text else text
        hits.append({"title": meta["title"], "section": meta["section"], "url": meta["url"],
                     "text": body, "similarity": similarity, "score": similarity + 0.25 * shared})
    hits.sort(key=lambda h: -h["score"])
    return [h for h in hits if h["score"] >= MIN_SCORE][:limit]
