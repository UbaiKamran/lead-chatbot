"""Commands: reset (clear data, load 6 sample leads), password (show dashboard login)."""
import asyncio
import sys

import httpx

from app.config import business, ensure_secrets, env, settings


def reset() -> None:
    if not business.get("demo"):
        sys.exit("Reset works only when demo is true in business.yaml.")
    base = f"http://127.0.0.1:{env('PORT', '8000')}"
    try:
        # A running server owns the search index, so ask it to do the reset.
        with httpx.Client(base_url=base, timeout=60, trust_env=False) as http:
            if http.get("/health").json().get("ok"):
                http.post("/api/login", json={"password": settings.password}).raise_for_status()
                http.post("/api/owner/reset").raise_for_status()
                print("Done. The running demo was reset and 6 sample leads were loaded.")
                return
    except httpx.ConnectError:
        pass
    except (httpx.HTTPError, ValueError) as error:
        sys.exit(f"A server is running on port {env('PORT', '8000')}, but it refused the reset: {error}")
    from app import samples
    asyncio.run(samples.reset())
    print("Done. 6 sample leads were loaded. Start the app to see them.")


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    ensure_secrets()
    if command == "reset":
        reset()
    elif command == "password":
        print(settings.password)
    else:
        sys.exit("Use: python manage.py reset | password")
