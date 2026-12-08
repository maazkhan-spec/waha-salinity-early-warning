"""Build the data the video scenes animate. Every pixel and number comes from the WAHA pipeline outputs.

    python video/motion/waha-scenes/prep.py      (from the waha/ folder, after pipeline/analyze.py)

Writes assets/: crescent_<year>.jpg, b413_<qq>.png (quarterly Sentinel-2 green cover of block #413),
and data.js (block outlines, chart series, sensitivity sweep, block #413 and #34 facts).
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))
import config as C  # noqa: E402
from analyze import baseline_ndvi, load, make_units, snapshots  # noqa: E402
from audit import colour  # noqa: E402

A = HERE / "assets"
A.mkdir(exist_ok=True)
BG = (14, 21, 17)

# 1. the whole crescent, one image per year (the same layers the live map shows)
W_OUT = 1760
for y in range(2017, 2027):
    im = Image.open(C.SITE_DATA / "img" / f"veg_{y}.png").convert("RGBA")
    bg = Image.new("RGBA", im.size, BG + (255,))
    out = Image.alpha_composite(bg, im).convert("RGB")
    out = out.resize((W_OUT, round(im.height * W_OUT / im.width)), Image.LANCZOS)
    out.save(A / f"crescent_{y}.jpg", quality=90)
CRES_H = round(834 * W_OUT / 2616)

# 2. block outlines in the crescent image's pixel space
w, s, e, n = C.AOI
geo = json.loads((C.SITE_DATA / "units.geojson").read_text())
blocks = []
for f in geo["features"]:
    p = f["properties"]
    g = f["geometry"]
    ring = g["coordinates"][0] if g["type"] == "Polygon" else max((pl[0] for pl in g["coordinates"]), key=len)
    pts = " ".join(f"{(lon - w) / (e - w) * W_OUT:.1f},{(n - lat) / (n - s) * CRES_H:.1f}" for lon, lat in ring)
    st = "alert" if p.get("active") else p["status"]
    blocks.append([pts, st])

# 3. block #413, every quarter, with its outline
snaps = snapshots()
base = baseline_ndvi(snaps)
units, _ = make_units(base)
BID = 413
sl0 = ndimage.find_objects(units)[BID - 1]
PAD = 12
cy, cx = (sl0[0].start + sl0[0].stop) // 2, (sl0[1].start + sl0[1].stop) // 2
half = max(sl0[0].stop - sl0[0].start, sl0[1].stop - sl0[1].start) // 2 + PAD
sl = (slice(cy - half, cy + half), slice(cx - half, cx + half))
block = units[sl] == BID
edge = block & ~ndimage.binary_erosion(block)
SIZE = 760
stack = [load(fpath, "ndvi")[sl] for _, fpath in snaps]
for k in range(len(snaps)):
    # median of this quarter and the two before it: removes single-scene haze, never looks ahead
    nd = np.nanmedian(np.stack(stack[max(0, k - 2):k + 1]), axis=0)
    rgb = colour(nd)
    rgb[edge] = (255, 255, 255)
    Image.fromarray(rgb).resize((SIZE, SIZE), Image.NEAREST).save(A / f"b413_{k:02d}.png", optimize=True)

# 4. chart series: block #413, and median paths of collapsed vs still-farmed blocks
series = json.loads((C.SITE_DATA / "series.json").read_text())
props = {str(f["properties"]["id"]): f["properties"] for f in geo["features"]}
dates = series["dates"]


def band(status):
    rows = np.array([[np.nan if v is None else v for v in series["units"][i]["v"]]
                     for i, p in props.items() if p["status"] == status and i in series["units"]], float)
    q = np.nanpercentile(rows, [25, 50, 75], axis=0)
    return [[round(float(x), 3) for x in r] for r in q]


summ = json.loads((C.SITE_DATA / "summary.json").read_text())
data = dict(
    cres=dict(w=W_OUT, h=CRES_H), blocks=blocks, dates=dates,
    b413=dict(props[str(BID)], v=series["units"][str(BID)]["v"]),
    b34=props["34"],
    collapsed=band("collapsed"), healthy=band("healthy"),
    sens=summ["sensitivity"],
    counts=dict(healthy=sum(1 for b in blocks if b[1] == "healthy"), declining=sum(1 for b in blocks if b[1] == "declining"),
                alert=sum(1 for b in blocks if b[1] == "alert"), collapsed=sum(1 for b in blocks if b[1] == "collapsed")),
)
(A / "data.js").write_text("window.DATA = " + json.dumps(data, separators=(",", ":")) + ";\n")
print("blocks", len(blocks), data["counts"], "b413 frames", len(snaps), "crescent h", CRES_H)

# 5. the real Urdu voice note's loudness, as 36 waveform bars (for the worker's phone)
import subprocess  # noqa: E402
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(C.SITE_DATA / "voice" / "alert_ur.mp3"), "-ac", "1", "-ar", "8000",
                      "-f", "s16le", "-"], capture_output=True, check=True).stdout
pcm = np.abs(np.frombuffer(raw, np.int16).astype(float))
bars = [float(x.mean()) for x in np.array_split(pcm, 36)]
bars = [round(0.15 + 0.85 * b / max(bars), 3) for b in bars]
dur = len(pcm) / 8000
txt = (A / "data.js").read_text()
(A / "data.js").write_text(txt + "window.DATA.voice = " + json.dumps(dict(bars=bars, sec=round(dur))) + ";\n")
print("voice", round(dur, 1), "s")
