"""Step 2: find farm blocks, build their time series, run the WAHA alert rule, backtest it.

    python pipeline/analyze.py

Outputs
  data/derived/units.geojson     farm blocks with status, alert and collapse dates
  data/derived/series.json       quarterly vigour per block (for the dashboard)
  proof/backtest/summary.json    backtest numbers
  proof/backtest/REPORT.md       human-readable report
  proof/backtest/*.png           charts
  site/data/*                    copies + yearly change images for the web map
"""
import json
import shutil
from datetime import date

import numpy as np
from scipy import ndimage

import config as C

NODATA = -32768


# ---------------------------------------------------------------- load
def snapshots():
    files = sorted(C.CACHE.glob("*.npz"))
    out = []
    for f in files:
        y, m = map(int, f.stem.split("-"))
        out.append((date(y, m, 15), f))
    return out


def load(f, key):
    a = np.load(f)[key].astype(np.float32)
    a[a == NODATA] = np.nan
    return a / 10000.0


# ---------------------------------------------------------------- units
def baseline_ndvi(snaps):
    stack = [load(f, "ndvi") for d, f in snaps if d.year in C.BASELINE_YEARS]
    return np.nanmedian(np.stack(stack), axis=0)


def make_units(base):
    mask = base >= C.FARM_NDVI
    # Drop thin linear greenery (roadside tree lines, shelter belts < ~60 m wide): a 3x3
    # opening keeps only areas at least 3 pixels wide, then we restore their full extent.
    core = ndimage.binary_opening(mask, structure=np.ones((3, 3)))
    keep = ndimage.binary_dilation(core, structure=np.ones((3, 3)), iterations=1) & mask
    mask = keep
    lab, n = ndimage.label(mask, structure=np.ones((3, 3)))
    sizes = ndimage.sum(mask, lab, index=np.arange(1, n + 1))
    H, W = mask.shape
    units = np.zeros_like(lab, dtype=np.int32)
    nid = 0
    by = (np.arange(H)[:, None] // C.BLOCK_PX) * ((W // C.BLOCK_PX) + 1) + (np.arange(W)[None, :] // C.BLOCK_PX)
    objs = ndimage.find_objects(lab)
    for i, sl in enumerate(objs):
        if sl is None or sizes[i] < C.MIN_UNIT_PX:
            continue
        # long, thin shapes (mean width under ~3 px = 60 m) are roads' tree lines, not farms
        span = max(sl[0].stop - sl[0].start, sl[1].stop - sl[1].start)
        if span >= 15 and sizes[i] / span < 3:
            continue
        comp = lab[sl] == (i + 1)
        if sizes[i] <= C.BLOCK_PX * C.BLOCK_PX:
            nid += 1
            units[sl][comp] = nid
            continue
        blocks = by[sl]
        for b in np.unique(blocks[comp]):
            part = comp & (blocks == b)
            if part.sum() >= C.MIN_UNIT_PX:
                nid += 1
                units[sl][part] = nid
    return units, nid


# ---------------------------------------------------------------- series
def unit_series(snaps, units, n):
    idx = np.arange(1, n + 1)
    ndvi = np.full((n, len(snaps)), np.nan, np.float32)
    ndmi = np.full_like(ndvi, np.nan)
    si = np.full_like(ndvi, np.nan)
    px = ndimage.sum(units > 0, units, index=idx)
    for j, (d, f) in enumerate(snaps):
        nd, nm, s = load(f, "ndvi"), load(f, "ndmi"), load(f, "si")
        ok = np.isfinite(nd)
        lab = np.where(ok, units, 0)
        cnt = ndimage.sum(ok, units, index=idx)
        good = cnt >= 0.6 * px
        med = np.array(ndimage.median(nd, lab, index=idx), dtype=np.float32)
        ndvi[good, j] = med[good]
        ndmi[good, j] = np.array(ndimage.median(nm, lab, index=idx), dtype=np.float32)[good]
        bare = ok & (nd < 0.12)
        labb = np.where(bare, units, 0)
        cb = ndimage.sum(bare, units, index=idx)
        sm = np.array(ndimage.median(s, labb, index=idx), dtype=np.float32)
        si[cb >= 3, j] = sm[cb >= 3]
        print(f"  series {d:%Y-%m}", flush=True)
    return ndvi, ndmi, si


# ---------------------------------------------------------------- WAHA rule
def adjusted_vigour(ndvi, dates):
    """Vigour of each block relative to its own same-season baseline,
    divided by a region-wide factor (haze, season, sensor changes)."""
    months = np.array([d.month for d in dates])
    inbase = np.array([d.year in C.BASELINE_YEARS for d in dates])
    base = np.full(ndvi.shape[0], np.nan, np.float32)
    rel = np.full_like(ndvi, np.nan)
    allbase = np.nanmedian(np.where(inbase[None, :], ndvi, np.nan), axis=1)
    for m in np.unique(months):
        cols = months == m
        bm = np.nanmedian(np.where((inbase & cols)[None, :], ndvi, np.nan), axis=1)
        bm = np.where(np.isfinite(bm), bm, allbase)
        rel[:, cols] = ndvi[:, cols] / bm[:, None]
    base[:] = allbase
    p75 = np.nanpercentile(rel, 75, axis=0)
    g = p75 / np.nanmedian(p75[inbase])
    adj = rel / g[None, :]
    return adj, base, g


def first_persistent_below(row, level, persist, start):
    """Index at which the alert fires: the `persist`-th consecutive valid value below level."""
    run = 0
    for j in range(start, len(row)):
        v = row[j]
        if not np.isfinite(v):
            continue
        run = run + 1 if v < level else 0
        if run >= persist:
            return j
    return None


def collapse_index(row, start):
    """First index after which the block stays below COLLAPSE_LEVEL for good (needs 2+ later values)."""
    valid = [j for j in range(start, len(row)) if np.isfinite(row[j])]
    for k, j in enumerate(valid):
        rest = [row[x] for x in valid[k:]]
        if len(rest) >= 3 and all(v < C.COLLAPSE_LEVEL for v in rest):
            return j
    return None


def classify(adj, dates, level=C.ALERT_LEVEL, persist=C.ALERT_PERSIST):
    start = int(np.argmax([d.year > C.BASELINE_YEARS[-1] for d in dates]))
    last_year = np.array([(dates[-1] - d).days < 365 for d in dates])
    res = []
    for i in range(adj.shape[0]):
        row = adj[i]
        recent = np.nanmedian(row[last_year]) if np.isfinite(row[last_year]).any() else np.nan
        tc = collapse_index(row, start)
        ta = first_persistent_below(row, level, persist, start)
        if tc is not None and recent < C.COLLAPSE_LEVEL:
            status = "collapsed"
        elif np.isfinite(recent) and recent >= C.HEALTHY_LEVEL:
            status = "healthy"
        else:
            status = "declining"
        # alert active now: the last `persist` valid values are below level and the block has not collapsed
        vals = [v for v in row if np.isfinite(v)]
        active = len(vals) >= persist and all(v < level for v in vals[-persist:]) and status != "collapsed"
        res.append(dict(status=status, tc=tc, ta=ta, recent=float(recent) if np.isfinite(recent) else None, active=active, row=row))
    return res


def months_between(a, b):
    return (b.year - a.year) * 12 + (b.month - a.month)


def backtest(res, dates):
    col = [r for r in res if r["status"] == "collapsed"]
    healthy = [r for r in res if r["status"] == "healthy"]
    leads = []
    for r in col:
        if r["ta"] is None:
            leads.append(None)
        else:
            leads.append(months_between(dates[r["ta"]], dates[r["tc"]]))
    got = [x for x in leads if x is not None]
    # Secondary, descriptive split (reported next to, never instead of, the pre-registered numbers):
    # a "sudden" loss went straight from normal vigour (>= ALERT_LEVEL) to collapse between two images,
    # e.g. a farm cleared or abandoned within one quarter. No quarterly early-warning system can see it coming.
    gradual_leads = []
    sudden = 0
    for r, lead in zip(col, leads):
        row = r["row"]
        prev = [row[j] for j in range(r["tc"]) if np.isfinite(row[j])]
        if prev and prev[-1] >= C.ALERT_LEVEL:
            sudden += 1
        else:
            gradual_leads.append(lead)
    g_ok = [x for x in gradual_leads if x is not None and x >= 3]
    early3 = sum(1 for x in got if x >= 3)
    early6 = sum(1 for x in got if x >= 6)
    early12 = sum(1 for x in got if x >= 12)
    fa = sum(1 for r in healthy if r["ta"] is not None)
    alerted = [r for r in res if r["ta"] is not None]
    alerted_then_collapsed = sum(1 for r in alerted if r["status"] == "collapsed")
    return dict(
        units=len(res), collapsed=len(col), healthy=len(healthy),
        declining=sum(1 for r in res if r["status"] == "declining"),
        collapsed_alerted=len(got),
        early_3m=early3, early_6m=early6, early_12m=early12,
        share_early_3m=round(early3 / max(1, len(col)), 3),
        share_early_6m=round(early6 / max(1, len(col)), 3),
        share_early_12m=round(early12 / max(1, len(col)), 3),
        median_lead_months=float(np.median(got)) if got else None,
        healthy_ever_alerted=fa, healthy_alert_share=round(fa / max(1, len(healthy)), 3),
        alerted=len(alerted), alerted_then_collapsed=alerted_then_collapsed,
        precision=round(alerted_then_collapsed / max(1, len(alerted)), 3),
        # what became of every block that was ever alerted (descriptive; "recovered" = back above the healthy level in the last year)
        alerted_still_weak=sum(1 for r in alerted if r["status"] == "declining"),
        alerted_recovered=sum(1 for r in alerted if r["status"] == "healthy"),
        share_alerted_collapsed_or_weak=round(sum(1 for r in alerted if r["status"] != "healthy") / max(1, len(alerted)), 3),
        active_alerts_now=sum(1 for r in res if r["active"]),
        collapsed_sudden=sudden, collapsed_gradual=len(gradual_leads),
        gradual_early_3m=len(g_ok), share_gradual_early_3m=round(len(g_ok) / max(1, len(gradual_leads)), 3),
        median_lead_gradual=float(np.median([x for x in gradual_leads if x is not None])) if any(x is not None for x in gradual_leads) else None,
        leads=got,
    )


# ---------------------------------------------------------------- outputs
def polygons(units, n, transform):
    from rasterio import features
    from shapely.geometry import shape, mapping
    from shapely.ops import unary_union
    geoms = {}
    for g, v in features.shapes(units, mask=units > 0, transform=transform, connectivity=8):
        geoms.setdefault(int(v), []).append(shape(g))
    out = {}
    for k, gs in geoms.items():
        import shapely
        u = unary_union(gs).simplify(C.RES_LON * 0.6, preserve_topology=True)
        out[k] = mapping(shapely.set_precision(u, 1e-5))
    return out


def r4(x):
    return None if x is None or not np.isfinite(x) else round(float(x), 3)


def change_images(base, snaps, units):
    """Yearly vegetation images + a then-vs-now change map, as transparent PNGs for the web map."""
    from PIL import Image
    out = C.SITE_DATA / "img"
    out.mkdir(parents=True, exist_ok=True)
    years = sorted({d.year for d, _ in snaps})
    imgs = []
    for y in years:
        fs = [f for d, f in snaps if d.year == y]
        nd = np.nanmax(np.stack([load(f, "ndvi") for f in fs]), axis=0)
        rgba = np.zeros(nd.shape + (4,), np.uint8)
        v = np.clip((nd - 0.12) / 0.4, 0, 1)
        on = np.isfinite(nd) & (nd >= 0.12)
        rgba[..., 0] = (40 + 0 * v).astype(np.uint8)
        rgba[..., 1] = (150 + 80 * v).astype(np.uint8)
        rgba[..., 2] = (60 + 20 * v).astype(np.uint8)
        rgba[..., 3] = np.where(on, (140 + 115 * v), 0).astype(np.uint8)
        Image.fromarray(rgba[::2, ::2]).save(out / f"veg_{y}.png", optimize=True)
        imgs.append(y)
    # change: baseline farm pixels lost (red) / kept (green); new farms (blue)
    fs = [f for d, f in snaps if d.year == years[-1]]
    now = np.nanmax(np.stack([load(f, "ndvi") for f in fs]), axis=0)
    was = base >= C.FARM_NDVI
    is_ = now >= C.FARM_NDVI
    rgba = np.zeros(base.shape + (4,), np.uint8)
    rgba[was & is_] = (40, 170, 90, 230)
    rgba[was & ~is_] = (215, 50, 40, 240)
    rgba[~was & is_] = (60, 120, 230, 220)
    Image.fromarray(rgba[::2, ::2]).save(out / "change.png", optimize=True)
    px_ha = (C.RES_LON * 102500) * (C.RES_LAT * 111000) / 10000
    return imgs, dict(kept_ha=round(float((was & is_).sum() * px_ha)), lost_ha=round(float((was & ~is_).sum() * px_ha)),
                      new_ha=round(float((~was & is_).sum() * px_ha)), base_ha=round(float(was.sum() * px_ha)))


def charts(adj, dates, res, summary, sens):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    C.PROOF.mkdir(parents=True, exist_ok=True)
    x = np.array(dates, dtype="datetime64[D]")
    plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False})
    # 1. example: median path of collapsed vs healthy blocks
    fig, ax = plt.subplots(figsize=(10, 4.2))
    for st, colr, lab in [("healthy", "#1d6b47", "Blocks still farmed today"), ("collapsed", "#c3261b", "Blocks that collapsed")]:
        rows = adj[[i for i, r in enumerate(res) if r["status"] == st]]
        if len(rows):
            ax.plot(x, np.nanmedian(rows, axis=0), color=colr, lw=2.5, label=f"{lab} (n={len(rows)})")
            ax.fill_between(x, np.nanpercentile(rows, 25, axis=0), np.nanpercentile(rows, 75, axis=0), color=colr, alpha=.12)
    ax.axhline(C.ALERT_LEVEL, color="#c97a12", ls="--", lw=1.2)
    ax.text(x[1], C.ALERT_LEVEL + .02, "WAHA alert level", color="#c97a12")
    ax.axhline(C.COLLAPSE_LEVEL, color="#555", ls=":", lw=1.2)
    ax.set_ylabel("Vigour vs own 2017-18 baseline")
    ax.set_ylim(0, 1.4)
    ax.legend(frameon=False, loc="lower left")
    ax.set_title("Liwa crescent farm blocks, Sentinel-2, 2017-2026")
    fig.tight_layout(); fig.savefig(C.PROOF / "vigour_paths.png", dpi=130); plt.close(fig)
    # 2. lead-time histogram
    leads = summary["leads"]
    if leads:
        fig, ax = plt.subplots(figsize=(8, 3.6))
        bins = np.arange(min(leads) - 1.5, max(leads) + 3, 3)
        ax.hist(leads, bins=bins, color="#1d6b47", edgecolor="white")
        ax.axvline(0, color="#333", lw=1)
        ax.set_xlabel("Months between WAHA alert and collapse (positive = warned early)")
        ax.set_ylabel("Farm blocks")
        ax.set_title(f"Median warning: {summary['median_lead_months']:.0f} months before collapse")
        fig.tight_layout(); fig.savefig(C.PROOF / "lead_time.png", dpi=130); plt.close(fig)
    # 3. sensitivity
    fig, ax = plt.subplots(figsize=(7, 4.2))
    for p in sorted({s["persist"] for s in sens}):
        pts = sorted([s for s in sens if s["persist"] == p], key=lambda s: s["level"])
        ax.plot([s["healthy_alert_share"] * 100 for s in pts], [s["share_early_3m"] * 100 for s in pts], "o-", label=f"{p} snapshot(s) in a row")
        for s in pts:
            ax.annotate(f"{s['level']:.2f}", (s["healthy_alert_share"] * 100, s["share_early_3m"] * 100), fontsize=8, xytext=(3, 3), textcoords="offset points")
    ch = [s for s in sens if s["level"] == C.ALERT_LEVEL and s["persist"] == C.ALERT_PERSIST][0]
    ax.scatter([ch["healthy_alert_share"] * 100], [ch["share_early_3m"] * 100], s=180, facecolors="none", edgecolors="#c3261b", lw=2, zorder=5)
    ax.set_xlabel("False alarms: % of healthy blocks ever alerted")
    ax.set_ylabel("% of collapsed blocks warned 3+ months early")
    ax.set_title("Trade-off across alert settings (circled = pre-registered)")
    ax.legend(frameon=False, fontsize=9)
    fig.tight_layout(); fig.savefig(C.PROOF / "sensitivity.png", dpi=130); plt.close(fig)


