"""Step 1: build one cloud-masked Sentinel-2 mosaic per quarter over the Liwa crescent.

Reads Cloud-Optimised GeoTIFFs straight from the public Earth Search catalogue
(no account, no key), warps them onto one fixed 20 m grid, and stores per-snapshot
NDVI, NDMI, a soil salinity index and a validity mask as compressed .npz files.

    python pipeline/fetch.py            # all snapshots (resumes; skips cached)
    python pipeline/fetch.py 2018-01    # one snapshot
"""
import calendar
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pystac_client
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import from_bounds
from rasterio.vrt import WarpedVRT

import config as C

W = int(round((C.AOI[2] - C.AOI[0]) / C.RES_LON))
H = int(round((C.AOI[3] - C.AOI[1]) / C.RES_LAT))
TRANSFORM = from_bounds(*C.AOI, W, H)

GDAL_ENV = dict(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
    CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
    GDAL_HTTP_MULTIPLEX="YES",
    GDAL_HTTP_MAX_RETRY="5",
    GDAL_HTTP_RETRY_DELAY="2",
    VSI_CACHE="TRUE",
)


def read_band(item, key):
    """Read one asset onto the AOI grid, returning reflectance (float32) or SCL (uint8)."""
    asset = item.assets[key]
    rb = (asset.extra_fields.get("raster:bands") or [{}])[0]
    scale, offset = rb.get("scale", 1.0), rb.get("offset", 0.0)
    # Earth Search has already removed the processing-baseline-04.00 BOA offset (-1000 DN) from the
    # pixels of items flagged earthsearch:boa_offset_applied, while raster:bands still lists it.
    # Applying it again darkens every band by 0.1 and inflates NDVI (found and fixed in v2, see
    # proof/backtest/README.md). For those items the DN are already harmonised reflectance x 10000.
    if item.properties.get("earthsearch:boa_offset_applied"):
        offset = 0.0
    resampling = Resampling.nearest if key == "scl" else Resampling.average
    with rasterio.Env(**GDAL_ENV):
        with rasterio.open(asset.href) as src:
            with WarpedVRT(src, crs="EPSG:4326", transform=TRANSFORM, width=W, height=H,
                           resampling=resampling, nodata=0) as vrt:
                dn = vrt.read(1)
    if key == "scl":
        return dn.astype(np.uint8)
    refl = dn.astype(np.float32) * scale + offset
    refl[dn == 0] = np.nan
    return refl


def pick_items(client, year, month):
    """Lowest-cloud scene per MGRS tile within the month (widened if needed)."""
    last = calendar.monthrange(year, month)[1]
    windows = [f"{year}-{month:02d}-01/{year}-{month:02d}-{last}"]
    # widen to the following month if the first window gives too little
    nm, ny = (month % 12) + 1, year + (month == 12)
    windows.append(f"{year}-{month:02d}-01/{ny}-{nm:02d}-{calendar.monthrange(ny, nm)[1]}")
    # Tiles at orbit edges often hold only a partial data strip, so we do not cap scenes per
    # tile: we return every clear scene, clearest first, and build() reads them until the
    # AOI is covered, skipping scenes whose footprint adds nothing new.
    seen, out = set(), []
    for win in windows:
        items = list(client.search(collections=[C.COLLECTION], bbox=list(C.AOI), datetime=win,
                                   query={"eo:cloud_cover": {"lt": C.MAX_CLOUD}}).items())
        # The catalogue holds some acquisitions twice (original processing "_0_" and ESA's
        # reprocessing "_1_"). Keep only the newest processing of each tile and date, so one
        # mosaic never mixes two radiometric versions of the same scene.
        newest = {}
        for it in items:
            sat, tile, day, ver = it.id.split("_")[:4]
            k = (sat, tile, day)
            if k not in newest or int(ver) > int(newest[k].id.split("_")[3]):
                newest[k] = it
        for it in sorted(newest.values(), key=lambda i: i.properties.get("eo:cloud_cover", 100)):
            if it.id not in seen:
                seen.add(it.id)
                out.append(it)
    return out


def footprint_window(item):
    """Pixel window (rows, cols) of the item's bounding box on the AOI grid."""
    x0, y0, x1, y1 = item.bbox
    c0 = max(0, int((x0 - C.AOI[0]) / C.RES_LON)); c1 = min(W, int((x1 - C.AOI[0]) / C.RES_LON) + 1)
    r0 = max(0, int((C.AOI[3] - y1) / C.RES_LAT)); r1 = min(H, int((C.AOI[3] - y0) / C.RES_LAT) + 1)
    return slice(r0, r1), slice(c0, c1)


def build(year, month, client):
    out = C.CACHE / f"{year}-{month:02d}.npz"
    if out.exists():
        if np.load(out)["valid"].mean() >= 0.95:
            return out, "cached"
        out.unlink()  # incomplete mosaic from an earlier run: rebuild it
    items = pick_items(client, year, month)
    if not items:
        return out, "no scenes"
    filled = np.zeros((H, W), bool)
    acc = {k: np.full((H, W), np.nan, np.float32) for k in ["green", "red", "nir", "swir16"]}
    used = []
    for it in items:
        rs, cs = footprint_window(it)
        if rs.start >= rs.stop or cs.start >= cs.stop or filled[rs, cs].mean() > 0.98:
            continue  # this scene cannot add meaningful new coverage
        with ThreadPoolExecutor(5) as ex:
            res = dict(zip(C.BANDS, ex.map(lambda k: read_band(it, k), C.BANDS.values())))
        ok = np.isin(res["scl"], list(C.SCL_OK)) & ~filled
        for k in acc:
            ok &= np.isfinite(res[k])
        if ok.any():
            for k in acc:
                acc[k][ok] = res[k][ok]
            filled |= ok
            used.append(it.id)
        if filled.mean() > 0.995:
            break
    g, r, n, s = (acc[k] for k in ["green", "red", "nir", "swir16"])
    with np.errstate(invalid="ignore", divide="ignore"):
        ndvi = (n - r) / (n + r)
        ndmi = (n - s) / (n + s)
        si = np.sqrt(np.clip(g, 0, None) * np.clip(r, 0, None))  # salinity index SI = sqrt(G*R)
    q = lambda a: np.where(np.isfinite(a), np.clip(a * 10000, -32000, 32000), -32768).astype(np.int16)
    np.savez_compressed(out, ndvi=q(ndvi), ndmi=q(ndmi), si=q(si), valid=filled,
                        scenes=np.array(used))
    return out, f"{len(used)} scenes, {filled.mean():.1%} covered"


def main():
    C.CACHE.mkdir(parents=True, exist_ok=True)
    client = pystac_client.Client.open(C.STAC_URL)
    targets = [(y, m) for y in C.YEARS for m in C.MONTHS]
    if len(sys.argv) > 1:
        y, m = sys.argv[1].split("-")
        targets = [(int(y), int(m))]
    today = time.localtime()
    targets = [(y, m) for y, m in targets if (y, m) < (today.tm_year, today.tm_mon)]

    def job(ym):
        t = time.time()
        try:
            path, msg = build(*ym, client)
        except Exception as e:  # keep going; a failed snapshot can be re-run
            msg = f"FAILED {e!r}"[:200]
        print(f"{ym[0]}-{ym[1]:02d}: {msg} ({time.time() - t:.0f}s)", flush=True)

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(job, targets))


if __name__ == "__main__":
    main()
