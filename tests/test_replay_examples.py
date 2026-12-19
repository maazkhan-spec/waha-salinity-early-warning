"""Offline Chromium check of WAHA's historical example navigation and timing."""
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright


SITE = Path(__file__).resolve().parents[1] / "site"
BASE = "https://waha-replay.test/project/"
FILES = {
    "index.html":"text/html", "assets/waha.js":"application/javascript",
    "assets/waha.css":"text/css", "data/summary.json":"application/json",
    "data/units.geojson":"application/json", "data/series.json":"application/json",
}


def open_case(browser, width, hash_="", late_only=False):
    page = browser.new_page(viewport={"width":width,"height":844}, has_touch=True)
    errors, outbound = [], []
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("request",lambda req:outbound.append(req.url) if "wa.me" in req.url else None)
    def route(r):
        url = r.request.url
        if not url.startswith(BASE):
            return r.abort()
        path = urlsplit(url).path.removeprefix("/project/")
        if path not in FILES:
            return r.abort()
        if late_only and path=="data/units.geojson":
            units = json.loads((SITE/path).read_bytes())
            units["features"] = [f for f in units["features"] if f["properties"]["id"] == 50]
            return r.fulfill(json=units)
        return r.fulfill(path=SITE/path,content_type=FILES[path])
    page.route("**/*",route)
    page.goto(BASE+"index.html"+hash_)
    return page, errors, outbound


def detail(page, block, timing, arabic):
    heading = page.get_by_role("heading",name=f"Farm block #{block}",exact=False)
    expect(heading).to_be_visible()
    expect(page.locator("#collapseTiming")).to_have_text(timing)
    ar = page.locator("#collapseTimingAr")
    expect(ar).to_have_attribute("lang","ar")
    expect(ar).to_have_attribute("dir","rtl")
    expect(ar).to_contain_text(arabic)
    assert page.url.endswith(f"#b{block}")
    owner = urlsplit(page.locator("#send").get_attribute("href"))
    text = parse_qs(owner.query)["text"][0]
    assert owner.netloc=="wa.me" and text.endswith(f"#b{block}") and timing not in text
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    return heading


def check(browser):
    page, errors, outbound = open_case(browser,320)
    try:
        expect(page.locator("#snapshot")).to_contain_text("Q4 2026")
        expect(page.get_by_role("button",name="Show a selected early-warning example")).to_be_visible()
        group = page.locator("#replayExamples")
        expect(group).to_contain_text("not a representative sample")
        expect(group).to_contain_text("not delivered alerts")
        early = page.get_by_role("link",name="Early alert example (#413)")
        late = page.get_by_role("link",name="Late alert example (#50)")
        expect(early).to_have_attribute("href","#b413")
        expect(late).to_have_attribute("href","#b50")
        early.press("Enter")
        expect(detail(page,413,"First replay alert 48 months before the collapse threshold.","قبل")).to_be_focused()
        late.press("Enter")
        expect(detail(page,50,"First replay alert 3 months after the collapse threshold.","بعد")).to_be_focused()
        expect(page.locator("#farmDetails")).not_to_contain_text("-3 months")
        page.go_back()
        detail(page,413,"First replay alert 48 months before the collapse threshold.","قبل")
        page.go_back()
        expect(page.get_by_role("button",name="Show a selected early-warning example")).to_be_visible()
        assert not page.locator("#collapseTiming").count()
        late.press("Enter")
        detail(page,50,"First replay alert 3 months after the collapse threshold.","بعد")
        page.reload()
        expect(detail(page,50,"First replay alert 3 months after the collapse threshold.","بعد")).not_to_be_focused()
        # A judge who starts with replay evidence can still open the worker-audio demo.
        alert = page.get_by_role("button",name="Show a farm on alert")
        expect(alert).to_be_visible()
        alert.press("Enter")
        expect(page.locator("#farmDetailsTitle")).to_be_focused()
        expect(page.get_by_role("heading",name="Voice note for the worker")).to_be_visible()
        expect(alert).to_be_visible()
        early.press("Enter")
        expect(detail(page,413,"First replay alert 48 months before the collapse threshold.","قبل")).to_be_focused()
        assert not page.locator("#au").count()
        visit_block = page.locator("#vt tbody button").first
        block = visit_block.inner_text()
        visit_block.tap()
        heading = page.locator("#farmDetailsTitle")
        expect(heading).to_contain_text(block)
        expect(heading).to_be_in_viewport()
        assert 0 <= heading.bounding_box()["y"] <= 80
        expect(heading).not_to_be_focused()
        expect(alert).to_be_visible()
        assert not errors and not outbound
    finally:
        page.close()
    page, errors, outbound = open_case(browser,390,"#b84")
    try:
        expect(detail(page,84,"First replay alert and collapse threshold in the same satellite observation.","الرصد نفسه")).not_to_be_focused()
        assert page.evaluate("""() => {
          const t = window.WAHA.firstAlertTiming;
          const late = {alert:"2020-07-15",collapse:"2020-04-15",lead:-3};
          return t({...late,lead:3}) === null && t({...late,lead:null}) === null &&
            t({...late,alert:"2020-02-31"}) === null && t({...late,collapse:null}) === null;
        }""")
        assert not errors and not outbound
    finally:
        page.close()
    page, errors, outbound = open_case(browser,390,late_only=True)
    try:
        expect(page.locator("#snapshot")).to_contain_text("Q4 2026")
        page.get_by_role("button",name="Show a selected early-warning example").press("Enter")
        expect(page.locator("#farmStatus")).to_contain_text("No selected early-warning example")
        assert not page.locator("#collapseTiming").count()
        assert not errors and not outbound
    finally:
        page.close()


if __name__=="__main__":
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN"))
        try:
            check(b)
        finally:
            b.close()
    print("Real early, late and same-observation cases: matched English/Arabic timing, navigation and no late fallback.")