def main():
    from fetch import TRANSFORM
    snaps = snapshots()
    dates = [d for d, _ in snaps]
    print(f"{len(snaps)} snapshots {dates[0]} .. {dates[-1]}")
    base = baseline_ndvi(snaps)
    units, n = make_units(base)
    print(f"{n} farm blocks")
    ndvi, ndmi, si = unit_series(snaps, units, n)
    adj, b, g = adjusted_vigour(ndvi, dates)
    res = classify(adj, dates)
    summary = backtest(res, dates)
    sens = []
    for lv in [0.6, 0.65, 0.7, 0.75, 0.8, 0.85]:
        for p in [1, 2, 3]:
            s = backtest(classify(adj, dates, lv, p), dates)
            sens.append(dict(level=lv, persist=p, share_early_3m=s["share_early_3m"], share_early_6m=s["share_early_6m"],
                             median_lead_months=s["median_lead_months"], healthy_alert_share=s["healthy_alert_share"], precision=s["precision"]))
    # salt signal: bare-soil brightness in the year before collapse vs baseline, collapsed vs healthy
    inbase = np.array([d.year in C.BASELINE_YEARS for d in dates])
    def si_change(i, upto):
        b0 = np.nanmedian(si[i, inbase]); w = si[i, max(0, upto - 4):upto]
        return (np.nanmedian(w) - b0) if np.isfinite(b0) and np.isfinite(w).any() else np.nan
    sc_col = [si_change(i, r["tc"]) for i, r in enumerate(res) if r["status"] == "collapsed"]
    sc_hea = [si_change(i, len(dates)) for i, r in enumerate(res) if r["status"] == "healthy"]
    salt = dict(collapsed_median=r4(np.nanmedian(sc_col)) if len(sc_col) else None,
                healthy_median=r4(np.nanmedian(sc_hea)) if len(sc_hea) else None)

    imgs, area = change_images(base, snaps, units)
    px_ha = (C.RES_LON * 102500) * (C.RES_LAT * 111000) / 10000
    sizes = ndimage.sum(units > 0, units, index=np.arange(1, n + 1)) * px_ha
    cms = ndimage.center_of_mass(units > 0, units, index=np.arange(1, n + 1))
    polys = polygons(units, n, TRANSFORM)

    feats = []
    for i, r in enumerate(res):
        k = i + 1
        if k not in polys:
            continue
        cy, cx = cms[i]
        lon, lat = TRANSFORM * (cx + .5, cy + .5)
        feats.append(dict(type="Feature", geometry=polys[k], properties=dict(
            id=k, ha=round(float(sizes[i]), 2), status=r["status"], active=r["active"],
            alert=dates[r["ta"]].isoformat() if r["ta"] is not None else None,
            collapse=dates[r["tc"]].isoformat() if r["tc"] is not None else None,
            lead=months_between(dates[r["ta"]], dates[r["tc"]]) if (r["ta"] is not None and r["tc"] is not None) else None,
            recent=r4(r["recent"]), base=r4(b[i]), lon=round(lon, 5), lat=round(lat, 5))))
    C.OUT.mkdir(parents=True, exist_ok=True)
    gj = dict(type="FeatureCollection", features=feats)
    (C.OUT / "units.geojson").write_text(json.dumps(gj, separators=(",", ":")))
    series = dict(dates=[d.isoformat() for d in dates], region=[r4(x) for x in g],
                  units={str(i + 1): dict(v=[r4(x) for x in adj[i]], n=[r4(x) for x in ndvi[i]], m=[r4(x) for x in ndmi[i]], s=[r4(x) for x in si[i]]) for i in range(n)})
    (C.OUT / "series.json").write_text(json.dumps(series, separators=(",", ":")))

    summary_out = {k: v for k, v in summary.items() if k != "leads"}
    summary_out.update(dict(
        generated=date.today().isoformat(), snapshots=len(dates), first=dates[0].isoformat(), last=dates[-1].isoformat(),
        aoi=C.AOI, rule=dict(alert_level=C.ALERT_LEVEL, persist=C.ALERT_PERSIST, collapse_level=C.COLLAPSE_LEVEL, healthy_level=C.HEALTHY_LEVEL),
        area_ha=area, salt_signal=salt, sensitivity=sens, lead_distribution=summary["leads"], years=imgs))
    C.PROOF.mkdir(parents=True, exist_ok=True)
    (C.PROOF / "summary.json").write_text(json.dumps(summary_out, indent=1))
    charts(adj, dates, res, summary, sens)

    C.SITE_DATA.mkdir(parents=True, exist_ok=True)
    for f in ["units.geojson", "series.json"]:
        shutil.copy(C.OUT / f, C.SITE_DATA / f)
    shutil.copy(C.PROOF / "summary.json", C.SITE_DATA / "summary.json")
    (C.SITE_DATA / "charts").mkdir(exist_ok=True)
    for png in C.PROOF.glob("*.png"):
        shutil.copy(png, C.SITE_DATA / "charts" / png.name)
    print(json.dumps({k: v for k, v in summary_out.items() if k not in ("sensitivity", "lead_distribution")}, indent=1))


if __name__ == "__main__":
    main()
