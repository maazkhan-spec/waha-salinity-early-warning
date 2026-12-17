"""Test alert.html's facilitator recording gate in Chromium.

Run: python tests/test_facilitator_consent.py
Requires Python Playwright; optionally set CHROMIUM_BIN to a local Chromium.
All inputs, stored rows, audio metadata and recipients are synthetic. No browser
requests go to the live site or to an external service.
"""
import csv
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import re
from urllib.parse import urlparse
import wave

from playwright.sync_api import expect, sync_playwright


SITE = Path(__file__).resolve().parents[1] / "site"
BASE = "https://waha-facilitator.test"
OLD = "waha.tests"
NEW = "waha.tests.consent.v2"
LOCALES = ("ar", "bn", "en", "hi", "ml", "ps", "ur")
MESSAGES = {
    "voices": {k: [f"{k}-synthetic", f"Synthetic {k}"] for k in LOCALES},
    "alert": {k: "Synthetic test audio metadata, not a real alert." for k in LOCALES},
}
LEGACY = json.dumps([
    {"id": "LEGACY-YES", "consent": "yes", "quote": "prior unverified quote"},
    {"id": "LEGACY-NO", "consent": "no", "quote": "prior declined quote"},
], indent=2)


def synthetic_audio():
    stream = BytesIO()
    with wave.open(stream, "wb") as audio:
        audio.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        audio.writeframes(b"\0\0" * 8000 * 7)
    return stream.getvalue()


def serve_audio(route, audio):
    headers = {"accept-ranges": "bytes", "content-type": "audio/wav", "cache-control": "no-store"}
    match = re.fullmatch(r"bytes=(\d+)-(\d*)", route.request.headers.get("range", ""))
    if not match:
        return route.fulfill(status=200, headers=headers, body=audio)
    start = int(match[1])
    end = min(int(match[2]), len(audio) - 1) if match[2] else len(audio) - 1
    if start > end:
        return route.fulfill(status=416, headers={**headers, "content-range": f"bytes */{len(audio)}"})
    headers["content-range"] = f"bytes {start}-{end}/{len(audio)}"
    return route.fulfill(status=206, headers=headers, body=audio[start:end + 1])


def new_page(browser, catalogue=MESSAGES, legacy=LEGACY, stored=None, site=SITE, voice_fixture=False):
    page = browser.new_page(locale="en-US", viewport={"width": 420, "height": 860})
    errors, pending = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    script = f"""
      if ({json.dumps(legacy)} !== null) localStorage.setItem({json.dumps(OLD)}, {json.dumps(legacy)});
      if ({json.dumps(stored)} !== null) localStorage.setItem({json.dumps(NEW)}, {json.dumps(stored)});
      window.copied = [];
      Object.defineProperty(navigator, "clipboard", {{value: {{writeText: async value => window.copied.push(value)}}}});
    """
    page.add_init_script(script)
    audio = synthetic_audio() if voice_fixture else None
    if voice_fixture:
        page.add_init_script("""
            window.previewPlayers = [];
            const NativeAudio = window.Audio;
            window.Audio = function (...args) {
                const media = new NativeAudio(...args);
                window.previewPlayers.push(media);
                return media;
            };
        """)

    def serve(route):
        url = route.request.url
        path = urlparse(url).path
        if not url.startswith(BASE + "/"):
            return route.abort()
        if audio and path.startswith("/data/voice/"):
            return serve_audio(route, audio)
        if path == "/data/messages.json":
            if callable(catalogue):
                return catalogue(route)
            if catalogue is None:
                return route.fulfill(status=503, body="synthetic outage")
            if catalogue == "pending":
                pending.append(route)
                return
            return route.fulfill(json=catalogue)
        allowed = {"/alert.html": "text/html", "/assets/waha.js": "application/javascript", "/assets/waha.css": "text/css"}
        if path in allowed:
            return route.fulfill(body=(site / path[1:]).read_bytes(), content_type=allowed[path])
        route.abort()

    page.route("**/*", serve)
    page.goto(BASE + "/alert.html")
    return page, errors, pending


