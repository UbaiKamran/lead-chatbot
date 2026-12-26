import asyncio
import json
import time

import httpx
import pytest

from app import crawler, rag, security

PAGES = {
    "/": '<title>Corner Bakery | Fresh bread</title><meta property="og:site_name" content="Corner Bakery"><nav>Menu</nav><h1>Corner Bakery</h1>'
         '<p>We bake sourdough bread every morning in our small stone oven and sell it until it runs out.</p>'
         '<a href="/prices">Prices</a><a href="/private/plan">x</a><a href="https://other.example/">o</a><a href="/jump">j</a><a href="/logo.png">i</a>'
         + "".join(f'<a href="/p{i}">p</a>' for i in range(20)),
    "/prices": "<title>Prices</title><h2>Bread prices</h2><p>A sourdough loaf costs $7 and a rye loaf costs $6. We also sell cinnamon buns for $3 each.</p>",
}


@pytest.fixture
def web(monkeypatch):
    seen = []

    def handler(request):
        host, path = request.headers["host"], request.url.path
        seen.append((request.url.host, host, path))
        if path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private/", headers={"content-type": "text/plain"})
        if path == "/jump":
            return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data"})
        body = PAGES.get(path, f"<title>{path}</title><p>Page {path} says that the bakery is lovely and open to all.</p>")
        return httpx.Response(200, text=body, headers={"content-type": "text/html"})
    real = httpx.AsyncClient
    monkeypatch.setattr(crawler.httpx, "AsyncClient", lambda **k: real(transport=httpx.MockTransport(handler)))
    safe = security.resolve_public

    async def resolve(host, port):
        return "93.184.215.14" if host.endswith("bakery.example") else await safe(host, port)
    monkeypatch.setattr(crawler, "resolve_public", resolve)
    return seen


def _run(server, url):
    r = server.post("/api/try", json={"url": url})
    if r.status_code != 200:
        return None, [{"stage": "failed", "text": r.json()["error"]}]
    text = server.get(f"/api/try/{r.json()['id']}/events").text
    return r.json()["id"], [json.loads(x[6:]) for x in text.split("\n") if x.startswith("data: ")]


def test_reads_a_site_and_answers_about_it(server, web, model, visitor):
    job, events = _run(server, "bakery.example")
    assert events[-1]["stage"] == "ready" and events[-1]["name"] == "Corner Bakery" and events[-1]["suggestions"] == ["How much is a sourdough loaf?", "Do you sell cinnamon buns?"]
    pages = [p for _, _, p in web if p != "/robots.txt"]
    assert len(pages) <= crawler.MAX_PAGES and "/private/plan" not in pages and "/logo.png" not in pages
    assert {ip for ip, _, _ in web} == {"93.184.215.14"}, "only the checked address may be contacted"
    assert not any("other.example" in h for _, h, _ in web)
    r = visitor.say("How much is a sourdough loaf?", workspace=job)
    assert "$7" in r["text"] and r["sources"][0]["url"].startswith("https://bakery.example/")
    assert not any("sourdough" in h["text"] for h in rag.search("default", "sourdough loaf"))
    assert not any("whitening" in h["text"] for h in rag.search(job, "teeth whitening"))


@pytest.mark.parametrize("url", [
    "http://localhost", "http://127.0.0.1", "http://127.1", "http://2130706433", "http://0x7f000001", "http://[::1]", "http://[::ffff:127.0.0.1]",
    "http://10.0.0.5", "http://192.168.1.1", "http://172.16.0.1", "http://169.254.169.254", "http://100.64.0.1", "http://0.0.0.0", "http://[fd00::1]", "http://[64:ff9b::7f00:1]"])
def test_private_addresses_are_blocked(server, url):
    _, events = _run(server, url)
    assert events[-1]["stage"] == "failed" and not any(e["stage"] == "page" for e in events), events


@pytest.mark.parametrize("url", ["ftp://example.com", "file:///etc/passwd", "http://a:b@example.com", "http://example.com:8080", "javascript:alert(1)", "not a site"])
def test_strange_addresses_are_refused(server, url):
    assert server.post("/api/try", json={"url": url}).status_code == 422


def test_name_with_one_private_address_is_blocked(monkeypatch):
    async def go():
        loop = asyncio.get_running_loop()

        async def both(*_, **__):
            return [(2, 1, 6, "", ("93.184.215.14", 80)), (2, 1, 6, "", ("10.0.0.1", 80))]
        monkeypatch.setattr(loop, "getaddrinfo", both)
        with pytest.raises(security.BlockedAddress):
            await security.resolve_public("rebind.example", 80)
    asyncio.run(go())


def test_robots_disallow_all_stops(server, monkeypatch, web):
    from protego import Protego

    async def nothing(_):
        return Protego.parse("User-agent: *\nDisallow: /")
    monkeypatch.setattr(crawler, "robots_for", nothing)
    _, events = _run(server, "bakery.example")
    assert events[-1]["stage"] == "failed" and "robots.txt" in events[-1]["text"]


def test_expired_workspace(server):
    r = server.post("/api/widget/chat", json={"message": "hi", "workspace": "a" * 24})
    assert r.status_code == 404


def test_old_workspaces_are_deleted(server, web, model):
    job, _ = _run(server, "bakery.example")
    crawler.jobs[job].created = time.monotonic() - crawler.KEEP - 1
    asyncio.run(crawler.cleanup())
    assert job not in crawler.jobs and not rag.search(job, "bread")


def test_many_websites_never_break_the_main_search(server):
    """Chroma lost the main collection after about 20 extra ones, so websites stay out of it."""
    for n in range(40):
        rag.index(f"{n:024x}", "page0", "Shop", [("Prices", f"Item number {n} costs ${n} in this shop.")])
        assert rag.search("default", "teeth whitening price")[0]["title"] == "Prices"
    for n in range(40):
        rag.drop_workspace(f"{n:024x}")
