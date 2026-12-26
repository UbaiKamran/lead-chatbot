"""Settings from .env and business.yaml. Nothing secret lives in code."""
from __future__ import annotations

import os
import re
import secrets
from pathlib import Path

import yaml
from dotenv import dotenv_values, load_dotenv

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"
load_dotenv(ENV_FILE)

# On Vercel only /tmp can be written, and it is cleared when the instance stops.
ON_VERCEL = bool(os.getenv("VERCEL"))
if ON_VERCEL:
    os.environ["HOME"] = "/tmp"  # Chroma keeps its search model under HOME

DATA = Path(os.getenv("DATA_DIR") or ("/tmp/data" if ON_VERCEL else ROOT / "data"))
KNOWLEDGE = Path(os.getenv("KNOWLEDGE_DIR") or ROOT / "knowledge")
UPLOADS = DATA / "uploads"
WEB = ROOT / "web"
MODEL = ROOT / "model"  # search model shipped with the app, made by scripts/fetch_model.py


def env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def ensure_secrets() -> str | None:
    """Create the dashboard password and signing key on first start.

    Returns the new password so the start command can print it once.
    """
    saved = dotenv_values(ENV_FILE) if ENV_FILE.exists() else {}
    lines, new_password = [], None
    for name, size in (("DASHBOARD_PASSWORD", 9), ("SECRET_KEY", 32)):
        if not env(name) and not saved.get(name):
            value = secrets.token_urlsafe(size)
            os.environ[name] = value
            lines.append(f"{name}={value}")
            if name == "DASHBOARD_PASSWORD":
                new_password = value
    if lines:
        try:
            old = ENV_FILE.read_text("utf-8") if ENV_FILE.exists() else ""
            # An empty "NAME=" line would win over nothing, so drop it first.
            for line in lines:
                old = re.sub(rf"(?m)^{line.split('=')[0]}=[ \t]*\r?\n?", "", old)
            if old and not old.endswith("\n"):
                old += "\n"
            ENV_FILE.write_text(old + "\n".join(lines) + "\n", "utf-8")
        except OSError:
            pass  # read-only container: the values last until restart
    return new_password


class Settings:
    @property
    def llm_key(self): return env("LLM_API_KEY") or env("GROQ_API_KEY")
    @property
    def llm_base_url(self): return env("LLM_BASE_URL", "https://api.groq.com/openai/v1")
    @property
    def llm_model(self): return env("LLM_MODEL", "openai/gpt-oss-20b")
    @property
    def llm_background_model(self): return env("LLM_BACKGROUND_MODEL") or self.llm_model
    @property
    def password(self): return env("DASHBOARD_PASSWORD")
    @property
    def secret(self): return env("SECRET_KEY")
    @property
    def smtp_ready(self): return bool(env("SMTP_HOST") and (env("SMTP_FROM") or env("SMTP_USER")))
    @property
    def webhook_url(self): return env("WEBHOOK_URL")
    @property
    def owner_email(self): return env("OWNER_EMAIL")
    @property
    def try_mode(self):
        mode = env("TRY_MODE", "public").lower()
        return mode if mode in ("public", "owner", "off") else "off"
    @property
    def trust_proxy(self): return env("TRUST_PROXY", "true" if ON_VERCEL else "").lower() == "true"


settings = Settings()


def _lighten(colour: str, amount: float) -> str:
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", colour):
        return colour
    return "#" + "".join(f"{round(v + (255 - v) * amount):02x}" for v in bytes.fromhex(colour[1:]))


def text_on(colour: str) -> str:
    """White or near-black, whichever is easier to read on this colour."""
    def light(value):
        value /= 255
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
    r, g, b = (light(v) for v in bytes.fromhex(colour[1:]))
    level = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return "#ffffff" if 1.05 / (level + 0.05) >= (level + 0.05) / 0.056 else "#0d211b"


def load_business() -> dict:
    path = Path(os.getenv("BUSINESS_FILE") or ROOT / "business.yaml")
    try:
        data = yaml.safe_load(path.read_text("utf-8"))
    except yaml.YAMLError as error:
        mark = getattr(error, "problem_mark", None)
        where = f" near line {mark.line + 1}" if mark else ""
        raise SystemExit(f"business.yaml has a typing mistake{where}. Put text that contains : ? # or , in quotes.") from None
    if not isinstance(data, dict):
        raise SystemExit("business.yaml is empty")
    for key in ("name", "type", "contact", "assistant", "services", "hours"):
        if not data.get(key):
            raise SystemExit(f"business.yaml is missing '{key}'")
    data["soft"] = data.get("soft") or _lighten(str(data.get("accent", "")), 0.74)
    data["highlight"] = data.get("highlight") or data.get("accent")
    for key in ("accent", "soft", "highlight"):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(data.get(key, ""))):
            raise SystemExit(f'business.yaml: {key} must be a hex colour in quotes, such as "#14453A"')
    return data


business = load_business()