def raw(page, key=NEW):
    return page.evaluate("key => localStorage.getItem(key)", key)


def force_submit(page):
    # Exercise the handler too, not only the disabled save button.
    page.locator("#tf").evaluate("form => form.dispatchEvent(new Event('submit', {cancelable:true}))")


def force_copy(page):
    page.locator("#tcopy").evaluate("button => button.dispatchEvent(new Event('click'))")


def choose_consent(page, answer):
    consent = page.locator("#tc")
    consent.press("Home" if answer == "yes" else "End")
    expect(consent).to_have_value(answer)


def fill_response(page, id_, lang="ur", quote=""):
    page.locator("#tid").fill(id_)
    page.locator("#trole").select_option("farm worker")
    page.locator("#tlang").select_option(lang)
    page.locator("#tq1").select_option("1")
    page.locator("#tq2").select_option("none")
    page.locator("#tq3").select_option("no")
    page.locator("#tquote").fill(quote)


def check_consent_and_exports(browser):
    page, errors, _ = new_page(browser)
    try:
        consent = page.locator("#tc")
        save = page.locator("#tsave")
        copy = page.locator("#tcopy")
        expect(consent).to_be_enabled()
        expect(consent).to_have_value("")
        expect(page.locator("#tc-scope")).to_contain_text("taking part is voluntary")
        expect(page.locator("#tc-scope")).to_contain_text("answers and any quote they agree to include")
        expect(page.locator("#tc-scope")).to_contain_text("copied to the test log")
        expect(consent).to_have_attribute("aria-describedby", "tc-scope")
        expect(consent.locator("option[value=yes]")).to_contain_text("agreed to save and share")
        expect(page.locator("#tlegacy")).to_be_visible()
        expect(save).to_be_disabled()
        expect(copy).to_be_disabled()
        assert page.locator("#tt tbody tr").count() == 0 and raw(page, OLD) == LEGACY
        force_submit(page)
        force_copy(page)
        assert raw(page) is None and page.evaluate("window.copied.length") == 0

        choose_consent(page, "yes")
        for id_ in ("trole", "tlang", "tq1", "tq2", "tq3"):
            expect(page.locator("#" + id_)).to_have_value("")
        expect(save).to_be_disabled()
        page.locator("#tid").fill("QA-INCOMPLETE")
        force_submit(page)
        assert raw(page) is None

        fill_response(page, "QA-DECLINE", quote="unsaved declined quote")
        expect(save).to_be_enabled()
        choose_consent(page, "no")
        expect(page.locator("#tstatus")).to_contain_text("Unsaved answers were cleared")
        expect(page.locator("#tquote")).to_be_disabled()
        expect(page.locator("#tquote")).to_have_value("")
        expect(page.locator("#tid")).to_have_value("")
        force_submit(page)
        force_copy(page)
        assert raw(page) is None and page.evaluate("window.copied.length") == 0
        assert raw(page, OLD) == LEGACY

        choose_consent(page, "yes")
        fill_response(page, "QA-UNKNOWN")
        page.locator("#tlang").evaluate("el => { el.add(new Option('Synthetic unsupported', 'de')); el.value = 'de'; }")
        force_submit(page)
        assert raw(page) is None

        for lang in LOCALES:
            choose_consent(page, "yes")
            fill_response(page, f"QA-{lang}", lang, 'Synthetic, "no"')
            save.click()
            expect(page.locator("#trstatus")).to_contain_text("Test saved")
            expect(consent).to_have_value("")
            expect(page.locator("#tquote")).to_have_value("")
            expect(save).to_be_disabled()
            force_submit(page)
        rows = json.loads(raw(page))
        assert len(rows) == len(LOCALES)
        assert [r["what_they_tried"] for r in rows] == [f"alert voice note ({lang})" for lang in LOCALES]
        assert all(r["consent"] == "yes" and r["understood(1-5)"] == "1" and r["would_act"] == "no" for r in rows)
        copy.click()
        expect(page.locator("#trstatus")).to_contain_text("Copied consented tests")
        exported = list(csv.DictReader(StringIO(page.evaluate("window.copied[0]"))))
        assert len(exported) == len(rows)
        assert all(r["quote"] == 'Synthetic, "no"' for r in exported)

        choose_consent(page, "yes")
        fill_response(page, "QA-LATEST-DRAFT", quote="do not copy this draft")
        choose_consent(page, "no")
        copy.click()
        newest = page.evaluate("window.copied.at(-1)")
        assert "QA-LATEST-DRAFT" not in newest and "prior declined quote" not in newest
        assert "prior unverified quote" not in newest and "unsaved declined quote" not in newest
        assert json.loads(raw(page)) == rows and raw(page, OLD) == LEGACY and not errors
    finally:
        page.close()


