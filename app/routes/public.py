"""Landing page, embeddable widget and visitor chat."""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from .. import chat, crawler, events, security
from ..config import WEB, business, settings, text_on
from ..web import page

log = logging.getLogger("web")
router = APIRouter()
NO_BUFFER = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}


@router.get("/", response_class=HTMLResponse)
async def landing():
    return page("landing.html")


@router.get("/theme.css")
async def theme():
    css = "".join(f"--{k}:{business[k]};--on-{k}:{text_on(business[k])};" for k in ("accent", "soft", "highlight"))
    return Response(f":root{{{css}}}", media_type="text/css", headers={"Cache-Control": "no-cache"})


@router.get("/icon.svg")
async def icon():
    svg = (WEB / "static" / "icon.svg").read_text("utf-8").replace("#2438E0", business["accent"])
    return Response(svg, media_type="image/svg+xml", headers={"Cache-Control": "no-cache"})


@router.get("/widget.js")
async def widget():
    return FileResponse(WEB / "static" / "widget.js", media_type="text/javascript",
                        headers={"Cache-Control": "no-cache", "Access-Control-Allow-Origin": "*",
                                 "Cross-Origin-Resource-Policy": "cross-origin"})


def _workspace(workspace: str) -> tuple[str, str]:
    """Return (name, type) for the main business or a website in Try mode."""
    if workspace == "default":
        return business["name"], business["type"]
    job = crawler.jobs.get(workspace)
    if not job or job.state != "ready":
        raise HTTPException(404, "This demo chat has expired. Read the website again to restart it.")
    return job.name, "business"


@router.get("/api/widget/config")
async def config(workspace: str = "default"):
    name, _ = _workspace(workspace)
    main = workspace == "default"
    greeting = business["assistant"]["greeting"] if main else \
        f"Hi, I’ve read {crawler.jobs[workspace].pages} pages from this website. Ask me something about {name}."
    return {"business": name, "colors": {k: v for c in ("accent", "soft", "highlight") for k, v in ((c, business[c]), (f"on-{c}", text_on(business[c])))}, "demo": bool(business.get("demo")),
            "title": business["assistant"]["name"] if main else name, "greeting": greeting,
            "suggestions": business["assistant"].get("suggestions", []) if main else crawler.jobs[workspace].suggestions,
            "max": chat.MAX_MESSAGE}


class Message(BaseModel):
    session: str = Field("", max_length=64)
    workspace: str = Field("default", pattern=r"^(default|[0-9a-f]{24})$")
    message: str = Field(min_length=1, max_length=chat.MAX_MESSAGE)
    action: str = Field("", pattern=r"^(|lead|consent_yes|consent_no)$")


@router.post("/api/widget/chat")
async def send(body: Message, request: Request):
    security.limit(request, "chat", 25, 60)
    name, kind = _workspace(body.workspace)
    text = body.message.strip()
    if not text:
        raise HTTPException(422, "Write a message first.")
    session = chat.get_session(body.session, body.workspace, name, kind)

    async def reply():
        yield events.sse({"type": "session", "id": session.id})
        try:
            async for item in chat.respond(session, text, body.action):
                yield events.sse(item)
        except Exception:
            log.exception("Chat reply failed")
            yield events.sse({"type": "error", "text": "Something went wrong on our side. Please send that again."})

    return StreamingResponse(reply(), media_type="text/event-stream", headers=NO_BUFFER)


@router.get("/health")
async def health():
    return {"ok": True, "ai": "ready" if settings.llm_key else "no key"}
