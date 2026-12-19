"""Offline Chromium checks of the dashboard keyboard flow with synthetic farm blocks.

Provide the application's pinned Leaflet assets, then run:
  LEAFLET_JS=/path/to/leaflet-1.9.4.js LEAFLET_CSS=/path/to/leaflet-1.9.4.css python tests/test_dashboard_keyboard.py
The files are available at https://unpkg.com/leaflet@1.9.4/dist/leaflet.js and
https://unpkg.com/leaflet@1.9.4/dist/leaflet.css.
Optional: CHROMIUM_BIN=/path/to/chromium. Requires Python Playwright.
All assets are intercepted; no field data, external imagery or messages are used.
"""
from hashlib import sha256
import os
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright


SITE = Path(__file__).resolve().parents[1] / "site"
BASE = "https://waha-keyboard.test"
LEAFLET_URL = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
LEAFLET_SHA = "db49d009c841f5ca34a888c96511ae936fd9f5533e90d8b2c4d57596f4e5641a"
CSS_SHA = "a7837102824184820dfa198d1ebcd109ff6d0ff9a2672a074b9a1b4d147d04c6"
CSS = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"


def fake_block(block, lat, lon, active, ha):
    ring = [[lon, lat], [lon + .001, lat], [lon + .001, lat + .001], [lon, lat + .001], [lon, lat]]
    return {
        "type": "Feature",
        "geometry": {"type": "Polygon", "coordinates": [ring]},
        "properties": {
            "id": block, "status": "declining" if active else "collapsed", "active": active,
            "ha": ha, "lat": lat, "lon": lon, "recent": .3 if active else .1,
            "alert": "2025-03-01", "collapse": None if active else "2026-01-01",
            "lead": None if active else 10,
        },
    }


FEATURES = [fake_block(101, 23.04, 53.73, True, 4), fake_block(102, 23.10, 53.95, True, 1), fake_block(103, 23.07, 54.05, False, 2)]
SERIES = {"dates": ["2017-01-01", "2026-01-01"], "units": {str(i): {"v": [1, .3]} for i in (101, 102, 103)}}
SUMMARY = {
    "units": 3, "area_ha": {"lost_ha": 2}, "share_early_3m": 1,
    "median_lead_months": 10, "active_alerts_now": 2, "years": [2017, 2018],
}


def test_page(browser, leaflet, series="pending", hold_summary=None, map_available=True):
    page = browser.new_page(viewport={"width": 1100, "height": 800}, reduced_motion="reduce")
    errors, requests = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def route_request(route):
        url = route.request.url
        path = urlparse(url).path
        if url == LEAFLET_URL:
            if not map_available:
                return route.abort()
            return route.fulfill(body=leaflet[0], content_type="application/javascript")
        if url == CSS:
            if not map_available:
                return route.abort()
            return route.fulfill(body=leaflet[1], content_type="text/css")
        if not url.startswith(BASE + "/"):
            return route.abort()
        if path == "/data/units.geojson":
            return route.fulfill(json={"type": "FeatureCollection", "features": FEATURES})
        if path == "/data/summary.json":
            if hold_summary is not None:
                hold_summary.append(route)
                return
            return route.fulfill(json=SUMMARY)
        if path == "/data/series.json":
            requests.append(route)
            if series == "failure" and len(requests) == 1:
                return route.fulfill(status=503, body="temporary synthetic outage")
            if series == "incomplete" and len(requests) == 1:
                return route.fulfill(json={**SERIES, "units": {"101": SERIES["units"]["101"]}})
            if series != "pending":
                return route.fulfill(json=SERIES)
            return  # Simulate a slow record fetch until that test supplies the response.
        files = {
            "/index.html": "text/html", "/assets/waha.js": "application/javascript",
            "/assets/waha.css": "text/css",
        }
        if path in files:
            return route.fulfill(body=(SITE / path[1:]).read_bytes(), content_type=files[path])
        route.abort()

    page.route("**/*", route_request)
    return page, requests, errors


