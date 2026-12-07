"""Visual spot-check of the backtest labels.

Draws a random sample of blocks the backtest called "collapsed" and "healthy" (fixed seed, so anyone
gets the same sample) and renders each one's green cover in 2018 and in the latest year, from the
same Sentinel-2 mosaics the backtest used. If the labels are right, collapsed blocks go from green to
bare and healthy blocks stay green.

    python pipeline/audit.py        (after analyze.py)

Writes site/data/audit/<id>.png and site/data/audit.json.
"""
import json

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

import config as C
from analyze import baseline_ndvi, load, make_units, snapshots

SEED = 2026
N_COLLAPSED, N_HEALTHY = 12, 6
PAD = 14          # pixels of context around the block (about 280 m)
SIZE = 210        # chip size in the output image, per year


def composite(snaps, year):
    """Median of the year's four quarterly mosaics: robust to a single hazy or noisy scene."""
    fs = [f for d, f in snaps if d.year == year]
    return np.nanmedian(np.stack([load(f, "ndvi") for f in fs]), axis=0)


def colour(nd):
    """NDVI -> RGB: bare sand (beige) to dense palms (deep green)."""
    v = np.clip((np.nan_to_num(nd, nan=0.0) - 0.08) / 0.5, 0, 1)[..., None]
    sand, green = np.array([226, 205, 160]), np.array([20, 110, 55])
    return (sand * (1 - v) + green * v).astype(np.uint8)


def chip(nd, block, sl):
    rgb = colour(nd[sl])
    edge = block[sl] & ~ndimage.binary_erosion(block[sl])
    rgb[edge] = (255, 255, 255)
    im = Image.fromarray(rgb)
    s = SIZE / max(im.size)
    return im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.NEAREST)


def main():
    snaps = snapshots()
    years = sorted({d.year for d, _ in snaps})
    y0, y1 = 2018, years[-1]
    base = baseline_ndvi(snaps)
    units, n = make_units(base)
    props = {f["properties"]["id"]: f["properties"] for f in json.loads((C.OUT / "units.geojson").read_text())["features"]}
    before, after = composite(snaps, y0), composite(snaps, y1)
    objs = ndimage.find_objects(units)

    rng = np.random.default_rng(SEED)
    pick = lambda st, k: sorted(rng.choice([i for i, p in props.items() if p["status"] == st and p["ha"] >= 1], size=k, replace=False).tolist())
    sample = [("collapsed", i) for i in pick("collapsed", N_COLLAPSED)] + [("healthy", i) for i in pick("healthy", N_HEALTHY)]

    out = C.SITE_DATA / "audit"
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for st, i in sample:
        sl0 = objs[i - 1]
        sl = tuple(slice(max(0, s.start - PAD), min(dim, s.stop + PAD)) for s, dim in zip(sl0, units.shape))
        block = units == i
        a, b = chip(before, block, sl), chip(after, block, sl)
        canvas = Image.new("RGB", (a.width + b.width + 10, max(a.height, b.height) + 26), (255, 255, 255))
        canvas.paste(a, (0, 26)); canvas.paste(b, (a.width + 10, 26))
        d = ImageDraw.Draw(canvas)
        d.text((4, 6), str(y0), fill=(60, 60, 60)); d.text((a.width + 14, 6), str(y1), fill=(60, 60, 60))
        canvas.save(out / f"{i}.png", optimize=True)
        m0, m1 = float(np.nanmean(before[block])), float(np.nanmean(after[block]))
        p = props[i]
        rows.append(dict(id=i, label=st, ha=p["ha"], collapse=p["collapse"], alert=p["alert"], lead=p["lead"],
                         ndvi_before=round(m0, 3), ndvi_after=round(m1, 3), change=round((m1 - m0) / max(m0, 1e-3), 3)))
    summary = dict(seed=SEED, before_year=y0, after_year=y1,
                   collapsed_median_change=round(float(np.median([r["change"] for r in rows if r["label"] == "collapsed"])), 3),
                   healthy_median_change=round(float(np.median([r["change"] for r in rows if r["label"] == "healthy"])), 3),
                   blocks=rows)
    (C.SITE_DATA / "audit.json").write_text(json.dumps(summary, indent=1))
    (C.PROOF / "audit.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps({k: v for k, v in summary.items() if k != "blocks"}))
    for r in rows:
        print(r["label"], r["id"], r["ha"], r["ndvi_before"], "->", r["ndvi_after"])


if __name__ == "__main__":
    main()