def check_prefilled_yes_is_not_consent(browser):
    page, errors, _ = new_page(browser, legacy=None)
    try:
        expect(page.locator("#tc")).to_be_enabled()
        # Simulate restored or prefilled control values without a user change.
        page.locator("#tf").evaluate("""form => {
            const values = {tc:"yes", tid:"QA-PREFILL", trole:"farm worker", tlang:"ur",
                tq1:"5", tq2:"all 3", tq3:"yes", tquote:"never save this"};
            for (const [id, value] of Object.entries(values)) form.querySelector("#" + id).value = value;
        }""")
        expect(page.locator("#tc")).to_have_value("yes")
        expect(page.locator("#tsave")).to_be_disabled()
        force_submit(page)
        force_copy(page)
        assert raw(page) is None and page.evaluate("window.copied.length") == 0 and not errors
    finally:
        page.close()


def check_catalogue_fail_closed(browser):
    for failure in (None, {"voices": {"ur": "invalid"}, "alert": {"ur": "synthetic"}}):
        page, errors, _ = new_page(browser, catalogue=failure, legacy=None)
        try:
            expect(page.locator("#tstatus")).to_contain_text("Could not load the voice-note languages")
            expect(page.locator("#tc")).to_be_disabled()
            expect(page.locator("#tlang")).to_have_value("")
            expect(page.locator("#tsave")).to_be_disabled()
            force_submit(page)
            force_copy(page)
            assert raw(page) is None and page.evaluate("window.copied.length") == 0 and not errors
        finally:
            page.close()
    page, errors, pending = new_page(browser, catalogue="pending", legacy=None)
    try:
        expect(page.locator("#tstatus")).to_contain_text("Loading")
        expect(page.locator("#tc")).to_be_disabled()
        force_submit(page)
        assert raw(page) is None
        pending[0].fulfill(json=MESSAGES)
        expect(page.locator("#tc")).to_be_enabled()
        expect(page.locator("#tc")).to_have_value("")
        expect(page.locator("#tsave")).to_be_disabled()
        assert raw(page) is None and not errors
    finally:
        page.close()


def check_unreadable_records(browser):
    page, errors, _ = new_page(browser, stored="{retained but unreadable")
    try:
        expect(page.locator("#trstatus")).to_contain_text("Existing tests could not be read")
        choose_consent(page, "yes")
        fill_response(page, "QA-DONT-OVERWRITE")
        page.locator("#tsave").click()
        expect(page.locator("#trstatus")).to_contain_text("Could not save")
        assert raw(page) == "{retained but unreadable" and raw(page, OLD) == LEGACY and not errors
    finally:
        page.close()


def accessibility_nodes(page, selector):
    cdp = page.context.new_cdp_session(page)
    try:
        root = cdp.send("DOM.getDocument")["root"]["nodeId"]
        ids = cdp.send("DOM.querySelectorAll", {"nodeId": root, "selector": selector})["nodeIds"]
        return [
            cdp.send("Accessibility.getPartialAXTree", {"nodeId": node_id, "fetchRelatives": False})["nodes"][0]
            for node_id in ids
        ]
    finally:
        cdp.detach()


