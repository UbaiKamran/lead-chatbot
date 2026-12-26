"""Application entry point."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from . import crawler, db, pipeline, rag
from .config import WEB, business, ensure_secrets, settings
from .routes import owner, public, try_site

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-7s %(name)s: %(message)s", datefmt="%H:%M:%S")
for noisy in ("httpx", "httpx2", "httpcore", "chromadb", "openai"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
log = logging.getLogger("app")

CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'")


async def _housekeeping():
    while True:
        await asyncio.sleep(600)
        try:
            await crawler.cleanup()
        except Exception:
            log.exception("Cleanup failed")


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_secrets()
    db.connect()
    await asyncio.to_thread(rag.sync_knowledge)
    await asyncio.to_thread(rag.search, "default", "opening hours")  # loads the search model before the first visitor
    for row in db.rows("SELECT id FROM leads WHERE draft_status = 'sending'"):
        db.update_lead(row["id"], draft_status="failed")
        pipeline.set_step(row["id"], "send", "failed", "Interrupted while sending. Check your sent mail before trying again")
    pipeline.resume_unfinished()
    log.info("%s is ready. AI: %s. Email: %s. Webhook: %s.", business["name"],
             settings.llm_model if settings.llm_key else "no key, fallback replies only",
             "live" if settings.smtp_ready else "simulated", "live" if settings.webhook_url else "simulated")
    cleaner = asyncio.create_task(_housekeeping())
    yield
    cleaner.cancel()
    db.close()


app = FastAPI(title=business["name"], lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def headers(request: Request, call_next):
    embed = request.url.path.startswith("/api/widget/")
    if embed and request.method == "OPTIONS":
        response = JSONResponse({})
    elif int(request.headers.get("content-length") or 0) > 6 * 1024 * 1024:
        response = JSONResponse({"error": "This file is larger than 5 MB."}, 413)
    else:
        response = await call_next(request)
    if embed:
        # Any website may embed the widget. No cookies are used, so nothing is shared.
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST"
        response.headers["Access-Control-Max-Age"] = "3600"
    if request.url.path.startswith("/static/fonts/"):
        response.headers["Access-Control-Allow-Origin"] = "*"  # the widget uses them on other websites
        response.headers["Cache-Control"] = "public, max-age=604800"
    elif request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = CSP
    if request.url.path.startswith("/api/owner") or request.url.path.startswith("/dashboard"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(HTTPException)
async def http_error(_: Request, error: HTTPException):
    return JSONResponse({"error": str(error.detail)}, error.status_code, headers=error.headers)


@app.exception_handler(RequestValidationError)
async def invalid(_: Request, error: RequestValidationError):
    field = str(error.errors()[0]["loc"][-1]) if error.errors() else "input"
    texts = {"message": "Write a message of up to 600 characters.", "url": "Enter a website address.",
             "password": "Enter the password."}
    return JSONResponse({"error": texts.get(field, f"Check the {field} and try again.")}, 422)


@app.exception_handler(Exception)
async def crash(_: Request, error: Exception):
    log.error("Unhandled error", exc_info=error)
    return JSONResponse({"error": "Something went wrong on our side. Try again."}, 500)


app.include_router(public.router)
app.include_router(try_site.router)
app.include_router(owner.pages)
app.include_router(owner.api)
app.mount("/static", StaticFiles(directory=WEB / "static"), name="static")
