"""Offline browser regression for site/test.html; requires Python Playwright + Chromium.

Run: python tests/test_voice_playback.py
Set CHROMIUM_BIN to use an installed browser instead of Playwright's Chromium.
No tester responses, production audio, or outgoing messages are used.
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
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


def check_language_links(browser, base):
    english_phone = browser.new_page(locale="en-GB")
    local_phone = browser.new_page(locale="bn-BD")
    try:
        for page in (english_phone, local_phone):
            page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base + "/") else route.abort())

        def verify(page, query, language, direction):
            page.goto(base + "/test.html" + query)
            page.wait_for_selector("#pick button[aria-pressed=true]")
            assert page.locator("main").get_attribute("lang") == language
            assert page.locator("main").get_attribute("dir") == direction
            assert page.locator("#lang").input_value() == language
            assert page.locator("#pick button[aria-pressed=true]").get_attribute("data-l") == language
            assert page.locator("#au").get_attribute("src") == f"data/voice/alert_{language}.mp3"
            assert not page.locator("#consent").is_checked()
            assert page.locator("#rest").is_hidden()
            assert page.locator("#au").evaluate("(a) => a.paused && a.currentTime === 0")

        for language in ("ar", "ur", "hi", "ml", "bn", "ps", "en"):
            verify(english_phone, f"?lang={language}", language, "rtl" if language in ("ar", "ur", "ps") else "ltr")
        verify(local_phone, "?lang=xx", "bn", "ltr")
        verify(local_phone, "", "bn", "ltr")
        verify(english_phone, "?lang=en-GB", "en", "ltr")
        verify(english_phone, "?lang=ur", "ur", "rtl")
        english_phone.locator("#pick button[data-l=hi]").click()
        assert english_phone.locator("main").get_attribute("lang") == "hi"
        assert english_phone.locator("#lang").input_value() == "hi"
        assert english_phone.locator("#au").get_attribute("src") == "data/voice/alert_hi.mp3"
        assert english_phone.locator("#rest").is_hidden()
        print("PASS: seven explicit language links, locale/English fallback, manual override, no automatic play or consent.")
    finally:
        english_phone.close()
        local_phone.close()


def check_startup_recovery(browser, base):
    cases = [
        ("ur", "rtl", "دوبارہ کوشش کریں", "test_ui.json", "503"),
        ("hi", "ltr", "पुनः प्रयास करें", "messages.json", "broken JSON"),
        ("ur", "rtl", "دوبارہ کوشش کریں", "messages.json", "bad voice metadata"),
        ("ml", "ltr", "വീണ്ടും ശ്രമിക്കുക", "test_ui.json", "missing chosen locale"),
        ("ps", "rtl", "بيا هڅه کول", "messages.json", "timeout"),
        ("ur", "rtl", "دوبارہ کوشش کریں", "messages.json", "network failure"),
    ]
    for lang, direction, label, filename, fault in cases:
        page = browser.new_page(locale="en-GB")
        errors, calls, held = [], [], []
        try:
            page.on("pageerror", lambda error: errors.append(str(error)))
            if fault == "timeout":
                page.clock.install()

            def serve(route):
                url = route.request.url
                if not url.startswith(base + "/"):
                    route.abort()
                    return
                if url != f"{base}/data/{filename}":
                    route.continue_()
                    return
                calls.append(url)
                if len(calls) > 1:
                    route.continue_()
                elif fault == "503":
                    route.fulfill(status=503, body="outage")
                elif fault == "broken JSON":
                    route.fulfill(status=200, body="{", content_type="application/json")
                elif fault == "bad voice metadata":
                    messages = json.loads((SITE / "data/messages.json").read_text(encoding="utf-8"))
                    messages["voices"][lang] = "xx"
                    route.fulfill(json=messages)
                elif fault == "missing chosen locale":
                    ui = json.loads((SITE / "data/test_ui.json").read_text(encoding="utf-8"))
                    del ui[lang]["water"]
                    route.fulfill(json=ui)
                elif fault == "timeout":
                    held.append(route)  # Old request is intentionally left pending.
                else:
                    route.abort()

            page.route("**/*", serve)
            page.goto(base + "/test.html?lang=" + lang)
            if fault == "timeout":
                assert page.locator("#bootStatus").inner_text() == "WAHA…"
                assert page.locator("#retry").is_hidden()
                assert page.locator("#consent").is_disabled() and page.locator("#intro").is_hidden()
                page.clock.fast_forward(13_000)

            page.locator("#retry").wait_for()
            assert page.locator("#boot").get_attribute("lang") == lang
            assert page.locator("#boot").get_attribute("dir") == direction
            assert page.locator("#bootStatus").inner_text().startswith("WAHA · ")
            assert page.locator("#retry").inner_text() == label
            assert page.locator("#consent").is_disabled() and page.locator("#rest").is_hidden()
            assert page.locator("#au").get_attribute("src") is None

            page.locator("#retry").click()
            page.locator("#intro").wait_for()
            assert len(calls) == 2, calls
            assert page.locator("#boot").is_hidden()
            assert page.locator("main").get_attribute("lang") == lang
            assert page.locator("#lang").input_value() == lang
            assert page.locator("#consent").is_enabled() and not page.locator("#consent").is_checked()
            assert page.locator("#consent").evaluate("el => el === document.activeElement")
            assert page.locator("#rest").is_hidden()
            assert page.locator("#au").evaluate("a => a.paused && a.currentTime === 0")
            if held:
                # Even a late bad reply to the old request must not reset the form.
                held[0].fulfill(status=500, body="late failure")
                assert page.locator("#intro").is_visible() and page.locator("#boot").is_hidden()

            page.locator("#consent").check()
            page.locator("#make").click()
            assert f"language: {lang}" in page.locator("#txt").inner_text()
            assert "unique audio played: 0% · starts/resumes: 0" in page.locator("#txt").inner_text()
            assert not errors, errors
        finally:
            page.close()
    print("PASS: blocked startup and localized retry recovery for HTTP 503, bad JSON, bad voice metadata, missing language data, timeout and network failure.")


def check_audio_file_retry(browser, base):
    for lang, error_text, retry_text in [
        ("ar", "خطأ", "إعادة المحاولة"),
        ("ur", "نقص", "دوبارہ کوشش کریں"),
    ]:
        page = browser.new_page(locale="en-GB", viewport={"width": 390, "height": 844})
        errors, pending = [], []
        mode = "available"
        page.on("pageerror", lambda error: errors.append(str(error)))

        def route_request(route):
            url = route.request.url
            if not url.startswith(base + "/"):
                return route.abort()
            if url == f"{base}/data/voice/alert_{lang}.mp3":
                if mode == "failed":
                    return route.fulfill(status=503, body="synthetic audio outage")
                if mode == "hold":
                    pending.append(route)
                    return  # Hold the same-source retry to test pending behaviour.
            return route.continue_()

        try:
            page.route("**/*", route_request)
            page.goto(f"{base}/test.html?lang={lang}")
            page.locator("#consent").check()
            a, retry = page.locator("#au"), page.get_by_role("button", name=retry_text, exact=True)
            a_src = a.get_attribute("src")
            assert a_src == f"data/voice/alert_{lang}.mp3"
            page.locator("#role input").first.check()
            page.locator("#water input").nth(1).check()
            page.locator("#words").fill("synthetic draft")

            a.evaluate("el => { el.preload = 'metadata'; el.load(); }")
            page.wait_for_function("document.querySelector('#au').readyState >= 1")
            page.locator("#make").click()
            assert page.locator("#out").is_visible() and page.locator("#wa").get_attribute("href")
            # Force a failing request without Play so a report exists when the error arrives.
            mode = "failed"
            a.evaluate("el => { el.preload = 'metadata'; el.load(); }")
            retry.wait_for()
            assert page.locator("#heard").inner_text() == error_text
            assert page.locator("#heard").get_attribute("role") == "status"
            assert a.evaluate("el => Boolean(el.error)")
            assert page.locator("#out").is_hidden() and page.locator("#txt").inner_text() == ""
            assert not page.locator("#wa").get_attribute("href") and not page.locator("#mail").get_attribute("href")
            page.locator("#make").evaluate("el => el.click()")
            assert page.locator("#out").is_hidden()

            page.locator("#lang").focus()
            for _ in range(12):
                page.keyboard.press("Tab")
                if retry.evaluate("el => el === document.activeElement"):
                    break
            assert retry.evaluate("el => el === document.activeElement")
            mode = "hold"
            page.keyboard.press("Enter")
            assert retry.evaluate("el => el === document.activeElement")
            assert retry.get_attribute("aria-disabled") == "true"
            retry.press("Space")
            assert len(pending) == 1
            page.locator("#make").evaluate("el => el.click()")
            assert page.locator("#out").is_hidden()
            assert page.locator("#consent").is_checked()
            assert page.locator("#lang").input_value() == lang
            assert page.locator("#role input").first.is_checked() and page.locator("#water input").nth(1).is_checked()
            assert page.locator("#words").input_value() == "synthetic draft"
            mode = "available"
            pending[0].continue_()
            retry.wait_for(state="hidden")
            assert a.get_attribute("src") == a_src
            assert a.evaluate("el => el === document.activeElement")
            assert a.evaluate("el => el.paused && el.currentTime === 0 && el.played.length === 0")
            assert page.locator("#out").is_hidden()

            page.locator("#make").click()
            report = page.locator("#txt").inner_text()
            assert "unique audio played: 0% · starts/resumes: 0" in report
            assert "Playback measurements restart after an audio load error." in report
            # This separate, explicit Play action, unlike Retry, starts recording playback.
            a.evaluate("el => el.play()")
            page.wait_for_function("document.querySelector('#au').currentTime >= .3")
            assert page.locator("#out").is_hidden()
            page.locator("#make").click()
            report = page.locator("#txt").inner_text()
            assert "starts/resumes: 1" in report
            assert int(re.search(r"unique audio played: (\d+)%", report)[1]) > 0
            assert f"language: {lang}" in report and "synthetic draft" in report and not errors
        finally:
            page.close()
    print("PASS: Arabic and Urdu audio failures and keyboard retry, same clip/no autoplay, retained consent/draft, invalid shares cleared, real playback only.")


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
                base = f"http://127.0.0.1:{server.server_port}"
                check_language_links(browser, base)
                check_startup_recovery(browser, base)
                check_audio_file_retry(browser, base)
                check(browser.new_page(locale="en", viewport={"width": 390, "height": 844}), base)
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