def heading(page, block):
    h = page.get_by_role("heading", name=f"Farm block #{block}", exact=False)
    expect(h).to_be_visible()
    return h


def test_selection_and_player(browser, leaflet):
    page, requests, errors = test_page(browser, leaflet)
    try:
        page.goto(BASE + "/index.html")
        first = page.locator('#vt button[data-id="101"]')
        first.press("Enter")
        expect(page.locator("#farmDetails")).to_have_attribute("aria-busy", "true")
        expect(first).to_be_focused()
        requests[0].fulfill(json=SERIES)
        expect(heading(page, 101)).to_be_focused()
        page.keyboard.press("Tab")
        expect(page.locator('#tabs button[data-l="ur"]')).to_be_focused()

        second = page.locator('#vt button[data-id="102"]')
        second.click()
        expect(heading(page, 102)).not_to_be_focused()
        first.press("Space")
        expect(heading(page, 101)).to_be_focused()
        # The actual Leaflet map centers the selected synthetic polygon.
        heading(page, 101).evaluate("el => el.dataset.beforeMapClick = 'yes'")
        page.locator("#map").click()
        expect(heading(page, 101)).not_to_have_attribute("data-before-map-click", "yes")
        expect(heading(page, 101)).not_to_be_focused()
        assert len(requests) == 1, "selection must reuse the loaded series"

        play = page.get_by_role("button", name="Play time-lapse", exact=True)
        expect(play).to_contain_text("Play")
        play.press("Enter")
        pause = page.get_by_role("button", name="Pause time-lapse", exact=True)
        expect(pause).to_contain_text("Pause")
        expect(page.locator("#yr")).to_have_value("2018")
        pause.press("Space")
        expect(play).to_contain_text("Play")
        expect(play).to_be_focused()
        assert not errors, errors
    finally:
        page.close()


def test_no_focus_theft(browser, leaflet):
    page, requests, errors = test_page(browser, leaflet)
    try:
        page.goto(BASE + "/index.html#b103")
        expect(page.locator("#farmDetails")).to_have_attribute("aria-busy", "true")
        page.locator('#vt button[data-id="101"]').press("Enter")
        page.locator('#vt button[data-id="102"]').press("Enter")
        page.keyboard.press("Tab")
        directions = page.locator("#vt tbody tr").nth(1).get_by_role("link", name="Directions")
        expect(directions).to_be_focused()
        assert len(requests) == 1, "overlapping selections must share the fetch"
        requests[0].fulfill(json=SERIES)
        expect(heading(page, 102)).not_to_be_focused()
        expect(directions).to_be_focused()
        expect(page.locator("#farmDetails")).not_to_have_attribute("aria-busy", "true")
        assert not errors, errors

        boot, _, boot_errors = test_page(browser, leaflet, series="ready")
        try:
            boot.goto(BASE + "/index.html#b103")
            expect(heading(boot, 103)).not_to_be_focused()
            assert boot.evaluate("document.activeElement === document.body") and not boot_errors
        finally:
            boot.close()
    finally:
        page.close()


def test_player_waits(browser, leaflet):
    summary_requests = []
    page, _, errors = test_page(browser, leaflet, hold_summary=summary_requests)
    try:
        page.goto(BASE + "/index.html")
        play = page.get_by_role("button", name="Play time-lapse", exact=True)
        expect(play).to_be_disabled()
        page.locator("#play").evaluate("b => b.click()")
        assert page.get_by_role("button", name="Pause time-lapse", exact=True).count() == 0
        summary_requests[0].fulfill(json={**SUMMARY, "years": [2017, "not a year", 2017]})
        expect(page.locator('#vt button[data-id="101"]')).to_be_visible()
        expect(play).to_be_disabled()
        assert not errors, errors
    finally:
        page.close()


