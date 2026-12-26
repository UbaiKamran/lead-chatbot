"""Owner dashboard: login, leads, approval, export and knowledge files."""
from __future__ import annotations

import asyncio
import csv
import io
import re
from pathlib import PurePath

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from .. import db, events, llm, pipeline, rag, samples, security
from ..config import business, settings
from ..web import page
from .public import NO_BUFFER

pages = APIRouter()
api = APIRouter(prefix="/api/owner", dependencies=[Depends(security.owner_only)])
MAX_UPLOAD = 5 * 1024 * 1024
FIELDS = ("id, business, workspace, name, email, phone, service, preferred_time, language, status, score, score_points, "
          "score_reason, summary, draft_subject, draft_body, draft_status, visits, is_sample, consent_at, created_at, updated_at")


# ---------- pages and login ----------

@pages.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return RedirectResponse("/dashboard", 303) if security.is_owner(request) else page("login.html")


@pages.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    return page("dashboard.html", active="leads") if security.is_owner(request) else RedirectResponse("/login", 303)


@pages.get("/dashboard/knowledge", response_class=HTMLResponse)
async def knowledge(request: Request):
    return page("knowledge.html", active="knowledge") if security.is_owner(request) \
        else RedirectResponse("/login?next=/dashboard/knowledge", 303)


class Login(BaseModel):
    password: str = Field(min_length=1, max_length=200)


@pages.post("/api/login")
async def login(body: Login, request: Request):
    security.same_origin(request)
    security.limit(request, "login", 8, 300)
    if not security.password_ok(body.password):
        await asyncio.sleep(0.4)
        raise HTTPException(401, "That password is not correct.")
    response = JSONResponse({"ok": True})
    secure = request.url.scheme == "https" or (settings.trust_proxy and request.headers.get("x-forwarded-proto") == "https")
    response.set_cookie(security.COOKIE, security.new_session(), max_age=security.SESSION_HOURS * 3600,
                        httponly=True, samesite="strict", secure=secure)
    return response


@pages.post("/api/logout")
async def logout(request: Request):
    security.same_origin(request)
    response = JSONResponse({"ok": True})
    response.delete_cookie(security.COOKIE)
    return response


# ---------- leads ----------

def _lead(lead_id: int) -> dict:
    lead = db.one(f"SELECT {FIELDS} FROM leads WHERE id = ?", lead_id)
    if not lead:
        raise HTTPException(404, "This lead no longer exists.")
    return lead


@api.get("/status")
async def status():
    ai = "No key" if not settings.llm_key else "Not responding" if llm.last_error else "Connected"
    return {"ai": ai, "model": settings.llm_model, "email": "Live" if settings.smtp_ready else "Simulated",
            "webhook": "Live" if settings.webhook_url else "Simulated"}


@api.get("/leads")
async def leads():
    return db.rows(f"SELECT {FIELDS} FROM leads ORDER BY updated_at DESC LIMIT 500")


@api.get("/leads/{lead_id}")
async def lead_detail(lead_id: int):
    lead = _lead(lead_id)
    steps = {s["step"]: s for s in db.rows("SELECT * FROM steps WHERE lead_id = ?", lead_id)}
    lead["steps"] = [steps[s] for s in pipeline.STEPS if s in steps]
    lead["messages"] = db.lead_messages(lead_id)
    return lead


class Status(BaseModel):
    status: str = Field(pattern="^(new|contacted|booked|lost)$")


@api.patch("/leads/{lead_id}")
async def set_status(lead_id: int, body: Status):
    _lead(lead_id)
    # updated_at is left alone so the list does not jump under the pointer.
    db.run("UPDATE leads SET status = ? WHERE id = ?", body.status, lead_id)
    events.publish("lead", id=lead_id)
    return _lead(lead_id)


class Draft(BaseModel):
    subject: str = Field(min_length=1, max_length=180)
    body: str = Field(min_length=1, max_length=4000)


@api.post("/leads/{lead_id}/approve")
async def approve(lead_id: int, body: Draft):
    """Save the owner's edits and send exactly that text."""
    _lead(lead_id)
    changed = db.run("UPDATE leads SET draft_subject = ?, draft_body = ? WHERE id = ? AND draft_status IN ('pending','failed')",
                     body.subject.strip(), body.body.strip(), lead_id)
    if not changed.rowcount:
        raise HTTPException(409, "This follow-up has already been handled.")
    try:
        await pipeline.approve(lead_id)
    except ValueError as error:
        raise HTTPException(409, str(error)) from None
    return _lead(lead_id)


@api.delete("/leads/{lead_id}")
async def delete_lead(lead_id: int):
    _lead(lead_id)
    db.run("DELETE FROM leads WHERE id = ?", lead_id)
    events.publish("deleted", id=lead_id)
    return {"ok": True}


def _cell(value) -> str:
    """Stop spreadsheet programs from running visitor text as a formula."""
    text = "" if value is None else str(value)
    if re.fullmatch(r"\+[\d ()-]+", text):
        return text
    return "'" + text if text[:1] in "=+-@\t\r" and text else text


@api.get("/export.csv")
async def export():
    columns = ("id", "created_at", "business", "name", "email", "phone", "service", "preferred_time", "status",
               "score", "score_points", "score_reason", "summary", "visits", "is_sample")
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(columns)
    for lead in db.rows("SELECT * FROM leads ORDER BY id"):
        writer.writerow([_cell(lead[c]) for c in columns])
    return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="leads.csv"', "Cache-Control": "no-store"})


@api.get("/events")
async def live(request: Request):
    return StreamingResponse(events.stream(request), media_type="text/event-stream", headers=NO_BUFFER)


# ---------- knowledge ----------

@api.get("/documents")
async def documents():
    return db.rows("SELECT id, name, origin, size, chunks, created_at FROM documents ORDER BY origin DESC, name")


@api.post("/documents")
async def upload(request: Request, file: UploadFile):
    security.limit(request, "upload", 30, 3600)
    name = PurePath((file.filename or "").replace("\\", "/")).name
    name = re.sub(r"[^\w .()-]", "", name).strip(" .")[-100:]
    if not name or "." not in name:
        raise HTTPException(422, "This file has no usable name.")
    raw = await file.read(MAX_UPLOAD + 1)
    if len(raw) > MAX_UPLOAD:
        raise HTTPException(413, "This file is larger than 5 MB.")
    try:
        doc = await asyncio.wait_for(asyncio.to_thread(rag.add_document, name, raw, "upload"), 90)
    except rag.BadDocument as error:
        raise HTTPException(422, str(error)) from None
    except asyncio.TimeoutError:
        raise HTTPException(422, "This file took too long to read. Try a smaller one.") from None
    return doc


@api.delete("/documents/{doc_id}")
async def delete_document(doc_id: str):
    doc = db.one("SELECT origin FROM documents WHERE id = ?", doc_id)
    if not doc:
        raise HTTPException(404, "This file no longer exists.")
    if doc["origin"] == "folder":
        raise HTTPException(409, "This file comes from the knowledge folder. Remove it there and restart.")
    await asyncio.to_thread(rag.remove_document, doc_id)
    await asyncio.to_thread(rag.sync_knowledge)  # brings back a folder file it had replaced
    return {"ok": True}


# ---------- demo reset ----------

@api.post("/reset")
async def reset():
    if not business.get("demo"):
        raise HTTPException(403, "Reset works only when demo is true in business.yaml.")
    await samples.reset()
    events.publish("reset")
    return {"ok": True}
