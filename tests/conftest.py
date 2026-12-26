"""Tests run on a temporary data folder with a stand-in model, so they are free and repeatable."""
import os
import re
import tempfile
import time

os.environ.update({
    "DATA_DIR": tempfile.mkdtemp(prefix="leadtest_"), "DASHBOARD_PASSWORD": "test-password", "SECRET_KEY": "test-secret",
    "SMTP_HOST": "", "WEBHOOK_URL": "", "OWNER_EMAIL": "", "TRUST_PROXY": "", "TRY_MODE": "public"})
LIVE = os.getenv("RUN_LIVE") == "1"
if not LIVE:
    os.environ.update({"LLM_API_KEY": "", "GROQ_API_KEY": ""})

import json  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import chat, db, llm, security  # noqa: E402
from app.main import app  # noqa: E402


class FakeModel:
    """Answers from the first document it was given, or runs a scripted reply."""
    def __init__(self):
        self.reply, self.down, self.prompts = None, False, []

    async def stream(self, messages, max_tokens=600):
        self.prompts.append(messages)
        if self.down:
            raise llm.LLMDown("test")
        reply = self.reply
        if reply is None:
            doc = re.search(r'<doc number="1"[^>]*>\n(.*?)\n</doc>', messages[0]["content"], re.S)
            reply = f"answer|1|en\n{doc.group(1)}" if doc else "unknown|0|en\n"
        for i in range(0, len(reply), 7):
            yield reply[i:i + 7]

    async def complete(self, messages, max_tokens=400, background=False, budget=None):
        self.prompts.append(messages)
        if self.down:
            raise llm.LLMDown("test")
        if "follow-up email" in messages[0]["content"]:
            return "Subject: Your request\n\nHi there,\n\nWe will confirm your time soon.\n\nThe team"
        if "search query" in messages[0]["content"]:
            return "teeth whitening price"
        if "Return only JSON: [" in messages[0]["content"]:
            return ('[{"question": "How much is a sourdough loaf?", "quote": "A sourdough loaf costs $7"},'
                    '{"question": "Do you sell cinnamon buns?", "quote": "We also sell cinnamon buns"},'
                    '{"question": "Who won the world cup?", "quote": "The world cup was won by nobody"}]')
        return "Short text from the model."


@pytest.fixture(scope="session")
def server():
    with TestClient(app) as client:
        yield client


@pytest.fixture(autouse=True)
def fresh(server):
    security._hits.clear()
    chat.sessions.clear()
    server.cookies.clear()
    db.run("DELETE FROM leads")


@pytest.fixture
def model(monkeypatch):
    fake = FakeModel()
    monkeypatch.setattr(llm, "stream", fake.stream)
    monkeypatch.setattr(llm, "complete", fake.complete)
    return fake


class Visitor:
    def __init__(self, client):
        self.client, self.session = client, ""

    def say(self, message, action="", workspace="default"):
        r = self.client.post("/api/widget/chat", json={"session": self.session, "message": message, "action": action, "workspace": workspace})
        assert r.status_code == 200, r.text
        out = {"text": "", "sources": [], "raw": r.text}
        for line in r.text.split("\n"):
            if not line.startswith("data: "):
                continue
            e = json.loads(line[6:])
            if e["type"] == "session":
                self.session = e["id"]
            elif e["type"] == "token":
                out["text"] += e["text"]
            elif e["type"] == "replace":
                out["text"] = e["text"]
            elif e["type"] == "break":
                out["text"] += "\n---\n"
                out["sources"] = e["sources"]
            elif e["type"] == "done":
                out.update(kind=e["kind"], quick=e["quick"], field=e["field"], sources=e["sources"] or out["sources"])
        return out

    def leave_details(self, name="Sara Khan", contact="sara@example.com", service="Teeth whitening", when="Tomorrow at 3 pm"):
        self.say("Request a visit", "lead")
        for answer in (name, contact, service, when):
            last = self.say(answer)
        assert last["field"] == "consent", last
        return self.say("Yes, save", "consent_yes")


@pytest.fixture
def visitor(server):
    return Visitor(server)


@pytest.fixture
def new_visitor(server):
    return lambda: Visitor(server)


@pytest.fixture
def owner(server):
    def login():
        assert server.post("/api/login", json={"password": "test-password"}).status_code == 200
        return server
    return login


def wait_done(lead_id=None, step="sync", seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        rows = db.rows("SELECT * FROM steps WHERE step = ? AND state IN ('done','failed')", step)
        if rows and db.one("SELECT COUNT(*) AS n FROM leads")["n"] == len(rows):
            return db.rows("SELECT * FROM leads ORDER BY id")
        time.sleep(0.05)
    raise AssertionError(db.rows("SELECT * FROM steps"))
