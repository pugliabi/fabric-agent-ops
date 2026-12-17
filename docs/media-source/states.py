"""Pictures of the app in each state the video shows, and where the pointer should go. Writes build/states.json."""
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent / "build"
points = {}

with sync_playwright() as p:
    page = p.chromium.launch(channel="chrome").new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=2)
    page.goto("http://localhost:5198")

    def at(locator, name):
        b = locator.bounding_box()
        points[name] = [b["x"] + min(b["width"] / 2, 120), b["y"] + b["height"] / 2]
        return locator

    def shot(name, wait=700):
        page.wait_for_timeout(wait)
        page.screenshot(path=OUT / f"{name}.jpg", type="jpeg", quality=92)

    def button(name, scope=page):
        return scope.get_by_role("button", name=name, exact=True)

    def hover(index, of, name):
        svg = page.locator("svg:visible").first
        b = svg.bounding_box()
        points[name] = [b["x"] + b["width"] * (0.03 + 0.95 * (index + 0.5) / of), b["y"] + b["height"] * 0.45]
        page.mouse.move(*points[name])

    for tab in ("Active agents", "Total usage", "Agent detail", "Review identities"):
        at(button(tab), tab)

    button("Review identities").click()
    shot("review1")
    first = page.locator(".identity").first
    at(first.locator("select").last, "label").select_option("Agent")
    shot("review2")
    for field, text in (("Name", "Marketing assistant"), ("Owner", "priya@contoso.example"), ("Tool", "Claude Code")):
        at(first.get_by_label(field, exact=True), field).fill(text)
    shot("review3")
    at(button("Save and refresh"), "save").click()
    shot("review4")

    button("Active agents").click()
    at(page.locator(".card").first, "maa")
    page.mouse.move(5, 5)
    shot("active1")
    hover(27, 42, "line")
    shot("active2")
    visible = page.locator("div:not([hidden]) > .panel").first
    at(button("Week", visible), "week").click()
    shot("active3")

    button("Total usage").click()
    page.mouse.move(5, 5)
    shot("usage1", 1200)
    hover(26, 30, "column")
    shot("usage2")
    page.mouse.move(5, 5)
    bars = page.get_by_role("heading", name="Events by agent")
    bars.evaluate("e => window.scrollTo(0, e.getBoundingClientRect().top + scrollY - 250)")
    at(page.locator(".bars button").nth(1), "bar")
    shot("usage3")
    page.locator(".bars button").nth(1).click()
    page.evaluate("window.scrollTo(0, 0)")
    page.mouse.move(5, 5)
    shot("detail1", 1200)
    at(button("7 days"), "seven").click()
    shot("detail2", 1200)
    button("30 days").click()
    page.wait_for_timeout(900)
    page.mouse.move(5, 5)
    page.get_by_role("heading", name="Top 15 items").evaluate("e => window.scrollTo(0, e.getBoundingClientRect().top + scrollY - 420)")
    shot("detail3")
(OUT / "states.json").write_text(json.dumps(points))
print(points)