def expect_status(page, selector, message):
    expect(page.locator(selector)).to_have_text(message)
    node, = accessibility_nodes(page, selector)
    properties = {p["name"]: p["value"].get("value") for p in node["properties"]}
    assert node["role"]["value"] == "status"
    assert properties["live"] == "polite" and properties["atomic"] is True


def check_accessible_retry(browser):
    for stay_on_retry in (True, False):
        requests = []

        def fake_catalogue(route):
            requests.append(route)
            if len(requests) == 1:
                route.fulfill(status=503, body="synthetic outage")
            # Keep the retry pending until the test returns its response.

        page, errors, _ = new_page(browser, catalogue=fake_catalogue, legacy=None)
        try:
            consent = page.locator("#tc")
            retry = page.get_by_role("button", name="Retry loading languages")
            expect_status(page, "#tstatus", "Could not load the voice-note languages. Retry before saving a test.")
            expect(retry).to_be_enabled()
            expect(consent).to_be_disabled()
            retry.press("Enter")
            expect(retry).to_be_focused()
            expect(retry).to_have_attribute("aria-disabled", "true")
            expect_status(page, "#tstatus", "Loading the voice-note languages…")
            retry.press("Space")
            assert len(requests) == 2
            if not stay_on_retry:
                page.keyboard.press("Tab")
                next_focus = page.get_by_role("link", name="Open source code")
                expect(next_focus).to_be_focused()
            requests[1].fulfill(json=MESSAGES)
            expect_status(page, "#tstatus", "Voice-note languages are ready.")
            expect(retry).to_be_hidden()
            expect(consent).to_be_enabled()
            expect(consent).to_have_value("")
            expect(page.locator("#tsave")).to_be_disabled()
            expect(consent if stay_on_retry else next_focus).to_be_focused()
            nodes = accessibility_nodes(page, "#langs audio")
            assert [n["role"]["value"] for n in nodes] == ["Audio"] * len(LOCALES)
            assert [n["name"]["value"] for n in nodes] == [f"Synthetic {k}" for k in LOCALES]
            assert page.locator("#langs audio").evaluate_all("els => els.every(a => a.paused)")
            assert page.locator("#tlang option").count() == len(LOCALES) + 1, "no duplicate language options"
            assert raw(page) is None and not errors
        finally:
            page.close()


def check_keyboard_result_status(browser):
    page, errors, _ = new_page(browser, legacy=None)
    try:
        expect(page.locator("#tc")).to_be_enabled()
        choose_consent(page, "yes")
        fill_response(page, "QA-STATUS")
        page.locator("#tsave").press("Enter")
        expect_status(page, "#trstatus", "Test saved on this device.")
        expect(page.locator("#tc")).to_be_focused()

        copy = page.get_by_role("button", name="Copy consented tests as CSV")
        copy.press("Enter")
        expect_status(page, "#trstatus", "Copied consented tests.")
        expect(copy).to_be_focused()
        page.evaluate("() => { navigator.clipboard.writeText = async () => { throw Error('synthetic denial'); }; }")
        copy.press("Space")
        expect_status(page, "#trstatus", "Could not copy the tests.")
        expect(copy).to_be_focused()
        assert not errors
    finally:
        page.close()


