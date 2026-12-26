"""SMTP email and a generic webhook. Without settings, each runs as Simulated."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

import httpx

from .config import business, env, settings

log = logging.getLogger("integrations")
RETRIES = 3


class DeliveryError(Exception):
    """Message is safe to show to the owner."""


async def _retry(name: str, action):
    for attempt in range(RETRIES + 1):
        try:
            return await action()
        except DeliveryError:
            raise
        except Exception as error:
            if attempt == RETRIES:
                log.error("%s failed after %d attempts: %s", name, attempt + 1, type(error).__name__)
                raise DeliveryError(f"{name} failed after {attempt + 1} tries ({type(error).__name__}).") from error
            wait = 0.5 * 2 ** attempt
            log.warning("%s attempt %d failed (%s), retrying in %.1fs", name, attempt + 1, type(error).__name__, wait)
            await asyncio.sleep(wait)


def _send_smtp(message: EmailMessage) -> None:
    host, port = env("SMTP_HOST"), int(env("SMTP_PORT", "587"))
    context = ssl.create_default_context()
    local = host in ("localhost", "127.0.0.1")
    kind = smtplib.SMTP_SSL if port == 465 else smtplib.SMTP
    with kind(host, port, timeout=15, **({"context": context} if port == 465 else {})) as server:
        if port != 465:
            server.ehlo()
            if server.has_extn("starttls"):
                server.starttls(context=context)
                server.ehlo()
            elif not local:
                raise DeliveryError("The email server does not offer encryption, so nothing was sent.")
        if env("SMTP_USER"):
            try:
                server.login(env("SMTP_USER"), env("SMTP_PASSWORD"))
            except smtplib.SMTPAuthenticationError:
                raise DeliveryError("The email server rejected the username or password.") from None
        server.send_message(message)


async def send_email(to: str, subject: str, body: str) -> str:
    """Send one email. Returns 'live' or 'simulated'."""
    subject = re.sub(r"[\r\n]+", " ", subject)[:180]
    if not settings.smtp_ready:
        log.info("SIMULATED email, %d characters, nothing was sent", len(body))
        return "simulated"
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = formataddr((business["name"], env("SMTP_FROM") or env("SMTP_USER")))
    message["To"] = to
    message["Message-ID"] = make_msgid()  # the same id on every retry
    message.set_content(body)
    await _retry("Email", lambda: asyncio.to_thread(_send_smtp, message))
    return "live"


async def send_webhook(event: str, lead: dict) -> str:
    """POST one lead as JSON. Returns 'live' or 'simulated'."""
    if not settings.webhook_url:
        log.info("SIMULATED webhook for lead %s, nothing was sent", lead.get("id"))
        return "simulated"
    body = json.dumps({"event": event, "lead": lead}, ensure_ascii=False).encode()
    headers = {"Content-Type": "application/json", "Idempotency-Key": f"{event}-{lead['id']}-{lead['visits']}"}
    if env("WEBHOOK_SECRET"):
        headers["X-Signature"] = "sha256=" + hmac.new(env("WEBHOOK_SECRET").encode(), body, hashlib.sha256).hexdigest()

    async def post():
        # Google Apps Script answers with a redirect after it has run.
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as http:
            response = await http.post(settings.webhook_url, content=body, headers=headers)
        if 400 <= response.status_code < 500 and response.status_code not in (408, 429):
            raise DeliveryError(f"The webhook address answered with error {response.status_code}.")
        response.raise_for_status()

    await _retry("Webhook", post)
    return "live"
