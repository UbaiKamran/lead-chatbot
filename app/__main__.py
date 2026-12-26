import socket
import sys

import uvicorn

from .config import ensure_secrets, env, settings

new = ensure_secrets()
host, port = env("HOST", "127.0.0.1"), int(env("PORT", "8000"))
try:
    socket.create_connection(("127.0.0.1", port), timeout=1).close()
    sys.exit(f"\n  Port {port} is already used by another program. Close it, or add PORT={port + 2} to .env and start again.\n")
except OSError:
    pass  # nothing answers, so the port is free
shown = "localhost" if host in ("0.0.0.0", "127.0.0.1") else host
print(f"\n  Website    http://{shown}:{port}\n  Dashboard  http://{shown}:{port}/dashboard")
print(f"  Password   {new}  (saved in .env)\n" if new else "  Password   see DASHBOARD_PASSWORD in .env\n", flush=True)
if not settings.llm_key:
    print("  No AI key found in .env, so the chat will only take leads.\n", flush=True)
# One process on purpose: live updates and chat sessions are kept in memory.
uvicorn.run("app.main:app", host=host, port=port, log_level="warning", timeout_graceful_shutdown=2)
