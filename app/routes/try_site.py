"""Try it with your business: read a website, then chat about it."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel, Field

from .. import crawler, events, security
from ..config import settings
from ..web import page
from .public import NO_BUFFER

router = APIRouter()


def _allowed(request: Request) -> None:
    if settings.try_mode == "off":
        raise HTTPException(404, "This feature is turned off.")
    if settings.try_mode == "owner" and not security.is_owner(request):
        raise HTTPException(401, "Log in to use this feature.")


@router.get("/try", response_class=HTMLResponse)
async def try_page(request: Request):
    if settings.try_mode == "owner" and not security.is_owner(request):
        return RedirectResponse("/login?next=/try", 303)
    _allowed(request)
    return page("try.html")


class Site(BaseModel):
    url: str = Field(min_length=3, max_length=300)


@router.post("/api/try")
async def begin(body: Site, request: Request):
    _allowed(request)
    security.same_origin(request)
    security.limit(request, "try", 12, 3600)
    await crawler.cleanup()
    try:
        return {"id": crawler.start(body.url).id}
    except crawler.CrawlError as error:
        raise HTTPException(422, str(error)) from None


@router.get("/api/try/{job_id}/events")
async def progress(job_id: str, request: Request):
    _allowed(request)
    job = crawler.jobs.get(job_id)
    if not job:
        raise HTTPException(404, "This demo has expired. Read the website again.")

    async def stream():
        sent = 0
        while not await request.is_disconnected():
            waiter = job.changed
            while sent < len(job.events):
                yield events.sse(job.events[sent])
                sent += 1
            if job.state != "running" and sent == len(job.events) and job.events[-1]["stage"] in ("ready", "failed"):
                return
            try:
                await asyncio.wait_for(waiter.wait(), 10)
            except asyncio.TimeoutError:
                yield ": keep-alive\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream", headers=NO_BUFFER)
