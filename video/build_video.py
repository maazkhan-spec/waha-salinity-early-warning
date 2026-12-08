"""Build the demo video from a storyboard: real product screenshots + narration + captions.

    python video/build_video.py video/storyboard.json

Needs: ffmpeg on PATH (or FFMPEG env var), Microsoft Edge (for screenshots), `pip install edge-tts pillow`.
Outputs video/demo.mp4 and video/demo.srt next to the storyboard.

Segments may also carry "audio" (a recording to play instead of narration), "clip" (seconds) and "caption".

Storyboard format:
{
  "voice": "en-GB-RyanNeural",
  "brand": {"bg": "#1d1512", "accent": "#a3201c", "ink": "#f4ebdd", "name": "AWDA"},
  "title": ["AWDA عودة", "The festival passport that brings visitors back"],
  "end": ["Try it", "maazkhan-spec.github.io/awda-festival-passport"],
  "shots": {"home": {"url": "http://localhost:8411/index.html", "w": 1440, "h": 810}},
  "segments": [{"shot": "home", "text": "Narration...", "crop": [0, 0, 1440, 810]}]
}
"""
import asyncio
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1920, 1080, 30
EDGE = os.environ.get("EDGE", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
FFMPEG = os.environ.get("FFMPEG") or shutil.which("ffmpeg") or "ffmpeg"
FONT = os.environ.get("CAPTION_FONT", r"C:\Windows\Fonts\segoeui.ttf")
FONT_B = os.environ.get("CAPTION_FONT_BOLD", r"C:\Windows\Fonts\segoeuib.ttf")


def font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def shoot(shots, work, base_dir):
    """Screenshot every shot with headless Edge, sharing one profile so state (stamps) carries over."""
    prof = work / "profile"
    prof.mkdir(parents=True, exist_ok=True)
    for name, s in shots.items():
        out = work / f"shot_{name}.png"
        if out.exists():
            continue
        w, h = s.get("w", 1440), s.get("h", 810)
        scale = s.get("scale", W / w)
        cmd = [EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={prof}",
               f"--window-size={w},{h}", f"--force-device-scale-factor={scale}", f"--virtual-time-budget={s.get('wait', 7000)}",
               f"--screenshot={out}", s.get("url") or (base_dir / s["file"]).resolve().as_uri()]
        if s.get("dark") is False:
            cmd.insert(3, "--blink-settings=preferredColorScheme=1")
        subprocess.run(cmd, capture_output=True, timeout=120)
        print("shot", name, out.exists())


def contain(img, bg):
    """Letterbox the whole image on a brand-coloured canvas (for charts that must not be cropped)."""
    img = img.convert("RGB")
    r = min((W - 160) / img.width, (H - 260) / img.height)
    img = img.resize((round(img.width * r), round(img.height * r)), Image.LANCZOS)
    canvas = Image.new("RGB", (W, H), bg)
    canvas.paste(img, ((W - img.width) // 2, 70))
    return canvas


def fit(img, crop=None):
    if crop:
        sx = img.width / crop[4] if len(crop) > 4 else 1
        img = img.crop(tuple(int(c * sx) for c in crop[:4]))
    r = max(W / img.width, H / img.height)
    img = img.resize((round(img.width * r), round(img.height * r)), Image.LANCZOS)
    x, y = (img.width - W) // 2, (img.height - H) // 2
    return img.crop((x, y, x + W, y + H)).convert("RGB")


def chunks(text, maxw=13):
    """Split narration into caption lines at punctuation, about `maxw` words each."""
    parts = re.split(r"(?<=[.,;:!?])\s+", text.strip())
    out, cur = [], []
    for p in parts:
        words = p.split()
        if cur and len(cur) + len(words) > maxw:
            out.append(" ".join(cur)); cur = []
        cur += words
        while len(cur) > maxw + 4:
            out.append(" ".join(cur[:maxw])); cur = cur[maxw:]
    if cur:
        out.append(" ".join(cur))
    return out


def caption(base, text, brand):
    img = base.copy()
    d = ImageDraw.Draw(img, "RGBA")
    f = font(FONT_B, 46)
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        t = (cur + " " + w_).strip()
        if d.textlength(t, font=f) > W - 360 and cur:
            lines.append(cur); cur = w_
        else:
            cur = t
    lines.append(cur)
    lh = 62
    bh = lh * len(lines) + 44
    y0 = H - bh - 46
    d.rounded_rectangle((150, y0, W - 150, y0 + bh), 22, fill=(10, 8, 6, 205))
    for i, ln in enumerate(lines):
        tw = d.textlength(ln, font=f)
        d.text(((W - tw) / 2, y0 + 22 + i * lh), ln, font=f, fill=(255, 255, 255))
    return img


def card(lines, brand, sub=None):
    img = Image.new("RGB", (W, H), hexrgb(brand["bg"]))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, 26), fill=hexrgb(brand["accent"]))
    d.rectangle((0, H - 26, W, H), fill=hexrgb(brand["accent"]))
    f1, f2 = font(FONT_B, 96), font(FONT, 50)
    y = H / 2 - 110
    tw = d.textlength(lines[0], font=f1)
    d.text(((W - tw) / 2, y), lines[0], font=f1, fill=hexrgb(brand["ink"]))
    if len(lines) > 1:
        tw = d.textlength(lines[1], font=f2)
        d.text(((W - tw) / 2, y + 140), lines[1], font=f2, fill=hexrgb(brand["ink"]))
    if sub:
        f3 = font(FONT, 32)
        tw = d.textlength(sub, font=f3)
        d.text(((W - tw) / 2, H - 120), sub, font=f3, fill=hexrgb(brand["ink"]))
    return img


def clip_frames(src, dur, work, tag, captions=None, brand=None):
    """Turn a rendered motion clip into frames of `dur` seconds, burning in captions [(t0, t1, text)]."""
    d = work / f"clip_{tag}"
    shutil.rmtree(d, ignore_errors=True); d.mkdir()
    subprocess.run([FFMPEG, "-v", "error", "-y", "-i", str(src), "-t", f"{dur:.3f}", "-vf", f"fps={FPS},scale={W}:{H}",
                    str(d / "r_%05d.png")], check=True)
    raw = sorted(d.glob("r_*.png"))
    while len(raw) < round(dur * FPS):            # hold the last frame if the clip is shorter than the narration
        raw.append(raw[-1])
    out = []
    for k, fp in enumerate(raw[:round(dur * FPS)]):
        tt = k / FPS
        line = next((x for a, b, x in (captions or []) if a <= tt < b), None)
        if line:
            fp2 = d / f"c_{k:05d}.png"
            caption(Image.open(fp).convert("RGB"), line, brand).save(fp2, compress_level=1)
            fp = fp2
        out.append((fp, 1 / FPS))
    return out


async def tts(text, voice, path):
    import edge_tts
    for attempt in range(8):
        try:
            await edge_tts.Communicate(text, voice, rate="-4%").save(str(path))
            if path.stat().st_size > 1000:
                return
        except Exception as e:
            print("tts retry", repr(e)[:60])
        await asyncio.sleep(2 + attempt * 2)
    raise RuntimeError("TTS failed for: " + text[:40])


def duration(path):
    r = subprocess.run([FFMPEG, "-i", str(path)], capture_output=True, text=True)
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def srt_time(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def main(sb_path):
    sb_path = Path(sb_path).resolve()
    sb = json.loads(sb_path.read_text(encoding="utf-8"))
    out_dir = sb_path.parent
    work = out_dir / "_build"
    work.mkdir(exist_ok=True)
    brand = sb["brand"]
    shoot(sb["shots"], work, out_dir)

    frames, audio, subs, t = [], [], [], 0.0
    gap = 0.45
    # title card (silent)
    if sb.get("title_video"):
        src = out_dir / sb["title_video"]
        td = duration(src)
        frames += clip_frames(src, td, work, "title"); t += td
    else:
        p = work / "f_title.png"; card(sb["title"], brand, sb.get("title_sub")).save(p)
        frames.append((p, 3.2)); t += 3.2
    for i, seg in enumerate(sb["segments"]):
        # narration is cached by its exact words and voice, so editing the text always re-records it
        key = hashlib.sha1((sb["voice"] + "|" + seg.get("text", seg.get("audio", ""))).encode("utf-8")).hexdigest()[:10]
        a = work / f"a_{i:02d}_{key}.mp3"
        if "audio" in seg:
            # a real recording (e.g. the worker's voice note), trimmed to `clip` seconds with a fade-out
            clip = seg.get("clip", 8)
            subprocess.run([FFMPEG, "-y", "-i", str((out_dir / seg["audio"]).resolve()), "-t", str(clip),
                            "-af", f"afade=t=out:st={clip - 1.2}:d=1.2", str(a)], capture_output=True)
            seg = {**seg, "text": seg["caption"]}
        elif not a.exists() or a.stat().st_size < 1000:
            asyncio.run(tts(seg["text"], sb["voice"], a))
        dur = duration(a) + gap
        audio.append((a, t))
        if "video" in seg:
            parts = chunks(seg["text"])
            total = sum(len(x) for x in parts)
            caps, c0 = [], 0.0
            for line in parts:
                dj = dur * len(line) / total
                caps.append((c0, c0 + dj, line)); subs.append((t + c0, t + c0 + dj, line)); c0 += dj
            frames += clip_frames(out_dir / seg["video"], dur, work, f"s{i:02d}", caps, brand)
            t += dur
            continue
        if "shot" in seg:
            base = fit(Image.open(work / f"shot_{seg['shot']}.png"), seg.get("crop"))
        elif seg.get("contain"):
            base = contain(Image.open(out_dir / seg["image"]), seg.get("bg", "#fbf8f1"))
        else:
            base = fit(Image.open(out_dir / seg["image"]).convert("RGB"), seg.get("crop"))
        parts = chunks(seg["text"])
        total = sum(len(x) for x in parts)
        for j, line in enumerate(parts):
            dj = dur * len(line) / total
            fp = work / f"f_{i:02d}_{j}.png"
            caption(base, line, brand).save(fp)
            frames.append((fp, dj))
            subs.append((t, t + dj, line))
            t += dj
    if sb.get("end_video"):
        src = out_dir / sb["end_video"]
        td = duration(src)
        frames += clip_frames(src, td, work, "end"); t += td
    else:
        p = work / "f_end.png"; card(sb["end"], brand, sb.get("end_sub")).save(p)
        frames.append((p, 4.0)); t += 4.0

    # image sequence
    lst = work / "frames.txt"
    with lst.open("w", encoding="utf-8") as f:
        for fp, d in frames:
            f.write(f"file '{fp.as_posix()}'\nduration {d:.3f}\n")
        f.write(f"file '{frames[-1][0].as_posix()}'\n")
    # narration placed at its start times
    inputs, filt = [], []
    for k, (a, start) in enumerate(audio):
        inputs += ["-i", str(a)]
        filt.append(f"[{k + 1}:a]adelay={int(start * 1000)}|{int(start * 1000)}[a{k}]")
    mix = "".join(f"[a{k}]" for k in range(len(audio))) + f"amix=inputs={len(audio)}:normalize=0,apad[aout]"
    out = out_dir / "demo.mp4"
    cmd = [FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(lst), *inputs,
           "-filter_complex", ";".join(filt + [mix]), "-map", "0:v", "-map", "[aout]",
           "-vf", f"fps={FPS},format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "22",
           "-c:a", "aac", "-b:a", "160k", "-t", f"{t:.2f}", "-movflags", "+faststart", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        print(r.stderr[-2000:]); sys.exit(1)
    (out_dir / "demo.srt").write_text("\n".join(f"{i + 1}\n{srt_time(a)} --> {srt_time(b)}\n{txt}\n" for i, (a, b, txt) in enumerate(subs)), encoding="utf-8")
    print(f"video: {out} ({t:.1f}s, {out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name("storyboard.json"))
