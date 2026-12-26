"""OpenAI-compatible client: timeouts, three retries with backoff, clear logs."""
from __future__ import annotations

import asyncio
import logging
import random
import time

from openai import APIConnectionError, APIStatusError, AsyncOpenAI

from .config import settings

log = logging.getLogger("llm")
RETRIES = 3
_client: AsyncOpenAI | None = None
_client_key: tuple | None = None
last_error: str | None = None


class LLMDown(Exception):
    """The model could not answer in time. Callers show a fallback."""


def client() -> AsyncOpenAI:
    global _client, _client_key
    key = (settings.llm_key, settings.llm_base_url)
    if not key[0]:
        raise LLMDown("no API key set")
    if _client is None or key != _client_key:
        # Retries are handled here so that waits are logged and capped.
        _client = AsyncOpenAI(api_key=key[0], base_url=key[1], timeout=20, max_retries=0)
        _client_key = key
    return _client


def _options(model: str) -> dict:
    if "gpt-oss" not in model:
        return {}
    extra = {"include_reasoning": False} if "groq.com" in settings.llm_base_url else {}
    return {"reasoning_effort": "low", "extra_body": extra}


def _wait_for(error: Exception, attempt: int) -> float | None:
    """Seconds to wait before the next try, or None when retrying cannot help."""
    backoff = 0.6 * 2 ** attempt + random.random() * 0.3
    if isinstance(error, APIStatusError):
        if error.status_code == 429:
            try:
                return max(backoff, float(error.response.headers.get("retry-after", 0)))
            except ValueError:
                return backoff
        return backoff if error.status_code >= 500 or error.status_code == 408 else None
    return backoff if isinstance(error, (APIConnectionError, asyncio.TimeoutError)) else None


async def _open(messages, model, max_tokens, stream, budget):
    global last_error
    started = time.monotonic()
    for attempt in range(RETRIES + 1):
        left = budget - (time.monotonic() - started)
        try:
            result = await asyncio.wait_for(
                client().chat.completions.create(
                    model=model, messages=messages, stream=stream, temperature=0.2,
                    max_completion_tokens=max_tokens, **_options(model)),
                timeout=max(1, min(20, left)))
            last_error = None
            return result
        except LLMDown:
            last_error = "No API key set"
            raise
        except Exception as error:  # every provider error ends in a retry or LLMDown
            status = getattr(error, "status_code", None)
            last_error = f"{type(error).__name__}{f' {status}' if status else ''}"
            wait = _wait_for(error, attempt)
            left = budget - (time.monotonic() - started)
            if wait is None or attempt == RETRIES or wait > left:
                log.error("LLM failed after %d attempt(s): %s", attempt + 1, last_error)
                raise LLMDown(last_error) from error
            log.warning("LLM attempt %d failed (%s), retrying in %.1fs", attempt + 1, last_error, wait)
            await asyncio.sleep(wait)


async def complete(messages: list[dict], max_tokens: int = 400, background: bool = False,
                   budget: float | None = None) -> str:
    model = settings.llm_background_model if background else settings.llm_model
    result = await _open(messages, model, max_tokens, False, budget or (70 if background else 14))
    text = (result.choices[0].message.content or "").strip()
    if not text:
        raise LLMDown("empty reply")
    return text


async def stream(messages: list[dict], max_tokens: int = 600):
    result = await _open(messages, settings.llm_model, max_tokens, True, 15)
    chunks = aiter(result)
    try:
        while True:
            try:
                chunk = await asyncio.wait_for(anext(chunks), 20)
            except StopAsyncIteration:
                return
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content
    except LLMDown:
        raise
    except Exception as error:
        log.error("LLM stream broke: %s", type(error).__name__)
        raise LLMDown("stream broke") from error
    finally:
        await result.close()