def test_retry_and_shortcut(browser, leaflet, series):
    page, requests, errors = test_page(browser, leaflet, series=series)
    try:
        page.goto(BASE + "/index.html")
        shortcut = page.get_by_role("button", name="Show a selected early-warning example")
        shortcut.press("Enter")
        expect(page.locator("#farmStatus")).to_contain_text("Choose a farm again to retry")
        expect(shortcut).to_be_focused()
        shortcut.press("Space")
        target = heading(page, 103)
        expect(target).to_be_focused()
        page.keyboard.press("Tab")
        expect(page.get_by_role("link", name="Send this card on WhatsApp")).to_be_focused()
        assert len(requests) == 2 and not errors, errors
    finally:
        page.close()


def test_read_only_fallback_without_leaflet(browser, leaflet):
    page, requests, errors = test_page(browser, leaflet, series="ready", map_available=False)
    try:
        page.set_viewport_size({"width": 390, "height": 844})
        # Keep map-only deep-link parameters present as well as a valid block.
        page.goto(BASE + "/index.html?view=veg&c=23.05,53.85,12#b103")
        expect(page.locator("#mapStatus")).to_have_role("status")
        expect(page.locator("#mapStatus")).to_contain_text("Interactive map unavailable")
        expect(page.locator("#map")).to_be_hidden()
        expect(page.locator("#mapControls")).to_be_hidden()
        expect(page.get_by_role("button", name="Play time-lapse")).to_have_count(0)
        expect(page.locator("#kpis")).to_contain_text("farm blocks watched")
        expect(page.locator("#vt tbody tr")).to_have_count(2)
        expect(heading(page, 103)).not_to_be_focused()
        expect(page.locator("#vt tbody a").first).to_have_attribute("target", "_blank")
        page.locator('#vt button[data-id="101"]').press("Enter")
        expect(heading(page, 101)).to_be_focused()
        page.keyboard.press("Tab")
        expect(page.locator('#tabs button[data-l="ur"]')).to_be_focused()
        with page.expect_download() as pending:
            page.get_by_role("button", name="Download all as CSV").press("Enter")
        assert pending.value.suggested_filename == "waha_visit_first_latest.csv"

        page.evaluate("""() => {
            window.scrollTargets = [];
            const scroll = Element.prototype.scrollIntoView;
            Element.prototype.scrollIntoView = function(...args) {
                window.scrollTargets.push(this.id);
                return scroll.apply(this, args);
            };
        }""")
        page.locator('#vt button[data-id="102"]').click()
        expect(heading(page, 102)).not_to_be_focused()
        targets = page.evaluate("window.scrollTargets")
        assert targets == ["farmDetailsTitle"]
        expect(heading(page, 102)).to_be_in_viewport()
        assert len(requests) == 1

        page.goto(BASE + "/index.html?view=change&c=23.05,53.85,12#b103")
        expect(page.locator("#mapStatus")).to_contain_text("Interactive map unavailable")
        expect(heading(page, 103)).not_to_be_focused()
        expect(page.locator("#vt tbody tr")).to_have_count(2)
        assert not errors, errors
    finally:
        page.close()


if __name__ == "__main__":
    leaflet = (Path(os.environ["LEAFLET_JS"]).read_bytes(), Path(os.environ["LEAFLET_CSS"]).read_bytes())
    assert sha256(leaflet[0]).hexdigest() == LEAFLET_SHA, "Expected the pinned Leaflet 1.9.4 JavaScript"
    assert sha256(leaflet[1]).hexdigest() == CSS_SHA, "Expected the pinned Leaflet 1.9.4 stylesheet"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN"))
        try:
            test_selection_and_player(browser, leaflet)
            test_no_focus_theft(browser, leaflet)
            for series in ("failure", "incomplete"):
                test_retry_and_shortcut(browser, leaflet, series)
            test_player_waits(browser, leaflet)
            test_read_only_fallback_without_leaflet(browser, leaflet)
        finally:
            browser.close()
    print("PASS: Enter/Space focus and next Tab, no boot/map/pointer/stale focus shift, single series load and retry, synchronized play/pause, and read-only dashboard under Leaflet outage.")
