"""Synthetic Chromium test for the local WAHA field-measurement gate.

Run with Python Playwright: python tests/test_field_log.py
Set CHROMIUM_BIN to use a local Chromium executable if needed.
The site is served from fixtures, with no live requests, device location or clipboard writes.
"""
import csv
from io import StringIO
import json
import os
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright


SITE = Path(__file__).resolve().parents[1] / "site"
BASE = "https://waha-field-fixture.test"
KEY = "waha.field"
COLS = ["block", "date", "status_at_visit", "ec_dsm", "salt_crust", "drippers_ok_of_10", "palms", "water", "photo", "consent", "note"]
LEGACY_ROW = dict(zip(COLS, [90002, "2000-01-01", "healthy", "1.9", "none", "not checked", "", "not known", "", "yes", 'older synthetic "check", retained']))
LEGACY = json.dumps([LEGACY_ROW], indent=2)


def feature(block, active=False, ha=2):
    return {"type": "Feature", "properties": {
        "id": block, "status": "declining" if active else "healthy", "active": active,
        "ha": ha, "lat": 23.13, "lon": 53.78,
    }}


DATA = {"features": [feature(90001, active=True), feature(90002), feature(90003, ha=.5)]}


def open_page(browser, dataset=DATA, stored=None, site=SITE):
    page = browser.new_page(locale="en-US", viewport={"width": 390, "height": 844})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    saved = json.dumps(stored)
    page.add_init_script(f"""
      if ({saved} !== null && localStorage.getItem('{KEY}') === null) localStorage.setItem('{KEY}', {saved});
      window.copied = [];
      Object.defineProperty(navigator,"clipboard",{{value:{{writeText:async text => window.copied.push(text)}}}});
    """)

    def serve(route):
        url = route.request.url
        if not url.startswith(BASE + "/"):
            return route.abort()
        path = urlparse(url).path
        if path == "/data/units.geojson":
            if dataset is None:
                return route.fulfill(status=503, body="synthetic outage")
            return route.fulfill(json=dataset)
        allowed = {"/field.html": "text/html", "/assets/waha.js": "application/javascript", "/assets/waha.css": "text/css"}
        if path in allowed:
            return route.fulfill(content_type=allowed[path], body=(site / path[1:]).read_bytes())
        return route.abort()

    page.route("**/*", serve)
    page.goto(BASE + "/field.html")
    return page, errors


def raw(page):
    return page.evaluate("localStorage.getItem('waha.field')")


def choose(page, value):
    field = page.locator("#fcons")
    field.press("Home" if value == "yes" else "End")
    expect(field).to_have_value(value)


def submit(page):
    page.get_by_role("button", name="Save check", exact=True).press("Enter")


def force_submit(page):
    page.locator("#f").evaluate("form => form.dispatchEvent(new Event('submit', {cancelable:true}))")


def read_csv(page):
    page.get_by_role("button", name="Copy all as CSV", exact=True).press("Enter")
    expect(page.locator("#msg")).to_have_text("Copied saved checks as CSV.")
    reader = csv.DictReader(StringIO(page.evaluate("window.copied.at(-1)")))
    rows = list(reader)
    assert reader.fieldnames == COLS
    return rows


