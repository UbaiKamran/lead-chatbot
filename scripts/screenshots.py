"""Save clean 1280x720 screenshots to the screenshots folder.

Start the app first, then run: python scripts/screenshots.py
It resets the demo data, then plays the visitor and owner flow for real.
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.config import env, settings  # noqa: E402

BASE = f"http://localhost:{env('PORT', '8000')}"
OUT = ROOT / "screenshots"
SIZE = {"width": 1280, "height": 720}


def reply(page):
    """Wait until the assistant has finished writing."""
    page.wait_for_function("""() => {
      const root = [...document.querySelectorAll('div')].find(d => d.shadowRoot)?.shadowRoot;
      return root && !root.querySelector('.wait') && (root.querySelector('.list').lastElementChild.className !== 'msg me');
    }""", timeout=45000)
    page.wait_for_timeout(500)


def say(page, text):
    page.fill("textarea", text)
    page.keyboard.press("Enter")
    page.wait_for_timeout(150)
    reply(page)


def main():
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        site = browser.new_context(viewport=SIZE).new_page()
        dash = browser.new_context(viewport=SIZE).new_page()
        shot = lambda page, name: (page.screenshot(path=OUT / f"{name}.png"), print("saved", name))

        dash.goto(f"{BASE}/login")
        dash.fill("#password", settings.password)
        dash.click("form .btn")
        dash.wait_for_selector("#live.live:not(.off)")
        assert dash.evaluate("fetch('/api/owner/reset', {method: 'POST'}).then(r => r.status)") == 200
        dash.wait_for_timeout(1200)
        dash.wait_for_selector("#live.live:not(.off)")

        site.goto(BASE)
        site.wait_for_timeout(1600)
        shot(site, "1-landing")
        site.fill("#question", "How much is teeth whitening?")
        site.keyboard.press("Enter")
        site.wait_for_selector(".src", timeout=45000)
        reply(site)
        site.click(".src button")
        site.wait_for_timeout(300)
        shot(site, "2-chat-answer")
        site.click(".quick .main")
        site.wait_for_timeout(150)
        reply(site)
        for text in ("Sara Khan", "sara.khan@example.com", "Teeth whitening", "Tomorrow at 3 pm"):
            say(site, text)
        shot(site, "3-chat-consent")
        site.click(".quick .main")
        dash.wait_for_selector(".who h2:text-is('Sara Khan')")
        dash.wait_for_selector(".step.running")
        dash.wait_for_timeout(250)
        shot(dash, "4-live-timeline")
        dash.wait_for_selector(".step[data-step='sync'].done", timeout=90000)
        dash.wait_for_timeout(1000)
        shot(dash, "5-dashboard")
        dash.click(".send .btn")
        dash.wait_for_selector(".step[data-step='send'].done")
        dash.wait_for_timeout(6500)
        shot(dash, "6-approved")
        dash.goto(f"{BASE}/dashboard/knowledge")
        dash.wait_for_selector(".docs li")
        dash.wait_for_timeout(600)
        shot(dash, "7-knowledge")
        browser.close()


if __name__ == "__main__":
    main()
