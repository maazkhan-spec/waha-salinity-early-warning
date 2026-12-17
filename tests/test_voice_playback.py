"""Offline browser regression for site/test.html; requires Python Playwright + Chromium.

Run: python tests/test_voice_playback.py
Set CHROMIUM_BIN to use an installed browser instead of Playwright's Chromium.
No tester responses, production audio, or outgoing messages are used.
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import os
from pathlib import Path
import re
from threading import Thread
import wave

from playwright.sync_api import sync_playwright


SITE = Path(__file__).resolve().parents[1] / "site"


def synthetic_note():
    stream = BytesIO()
    with wave.open(stream, "wb") as audio:
        audio.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        audio.writeframes(b"\0\0" * 8000 * 6)
    return stream.getvalue()


class Files(SimpleHTTPRequestHandler):
    fixture = synthetic_note()

    def log_message(self, *_):
        pass

    def do_GET(self):
        if not re.fullmatch(r"/data/voice/alert_[a-z]{2}\.mp3", self.path):
            return super().do_GET()
        # The fixture is seekable just like the deployed recordings.
        audio = self.fixture
        start, end = 0, len(audio) - 1
        requested = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        if requested:
            start = int(requested[1])
            end = min(end, int(requested[2])) if requested[2] else end
            if start > end:
                self.send_error(416)
                return
        self.send_response(206 if requested else 200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Accept-Ranges", "bytes")
        if requested:
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(audio)}")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        self.wfile.write(audio[start:end + 1])


def check(page, base):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base + "/") else route.abort())
    page.goto(base + "/test.html")
    page.locator("#pick button[data-l=en]").click()
    assert page.locator("#rest").is_hidden()
    page.locator("#consent").check()
    audio = page.locator("#au")

    def result():
        page.locator("#make").click()
        report = page.locator("#txt").inner_text()
        return report, int(re.search(r"unique audio played: (\d+)%", report)[1])

    def seek(t):
        audio.evaluate("(a,t) => new Promise(done => { a.addEventListener('seeked', done, {once:true}); a.currentTime=t; })", t)

    first, pct = result()
    assert pct == 0 and "Playback reached the end: no" in first
    audio.evaluate("(a) => a.play()")
    page.wait_for_function("document.querySelector('#au').currentTime >= 2.4")
    _, first_pct = result()
    assert audio.evaluate("(a) => a.paused"), "a result cannot keep changing while shared"
    seek(0)
    audio.evaluate("(a) => a.play()")
    assert page.locator("#out").is_hidden() and not page.locator("#wa").get_attribute("href")
    page.wait_for_function("document.querySelector('#au').currentTime >= 2.4")
    audio.evaluate("(a) => a.pause()")
    _, replay_pct = result()
    assert 35 <= first_pct <= 48 and abs(first_pct - replay_pct) <= 4, (first_pct, replay_pct)
    seek(5.5)
    audio.evaluate("(a) => a.play()")
    page.wait_for_function("document.querySelector('#au').ended")
    tail, tail_pct = result()
    assert "Playback reached the end: yes" in tail and replay_pct <= tail_pct < 65
    assert page.locator("#heard").inner_text() != "Heard to the end."

    page.locator("#role input").first.check()
    page.locator("#water input").first.check()
    page.locator("#acts input").first.check()
    page.locator("#words").fill("synthetic QA marker")
    result()
    page.locator("#pick button[data-l=ur]").click()
    assert page.locator("#out").is_hidden()
    assert not page.locator("#wa").get_attribute("href")
    assert not page.locator("#mail").get_attribute("href")
    assert page.locator("#water input:checked, #acts input:checked").count() == 0
    assert page.locator("#words").input_value() == ""
    assert page.locator("#role input").first.is_checked()
    assert page.locator("main").get_attribute("dir") == "rtl"
    after, pct = result()
    assert pct == 0 and "language: ur" in after and "Water: -" in after
    assert "Playback reached the end: no" in after and "starts/resumes: 0" in after
    for lang, direction in [("hi", "ltr"), ("ml", "ltr"), ("ps", "rtl")]:
        page.select_option("#lang", lang)
        assert page.locator("main").get_attribute("lang") == lang
        assert page.locator("main").get_attribute("dir") == direction
    audio.evaluate("(a) => a.play()")
    page.wait_for_function("document.querySelector('#au').ended")
    full, full_pct = result()
    assert full_pct == 100 and "Playback reached the end: yes" in full
    assert "language: ps" in full
    page.locator("#consent").uncheck()
    assert page.locator("#rest").is_hidden() and page.locator("#out").is_hidden()
    assert not page.locator("#wa").get_attribute("href")
    assert not errors, errors
    print(f"PASS: first {first_pct}%, replay {replay_pct}%, seek-to-end {tail_pct}%, full {full_pct}%; language reset, four locales, consent, no JS errors.")


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Files, directory=SITE))
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN"))
            try:
                check(browser.new_page(locale="en", viewport={"width": 390, "height": 844}), f"http://127.0.0.1:{server.server_port}")
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
