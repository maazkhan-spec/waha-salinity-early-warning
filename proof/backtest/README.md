# Backtest

Rebuilt by `python pipeline/fetch.py && python pipeline/analyze.py && python pipeline/audit.py`.

| File | What it is |
|---|---|
| `summary.json` | Every headline number on the site, plus the full sensitivity sweep and lead-time list |
| `vigour_paths.png` | Median vigour of blocks that collapsed vs blocks still farmed, with the alert level |
| `lead_time.png` | Months between WAHA's first alert and the collapse, one bar per collapsed block |
| `sensitivity.png` | All 18 combinations of alert level and persistence; the circled point is the pre-registered rule |
| `audit.json` | Visual spot-check: a seeded random sample of "collapsed" and "healthy" blocks, green cover before and after |
| `v1/` | Results of the first run, kept for transparency (see the correction below) |

## The rule (fixed before the first run, unchanged since)

Alert when a block's adjusted vigour stays below **0.75** of its own same-season 2017–18 level for **2** quarterly images in a row. Collapsed when it falls below **0.50** and never comes back. Healthy when its last-year median is at least **0.80**. See [`pipeline/config.py`](../../pipeline/config.py).

## Correction log

**v2 (7 December 2026): satellite offset bug fixed.** While building the visual spot-check we found that the region-wide factor had drifted to 1.5–3× its 2017–18 level, for mature farms as much as young ones. Real mature palms cannot triple their green cover, so we traced it. Earth Search marks reprocessed Sentinel-2 scenes `earthsearch:boa_offset_applied: true`, which means the −0.1 reflectance offset has already been removed from the pixels, but the scenes still list that offset in their metadata. Our v1 pipeline applied it a second time. That darkened every band by 0.1 and inflated NDVI on those scenes. The catalogue also holds some acquisitions twice (original and reprocessed), and v1 could mix both in one mosaic.

We checked the fix on one scene with both versions (tile 39QYF, 1 July 2018). Desert median NDVI was 0.072 in the original, 0.075 in the reprocessed scene read correctly, and 0.093 with the double offset.

In v2, `pipeline/fetch.py` skips the offset for flagged scenes and keeps only the newest processing of each tile and date. All 40 mosaics were rebuilt. The alert rule and thresholds were not touched. v1 numbers stay in `v1/` so anyone can compare.

| Headline | v1 (offset bug) | v2 (fixed) |
|---|---|---|
| Farm blocks | 1,591 | 1,563 |
| Blocks collapsed | 122 | 102 |
| Collapses warned 3+ months ahead | 86.9% | 84.3% |
| Collapses warned 6+ months ahead | 80.3% | 76.5% |
| Median warning | 33 months | 21 months |
| Healthy blocks ever alerted | 13.3% | 9.9% |
| Blocks on alert at the end | 338 | 256 |

The spot-check (`audit.json`) was run on v2 only: all 12 sampled collapsed blocks lost green cover between 2018 and 2026 (median −59%), and the 6 sampled healthy blocks gained (median +22%).
