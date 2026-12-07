"""WAHA pipeline configuration.

All thresholds used by the alert rule are fixed here BEFORE the backtest is run,
so the backtest measures the rule as written, not a rule tuned to the answer.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "cache"          # raw monthly mosaics (not committed)
OUT = ROOT / "data" / "derived"          # farm units, time series (committed, small)
SITE_DATA = ROOT / "site" / "data"       # what the web dashboard reads
PROOF = ROOT / "proof" / "backtest"      # backtest report + charts

STAC_URL = "https://earth-search.aws.element84.com/v1"
COLLECTION = "sentinel-2-l2a"

# Liwa crescent, Al Dhafra (lon_min, lat_min, lon_max, lat_max), EPSG:4326
AOI = (53.30, 22.92, 54.32, 23.22)
# ~20 m grid at 23 degrees N
RES_LON = 0.000195
RES_LAT = 0.000180

# Quarterly snapshots: one mosaic per (year, month) below
YEARS = list(range(2017, 2027))
MONTHS = [1, 4, 7, 10]
MAX_CLOUD = 20  # tile-level cloud %, per scene

BANDS = {"green": "green", "red": "red", "nir": "nir", "swir16": "swir16", "scl": "scl"}
# Sentinel-2 scene classification classes we keep (vegetation, bare soil, water, unclassified)
SCL_OK = {4, 5, 6, 7}

# ---- Farm detection ----
BASELINE_YEARS = (2017, 2018)       # the "before" period
FARM_NDVI = 0.18                    # pixel counts as farm if its baseline NDVI >= this
MIN_UNIT_PX = 10                    # 10 px x 400 m2 = 0.4 ha minimum
BLOCK_PX = 25                       # large farms are split into 25x25 px (500 m) blocks

# ---- Alert rule (pre-registered) ----
ALERT_LEVEL = 0.75                  # vigour below 75% of the farm's own seasonal baseline,
ALERT_PERSIST = 2                   # ... after removing the region-wide factor, for 2 snapshots in a row
COLLAPSE_LEVEL = 0.50               # "collapsed": below 50% of baseline and never back above it
HEALTHY_LEVEL = 0.80                # "healthy": last-year vigour >= 80% of baseline
