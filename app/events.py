"""In-process publish/subscribe used by the live dashboard."""
from __future__ import annotations

import asyncio
import json

_subscribers: set[asyncio.Queue] = set()


def publish(kind: str, **data) -> None:
    for queue in list(_subscribers):
        try:
            queue.put_nowait({"type": kind, **data})
        except asyncio.QueueFull:
            _subscribers.discard(queue)  # a stuck browser reconnects and reloads


def sse(data: dict, event: str | None = None) -> str:
    head = f"event: {event}\n" if event else ""
    return f"{head}data: {json.dumps(data, ensure_ascii=False)}\n\n"


async def stream(request):
    queue: asyncio.Queue = asyncio.Queue(maxsize=200)
    _subscribers.add(queue)
    try:
        yield sse({"type": "hello"})
        while not await request.is_disconnected():
            try:
                yield sse(await asyncio.wait_for(queue.get(), 15))
            except asyncio.TimeoutError:
                yield ": keep-alive\n\n"
    finally:
        _subscribers.discard(queue)
