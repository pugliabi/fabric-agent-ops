"""Screenshots of the app on invented data. Needs the demo server (see README.md here)."""
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "images"
TABS = {"Active agents": "app-active-agents", "Total usage": "app-total-usage", "Agent detail": "app-agent-detail",
        "Review identities": "app-review-identities"}

with sync_playwright() as p:
    page = p.chromium.launch(channel="chrome").new_page(viewport={"width": 1240, "height": 860}, device_scale_factor=2)
    page.on("pageerror", lambda e: print("PAGE ERROR", e))
    page.goto("http://localhost:5198")
    for tab, name in TABS.items():
        page.get_by_role("button", name=tab, exact=True).click()
        page.wait_for_timeout(1200)
        page.screenshot(path=OUT / f"{name}.png")
