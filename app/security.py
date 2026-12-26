"""Rate limits, owner sessions and safe outbound addresses."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import ipaddress
import socket
import time
from collections import defaultdict, deque
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from itsdangerous import BadSignature, URLSafeTimedSerializer

from .config import settings

COOKIE = "owner_session"
SESSION_HOURS = 12
_hits: dict[tuple, deque] = defaultdict(deque)


def client_ip(request: Request) -> str:
    if settings.trust_proxy:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[-1].strip()  # the value our own proxy added
    return request.client.host if request.client else "unknown"


def limit(request: Request, name: str, count: int, seconds: int) -> None:
    now = time.monotonic()
    if len(_hits) > 20_000:
        for key in [k for k, v in _hits.items() if not v or now - v[-1] > 3600]:
            del _hits[key]
    hits = _hits[(name, client_ip(request))]
    while hits and now - hits[0] > seconds:
        hits.popleft()
    if len(hits) >= count:
        wait = int(seconds - (now - hits[0])) + 1
        raise HTTPException(429, f"Too many requests. Try again in {wait} seconds.", {"Retry-After": str(wait)})
    hits.append(now)


# ---------- owner session ----------

def _signer() -> URLSafeTimedSerializer:
    # Changing the password signs everyone out.
    fingerprint = hashlib.sha256(settings.password.encode()).hexdigest()
    return URLSafeTimedSerializer(settings.secret + fingerprint, salt="owner")


def password_ok(given: str) -> bool:
    return bool(settings.password) and hmac.compare_digest(given.encode(), settings.password.encode())


def new_session() -> str:
    return _signer().dumps("owner")


def is_owner(request: Request) -> bool:
    if not settings.password or not settings.secret:
        return False
    try:
        return _signer().loads(request.cookies.get(COOKIE, ""), max_age=SESSION_HOURS * 3600) == "owner"
    except BadSignature:
        return False


def same_origin(request: Request) -> None:
    """Block changes that another website asks the owner's browser to make."""
    if request.method in ("GET", "HEAD"):
        return
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc != request.headers.get("host"):
        raise HTTPException(403, "This request came from another website.")
    if request.headers.get("sec-fetch-site") in ("cross-site", "same-site"):
        raise HTTPException(403, "This request came from another website.")


def owner_only(request: Request) -> None:
    if not is_owner(request):
        raise HTTPException(401, "Log in to continue.")
    same_origin(request)


# ---------- outbound addresses ----------

class BlockedAddress(Exception):
    """Message is safe to show to visitors."""


def public_ip(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if ip.version == 6:
        if ip.ipv4_mapped:
            return public_ip(str(ip.ipv4_mapped))
        if ip.sixtofour:
            return public_ip(str(ip.sixtofour))
        if ip in ipaddress.ip_network("64:ff9b::/96"):
            return public_ip(str(ipaddress.ip_address(int(ip) & 0xFFFFFFFF)))
        if ip.teredo:
            return False
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


async def resolve_public(host: str, port: int) -> str:
    """Resolve once and return the checked address, so DNS cannot change after the check."""
    try:
        found = await asyncio.wait_for(
            asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM), 6)
    except (OSError, asyncio.TimeoutError, UnicodeError):
        raise BlockedAddress("We couldn’t find that website. Check the address.") from None
    addresses = [item[4][0].split("%")[0] for item in found]
    if not addresses or not all(public_ip(a) for a in addresses):
        raise BlockedAddress("That address points to a private or internal network, so it is blocked.")
    return next((a for a in addresses if ":" not in a), addresses[0])