def check_gate(browser):
    page, errors = open_page(browser, stored=LEGACY)
    try:
        expect(page.locator("#list .visit")).to_have_count(2)
        expect(page.locator("#list")).to_contain_text("status hidden")
        expect(page.locator("#list")).not_to_contain_text("#90003")
        expect(page.locator("#fcons")).to_have_value("")
        expect(page.locator("#msg")).to_have_role("status")

        page.locator("#fb").fill("90001")
        page.locator("#fec").fill("6.4")
        submit(page)
        expect(page.locator("#msg")).to_contain_text("explicitly agrees")
        expect(page.locator("#fcons")).to_be_focused()
        assert raw(page) == LEGACY
        # Prefilled/restored Yes cannot authorize logging without user affirmation.
        page.locator("#fcons").evaluate("el => el.value = 'yes'")
        force_submit(page)
        assert raw(page) == LEGACY

        choose(page, "no")
        expect(page.locator("#fec")).to_have_value("")
        expect(page.locator("#fb")).to_have_value("")
        page.locator("#fb").fill("90001")
        page.locator("#fec").fill("6.4")
        force_submit(page)
        assert raw(page) == LEGACY and page.evaluate("window.copied.length") == 0
        assert [r["note"] for r in read_csv(page)] == [LEGACY_ROW["note"]]

        choose(page, "yes")
        for code in ("", "9-0001", "prefix90001", "090001", "90001a", "99999", "90003", "9999999999999999"):
            page.locator("#fb").fill(code)
            submit(page)
            expect(page.locator("#msg")).to_contain_text("exact block code")
            expect(page.locator("#fb")).to_be_focused()
            assert raw(page) == LEGACY

        page.locator("#fb").fill("#90001")
        for reading in ("", " ", "-1", "NaN", "Infinity", "1e2", "6.4 dS/m", "6.4oops", "1,20"):
            page.locator("#fec").fill(reading)
            submit(page)
            expect(page.locator("#msg")).to_contain_text("EC reading from the meter")
            expect(page.locator("#fec")).to_be_focused()
            assert raw(page) == LEGACY

        page.locator("#fec").fill("0")
        submit(page)
        expect(page.locator("#msg")).to_contain_text("Saved block #90001")
        expect(page.locator("#fcons")).to_have_value("")
        expect(page.locator("#fcons")).to_be_focused()
        assert page.locator("#blind").is_checked()
        rows = json.loads(raw(page))
        assert len(rows) == 2 and rows[0] == LEGACY_ROW
        assert rows[1]["block"] == 90001 and rows[1]["ec_dsm"] == "0" and rows[1]["consent"] == "yes"
        assert rows[1]["salt_crust"] == "" and rows[1]["palms"] == "" and rows[1]["drippers_ok_of_10"] == "not checked"
        expect(page.locator("#cmp .kpi").first).to_contain_text("salt crust at –")
        force_submit(page)
        assert json.loads(raw(page)) == rows

        choose(page, "yes")
        page.locator("#fb").fill("90002")
        page.locator("#fec").fill("6.40")
        page.locator("#fsalt").select_option("patches")
        submit(page)
        rows = json.loads(raw(page))
        assert len(rows) == 3 and rows[2]["ec_dsm"] == "6.40" and rows[2]["salt_crust"] == "patches"
        expect(page.locator("#cmp")).to_contain_text("salt crust at 1 of 2 checked")
        page.reload()
        expect(page.locator("#tt tr")).to_have_count(4)
        assert json.loads(raw(page)) == rows
        exported = read_csv(page)
        assert exported == [{k: str(r[k]) for k in COLS} for r in rows]
        assert not errors, errors
    finally:
        page.close()


def check_unavailable_data(browser):
    for dataset in (None, {"features": [feature(90001), feature(90001)]}, {"features": [{"properties": {"id":90001}}]}):
        page, errors = open_page(browser, dataset=dataset)
        try:
            expect(page.locator("#list")).to_contain_text("Farm data not available")
            choose(page, "yes")
            page.locator("#fb").fill("90001")
            page.locator("#fec").fill("6.4")
            submit(page)
            assert raw(page) is None and page.evaluate("window.copied.length") == 0
            assert read_csv(page) == []
            assert not errors, errors
        finally:
            page.close()


def check_unreadable_history(browser):
    page, errors = open_page(browser, stored="{unreadable old data")
    try:
        expect(page.locator("#list .visit")).to_have_count(2)
        expect(page.locator("#msg")).to_contain_text("Existing checks could not be read")
        choose(page, "yes")
        page.locator("#fb").fill("90001")
        page.locator("#fec").fill("6.4")
        submit(page)
        expect(page.locator("#msg")).to_contain_text("existing records were not replaced")
        expect(page.locator("#fec")).to_have_value("6.4")
        assert raw(page) == "{unreadable old data" and not errors
    finally:
        page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN"))
        try:
            check_gate(browser)
            check_unavailable_data(browser)
            check_unreadable_history(browser)
        finally:
            browser.close()
    print("PASS: explicit permission, exact listed block and measured soil EC, no default observations, unchanged history and CSV, failure closed.")
