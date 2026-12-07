"""Step 3: render the worker voice notes (MP3) in every supported language.

    python pipeline/voice.py

Uses neural text-to-speech (edge-tts). Only the fixed scripts in messages.json are
sent to the speech service: no farm, owner or worker data.
"""
import asyncio
import json
import shutil

import edge_tts

import config as C

MSG = json.loads((C.ROOT / "pipeline" / "messages.json").read_text(encoding="utf-8"))


async def main():
    out = C.SITE_DATA / "voice"
    out.mkdir(parents=True, exist_ok=True)
    for kind in ["alert", "recovered"]:
        for lang, text in MSG[kind].items():
            voice = MSG["voices"][lang][0]
            path = out / f"{kind}_{lang}.mp3"
            if path.exists() and path.stat().st_size > 1000:
                continue
            for attempt in range(8):
                try:
                    await edge_tts.Communicate(text, voice, rate="-8%").save(str(path))
                    break
                except Exception as e:  # the service sometimes drops a request
                    print("retry", path.name, repr(e)[:80])
                    await asyncio.sleep(2 + attempt * 3)
            print(path.name, path.stat().st_size if path.exists() else "FAILED")
    shutil.copy(C.ROOT / "pipeline" / "messages.json", C.SITE_DATA / "messages.json")


if __name__ == "__main__":
    asyncio.run(main())