def check_one_voice_at_a_time(browser):
    page, errors, _ = new_page(browser, voice_fixture=True)
    try:
        consent = page.locator("#tc")
        expect(consent).to_be_enabled()
        expect(consent).to_have_value("")
        assert page.locator("#langs audio").evaluate_all("els => els.every(a => a.paused && a.currentTime === 0)")
        assert page.evaluate("previewPlayers.length") == 0

        def media(lang):
            return page.locator(f'#langs audio[lang="{lang}"]')

        def at_least(lang, position):
            page.wait_for_function(
                "([lang, position]) => document.querySelector('#langs audio[lang=' + lang + ']').currentTime > position",
                arg=[lang, position],
            )

        ur, hi = media("ur"), media("hi")
        ur.press("Space")
        at_least("ur", .35)
        hi.press("Space")
        at_least("hi", .35)
        ur_position = ur.evaluate("a => a.currentTime")
        assert ur.evaluate("a => a.paused") and ur_position >= .35
        assert hi.evaluate("a => a === document.activeElement")

        ur.press("Space")
        at_least("ur", ur_position + .20)
        hi_position = hi.evaluate("a => a.currentTime")
        assert hi.evaluate("a => a.paused") and hi_position >= .35
        ur.press("Space")  # Manual pause cannot seek or start another player.
        ur_paused = ur.evaluate("a => a.currentTime")
        assert ur.evaluate("a => a.paused") and ur_paused >= ur_position
        assert hi.evaluate("a => a.paused && a.currentTime === " + str(hi_position))

        hi.press("Space")
        at_least("hi", hi_position + .15)
        play_demo = page.get_by_role("button", name="Play recovery voice note", exact=True)
        play_demo.press("Enter")
        pause_demo = page.get_by_role("button", name="Pause recovery voice note", exact=True)
        expect(pause_demo).to_be_focused()
        page.wait_for_function("previewPlayers[0].currentTime > .35")
        assert hi.evaluate("a => a.paused") and ur.evaluate("a => a.paused")
        demo_position = page.evaluate("previewPlayers[0].currentTime")

        # The native library also pauses the phone preview, leaving it resumable.
        hi.press("Space")
        at_least("hi", hi_position + .25)
        expect(play_demo).to_be_visible()
        assert page.evaluate("previewPlayers[0].paused && previewPlayers[0].currentTime >= " + str(demo_position))
        play_demo.press("Space")
        page.wait_for_function("t => previewPlayers[0].currentTime > t", arg=demo_position + .15)
        assert page.evaluate("previewPlayers.length") == 1 and hi.evaluate("a => a.paused")
        pause_demo.press("Space")
        expect(play_demo).to_be_focused()
        assert page.evaluate("previewPlayers[0].paused")
        recovery_position = page.evaluate("previewPlayers[0].currentTime")

        play_urdu_demo = page.get_by_role("button", name="Play Urdu voice note", exact=True)
        play_urdu_demo.press("Enter")
        pause_urdu_demo = page.get_by_role("button", name="Pause Urdu voice note", exact=True)
        expect(pause_urdu_demo).to_be_visible()
        page.wait_for_function("previewPlayers[1].currentTime > .25")
        assert page.evaluate("previewPlayers[0].paused && previewPlayers[0].currentTime === " + str(recovery_position))
        play_demo.press("Space")
        page.wait_for_function("t => previewPlayers[0].currentTime > t", arg=recovery_position + .10)
        expect(play_urdu_demo).to_be_visible()
        urdu_demo_position = page.evaluate("previewPlayers[1].currentTime")
        assert page.evaluate("previewPlayers[1].paused") and urdu_demo_position >= .25
        play_urdu_demo.press("Space")
        page.wait_for_function("t => previewPlayers[1].currentTime > t", arg=urdu_demo_position + .10)
        expect(play_demo).to_be_visible()
        pause_urdu_demo.press("Space")
        assert page.evaluate("previewPlayers.length === 2 && previewPlayers.every(a => a.paused)")
        nodes = accessibility_nodes(page, "#langs audio")
        assert [n["name"]["value"] for n in nodes] == [f"Synthetic {k}" for k in LOCALES]
        expect(consent).to_have_value("")
        assert raw(page) is None and raw(page, OLD) == LEGACY
        assert page.evaluate("window.copied.length") == 0 and not errors
    finally:
        page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN"))
        try:
            check_consent_and_exports(browser)
            check_prefilled_yes_is_not_consent(browser)
            check_catalogue_fail_closed(browser)
            check_unreadable_records(browser)
            check_accessible_retry(browser)
            check_keyboard_result_status(browser)
            check_one_voice_at_a_time(browser)
        finally:
            browser.close()
    print("PASS: deliberate consent, loaded locale, answers, decline/draft clearing, consent-only CSV, catalogue failure, legacy storage, labelled players, keyboard retry/focus, live result statuses and one active voice with position preserved.")
