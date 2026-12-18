"""Offline Playwright regression for the worker voice-download affordance.

Run: CHROMIUM_BIN=/path/to/chromium python tests/test_worker_audio_download.py
Uses repo MP3s only and synthetic blocks. No external browser requests.
"""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
from threading import Event, Thread
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright


SITE = Path(__file__).resolve().parents[1] / "site"
PREFIX = "/waha-project/"
LANGS = {"ur":"Urdu", "hi":"Hindi", "ml":"Malayalam", "bn":"Bengali",
         "ps":"Pashto", "ar":"Arabic", "en":"English"}
ASSETS = {f"data/voice/alert_{code}.mp3": code for code in LANGS}
BLOCKS = []
for block, status, active in [(34,"declining",True),(35,"declining",False),
                              (36,"healthy",False),(37,"collapsed",False)]:
    BLOCKS.append({"type":"Feature", "properties":{"id":block, "status":status, "active":active,
        "ha":2, "lat":23.1, "lon":53.6, "recent":.5, "alert":"2025-01-15"}})
SERIES = {"dates":["2017-01-15","2026-10-15"], "units":{str(i):{"v":[1,.5]} for i in range(34,38)}}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        path = urlsplit(self.path).path
        if not path.startswith(PREFIX):
            return self.send_error(404)
        path = path[len(PREFIX):]
        status, extra = 200, {}
        if path in ("data/summary.json","data/units.geojson","data/series.json"):
            if path.endswith("summary.json"):
                body = (SITE/path).read_bytes()
            else:
                body = json.dumps(SERIES if path.endswith("series.json") else {"features":BLOCKS}).encode()
            mime = "application/json"
        elif path in ASSETS:
            mode = self.server.voice_modes.get(ASSETS[path])
            if mode == "missing":
                return self.send_error(404)
            if mode == "hold":
                self.server.delayed.set()
                self.server.release.wait(timeout=12)
            body = b"Not audio" if mode == "malformed" else (SITE/path).read_bytes()
            mime = "audio/mpeg"
            range_match = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range",""))
            if range_match:
                total = len(body)
                start = int(range_match[1])
                end = min(int(range_match[2]), total-1) if range_match[2] else total-1
                if not (0 <= start <= end):
                    return self.send_error(416)
                status = 206
                extra["Content-Range"] = f"bytes {start}-{end}/{total}"
                body = body[start:end+1]
            extra["Accept-Ranges"] = "bytes"
        else:
            mime = {"index.html":"text/html", "assets/waha.js":"application/javascript",
                    "assets/waha.css":"text/css"}.get(path)
            if not mime:
                return self.send_error(404)
            body = (SITE/path).read_bytes()
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        for name,value in extra.items(): self.send_header(name,value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass  # A language change can cancel the superseded media request.


@contextmanager
def fixture():
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as srv:
        srv.voice_modes, srv.delayed, srv.release = {}, Event(), Event()
        th = Thread(target=srv.serve_forever,daemon=True)
        th.start()
        try:
            yield srv, f"http://127.0.0.1:{srv.server_port}{PREFIX}"
        finally:
            srv.release.set()
            srv.shutdown()
            th.join()


def check(browser, srv, base):
    page = browser.new_page(viewport={"width":390,"height":844}, accept_downloads=True)
    errors, downloads = [], []
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
    page.on("pageerror",lambda err: errors.append(str(err)))
    page.on("download",lambda obj:downloads.append(obj))
    try:
        page.goto(base+"index.html#b34")
        expect(page.get_by_role("heading",name="Farm block #34",exact=False)).to_be_visible()
        audio = page.locator("#au")
        link = page.locator("#workerDownload")
        owner = page.locator("#send").get_attribute("href")
        owner_text = parse_qs(urlsplit(owner).query)["text"][0]
        assert "#b34" in owner_text and ".mp3" not in owner_text
        assert page.locator("#au").evaluate("a => a.paused")
        assert not downloads

        def choose(code):
            page.locator(f'#tabs button[data-l="{code}"]').press("Enter")

        def available(code):
            path = f"data/voice/alert_{code}.mp3"
            expect(link).to_have_accessible_name(f"Download worker voice note ({LANGS[code]})")
            expect(link).to_have_attribute("href",base+path)
            expect(link).to_have_attribute("download",f"WAHA-worker-alert-{code}.mp3")
            expect(link).to_be_visible()
            assert audio.evaluate("a => a.currentSrc") == base+path

        available("ur")
        srv.voice_modes["hi"] = "hold"
        with page.expect_request("**/data/voice/alert_hi.mp3"):
            choose("hi")
        expect(link).to_be_hidden()
        assert link.get_attribute("href") is None
        choose("bn")
        available("bn")
        srv.release.set()
        available("bn")  # A late Hindi response cannot relabel the Bengali link.
        choose("hi")
        available("hi")
        for code in ("ml","bn","ps","ar","en"):
            choose(code)
            available(code)
        page.wait_for_function("document.querySelector('#au').currentTime > 0.1")
        assert page.locator("#send").get_attribute("href") == owner
        assert not downloads, "preview and language switches cannot download implicitly"
        with page.expect_download() as event:
            link.press("Enter")
        received = event.value
        assert received.suggested_filename == "WAHA-worker-alert-en.mp3"
        assert Path(received.path()).read_bytes() == (SITE/"data/voice/alert_en.mp3").read_bytes()
        for mode in ("missing","malformed"):
            srv.voice_modes["ml"] = mode
            choose("ml")
            expect(page.locator("#workerAudioStatus")).to_contain_text("audio unavailable")
            expect(link).to_be_hidden()
            assert link.get_attribute("href") is None and link.get_attribute("download") is None
        srv.voice_modes.pop("ml")
        choose("ml")
        available("ml")
        # A change to an unsupported data attribute never makes a playable download link.
        page.locator('#tabs button[data-l="hi"]').evaluate("el => el.dataset.l = '../../bad'")
        choose("../../bad")
        expect(link).to_be_hidden()
        assert link.get_attribute("href") is None
        assert not errors, errors
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    finally:
        page.close()
    for block, eligible in [(35,True),(36,False),(37,False)]:
        p = browser.new_page()
        try:
            p.route("**/*",lambda r:r.continue_() if r.request.url.startswith(base) else r.abort())
            p.goto(base+f"index.html#b{block}")
            expect(p.get_by_role("heading",name=f"Farm block #{block}",exact=False)).to_be_visible()
            if eligible:
                expect(p.locator("#workerDownload")).to_be_visible()
            else:
                assert p.locator("#workerDownload").count() == 0 and p.locator("#au").count() == 0
            assert p.locator("#send").get_attribute("href").startswith("https://wa.me/?text=")
        finally:
            p.close()


if __name__ == "__main__":
    with fixture() as (srv, base), sync_playwright() as p:
        options = {"args":["--no-sandbox"]}
        if os.environ.get("CHROMIUM_BIN"):
            options["executable_path"] = os.environ["CHROMIUM_BIN"]
        browser = p.chromium.launch(**options)
        try:
            check(browser,srv,base)
        finally:
            browser.close()
    print("All seven actual media files, manual downloaded bytes, missing/malformed recovery and block gates passed.")
