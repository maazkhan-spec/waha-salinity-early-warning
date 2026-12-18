"""Verify WAHA's printable visit sheet using actual checked-in public data.

Run: CHROMIUM_BIN=/path/to/chromium python tests/test_visit_list_print.py
Requires Playwright and pdftotext. Browser requests are fixture-only; the
native Print button is observed without launching a printer or contacting a farm.
"""
import csv
from io import StringIO
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


SITE = Path(__file__).resolve().parents[1] / "site"
BASE = "https://waha-visit-print.test/project/"
UNITS = json.loads((SITE/"data/units.geojson").read_bytes())
SUMMARY = json.loads((SITE/"data/summary.json").read_bytes())
def stake(b):
    return b["ha"] * max(0, 1 - (b["recent"] if b.get("recent") is not None else 1))
RANKED = sorted([f["properties"] for f in UNITS["features"] if f["properties"]["active"]],
                key=stake, reverse=True)


def open_page(browser, data=SUMMARY):
    page = browser.new_page(viewport={"width":390,"height":844}, color_scheme="dark", accept_downloads=True)
    errors = []
    page.on("pageerror",lambda error:errors.append(str(error)))
    page.add_init_script("window.prints=0; window.print=()=>window.prints++;")
    def route(h):
        url = h.request.url
        if not url.startswith(BASE):
            return h.abort()
        path = urlsplit(url).path[len("/project/"):]
        if path=="data/summary.json":
            if data is None: return h.fulfill(status=503,body="fixture outage")
            return h.fulfill(json=data)
        allowed = {"index.html":"text/html", "assets/waha.css":"text/css",
                   "assets/waha.js":"application/javascript", "data/units.geojson":"application/json"}
        if path not in allowed:
            return h.abort()
        return h.fulfill(path=SITE/path,content_type=allowed[path])
    page.route("**/*",route)
    page.goto(BASE+"index.html#visit")
    return page, errors


def pdf_text(page, paper="A4"):
    pdf = page.pdf(format=paper, print_background=False)
    return subprocess.run(["pdftotext","-layout","-","-"],input=pdf,capture_output=True,check=True).stdout.decode()


def check(browser):
    page, errors = open_page(browser)
    try:
        rows = page.locator("#vt tbody tr")
        top = RANKED[:20]
        expect(rows).to_have_count(len(top))
        expect(page.get_by_role("columnheader",name="First replay alert")).to_be_visible()
        expect(page.get_by_role("columnheader",name="12-month median vigour")).to_be_visible()
        expect(page.locator("#visitVigour")).to_contain_text("available quarterly canopy observations")
        expect(page.locator("#visitVigour code")).to_have_text("vigour_now")
        expect(rows.filter(has_text="#1407")).to_contain_text("69%")
        expect(page.locator("#visitTiming")).to_contain_text("not how long an alert stayed active")
        expect(page.locator("#visitTiming code")).to_have_text("alert_since")
        expect(rows.filter(has_text="#650")).to_contain_text("Jul 2021")
        expect(rows.first.get_by_role("button",name=f"#{top[0]['id']}",exact=True)).to_be_visible()
        expect(rows.first.get_by_role("link",name="Directions",exact=True)).to_have_attribute(
            "href",f"https://www.google.com/maps/dir/?api=1&destination={top[0]['lat']},{top[0]['lon']}")
        expect(page.locator("#visitPrintDate")).to_be_hidden()
        assert page.evaluate("window.prints") == 0
        with page.expect_download() as event:
            page.locator("#csv").press("Enter")
        received = event.value
        assert received.suggested_filename == f"waha_visit_first_{SUMMARY['last']}.csv"
        csv_text = Path(received.path()).read_text()
        assert csv_text.splitlines()[0]=="rank,block,ha,vigour_now,alert_since,at_stake_ha,lat,lon"
        parsed = list(csv.DictReader(StringIO(csv_text)))
        assert [int(row["block"]) for row in parsed] == [b["id"] for b in RANKED]
        assert [row["alert_since"] for row in parsed] == [b.get("alert") or "" for b in RANKED]
        assert [float(row["vigour_now"]) if row["vigour_now"] else None for row in parsed] == [b.get("recent") for b in RANKED]
        assert [float(row["lat"]) for row in parsed] == [b["lat"] for b in RANKED]
        assert [float(row["lon"]) for row in parsed] == [b["lon"] for b in RANKED]
        page.locator("#prt").press("Enter")
        assert page.evaluate("window.prints") == 1
        page.emulate_media(media="print")
        expect(page.locator("#visitPrintDate")).to_be_visible()
        expect(rows.first.get_by_role("link",name="Directions")).to_be_hidden()
        for size in ("A4","Letter"):
            txt = pdf_text(page,size)
            flattened = " ".join(txt.split())
            quarter = page.evaluate("date=>window.WAHA.snapshotQuarter(date)", SUMMARY["last"])
            assert quarter and f"{quarter} satellite snapshot" in flattened
            assert f"mosaic label {SUMMARY['last']}" in flattened and "not a live feed" in flattened
            assert f"top {len(top)} of {len(RANKED)} flagged blocks" in flattened
            assert "Latitude, longitude" in flattened
            assert "12-month median vigour" in flattened and "Vigour in snapshot" not in flattened
            assert "median of available quarterly canopy observations" in flattened
            assert re.search(r"#1407\b[^\n]*69%",txt)
            assert "First replay alert" in flattened and "On alert since" not in flattened
            assert "not how long an alert stayed active" in flattened
            assert re.search(r"#650\b[^\n]*Jul 2021",txt)
            assert "Ask the owner or manager for permission" in flattened
            assert "Directions" not in txt and "Download all as CSV" not in txt
            for b in top:
                expected = f"{b['lat']:.4f}, {b['lon']:.4f}"
                assert re.search(rf"#{b['id']}\b[^\n]*{re.escape(expected)}",txt), (b["id"],expected,size,txt)
            assert not any(re.search(rf"#{b['id']}\b",txt) for b in RANKED[20:])
            assert len([p for p in txt.split("\f") if p.strip()]) == 1
        assert not errors,errors
    finally:
        page.close()


def check_with_bad_summary(browser):
    for data, message in [
        ({**SUMMARY,"last":"2026-02-31"},"date unavailable"),
        ({**SUMMARY,"active_alerts_now":len(RANKED)-1},"map rows disagree"),
        (None,"snapshot unavailable"),
    ]:
        page, errors = open_page(browser,data)
        try:
            page.emulate_media(media="print")
            # The outage message is initially also unavailable, so wait for the site's real network error.
            if data is None:
                expect(page.locator("#panel")).to_contain_text("Could not load data:")
            elif "map rows disagree" in message:
                expect(page.locator("#visitPrintCount")).to_contain_text(message)
            else:
                expect(page.locator("#visitPrintDate")).to_contain_text(message)
            expect(page.locator("#visit")).not_to_have_attribute("data-print-ready","")
            txt = pdf_text(page)
            flattened = " ".join(txt.split())
            assert message in flattened and "No visit ranking printed." in flattened
            assert not re.search(r"#\d+",txt)
            assert not errors,errors
        finally:
            page.close()


if __name__=="__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN"))
        try:
            check(browser)
            check_with_bad_summary(browser)
        finally:
            browser.close()
    print("A4 + Letter print, all shown coordinates, unchanged full CSV, and stale/failure suppression passed.")
