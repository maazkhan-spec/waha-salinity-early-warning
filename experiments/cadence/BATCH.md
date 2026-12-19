# Batch archive inventory for the matched holdout

This is the whole-cohort retrieval step, not a second selection of favorable blocks and not performance evidence. The experiment branch changes no alert, runtime, live site or submission. The [paired evaluator](README.md) still needs normalized measured rows and independently fixed outcome anchors.

## Reproduce

From the repo root (Python standard library and curl, no key):

```sh
python3 experiments/cadence/inventory.py site/data/units.geojson --workers 4 > catalogue-preflight.json
python3 experiments/cadence/inventory.py site/data/units.geojson --mode full --workers 4 > catalogue-all.json
(cd experiments/cadence && python3 -m unittest -v test_inventory test_score)
```

By default the preflight uses ten calendar windows fixed without inspecting outcomes: January 2017, February 2018, March 2019, April 2020, May 2021, June 2022, July 2023, August 2024, September 2025, October 2026, including both endpoints. Full mode plans **118 distinct months** from January 2017 through October 2026 (24 seasonal-reference months, 48 calibration-era months and 46 paired replay months). Rerun any failed windows with repeated `--month YYYY-MM`; keep earlier successful manifests. The command exits nonzero on an incomplete run while printing explicit failed-window records. `--summary-only` strips individual candidates for compact review. The authoritative reproducibility unit is a full retained dated manifest, not the summary or the mutable endpoint alone.

The 1,563-block published census blob is pinned byte-for-byte to source commit `22ff015`; verify its Git blob identity and report its SHA-256. The geographic rule yields 547 test, 660 calibration and 356 buffer blocks from the complete roster. Neither case labels nor calendar outcomes select retrieval jobs. Longitude bands are a deterministic split, not proof of independent farms/owners.

## Measured preflight (2026-12-19 UTC)

The dated result is [summary](preflight-summary.json) and the [full manifest](preflight-manifest.json.gz). **10/10** chosen windows completed, 0 failed and 0 complete-empty. 443 raw STAC items yielded 347 newest processing versions and **277** candidate scene-month records after the tile-cloud and asset metadata gates, across tiles 39QYF, 39QZF and 40QBL. Each window's candidate bounding-box union included the centroid of every holdout block (547/547 per window). That is **not** 100% usable block data: pixels and actionable availability were not checked in this batch.

```sh
gzip -dc experiments/cadence/preflight-manifest.json.gz | sha256sum
# 502fe39f2d8d79722f77600be53cf42a07c4b298449ef8bc2d780dd3490c6019
```

## What an inventory row means

* One shared public Element 84 Earth Search `sentinel-2-l2a` query per **area and UTC calendar month**, with pagination; no widening into the following month. A complete empty result is separate from a timeout, invalid data, repeated item/page or unexpected pagination link. The known replay mosaic's nominal date does not authenticate any scene.
* Keep the latest processing version of each satellite/tile/acquisition-day before evaluating tile cloud and required asset links. Save asset hrefs and radiometry metadata, MGRS tile, tile cloud, WGS84 bounding box, acquisition UTC, SAFE product identifier, processing baseline, BOA-offset flag, and STAC creation and update metadata. Eligible tile cloud is below 20%; a link is not a successful raster download. Choosing newest processing is suitable for an archive preflight and can select a version generated after the target replay date. Preserve provenance; **historical actionability is null**, not acquisition, STAC insertion, SAFE generation or modern source listing time.
* `bbox_only_possible` counts **published point centroids** in at least one candidate item bounding box. It is a coarse upper-bound screen for that centroid proxy, not a count of blocks with clear imagery, full polygon coverage, independent acquisition days or usable normalized vigour. Rotated/partial swaths, invalid/cloudy pixels, missing assets and timing can all reduce the denominator. Boundary slivers can also overlap with a centroid outside.
* Earth Search reaching the final page means enumeration in this catalogue only, not complete Sentinel-2 capture. [Known collection limitations](https://github.com/Element84/earth-search/blob/main/docs/collections/sentinel-2-l2a.md#known-issues) and later catalogue revisions can change counts.

## Next: one shared block-month extraction per tile, then independent labels

Save and reuse each qualifying scene's raster windows for nearby blocks instead of issuing 1,563 repeated archive searches. Keep 20 m aligned polygon and SCL-valid coverage per block and scene; log at least 60% valid-cell checks and explicit no-data reasons. Select an eligible actually acquired month observation, retaining per-block provenance and dates; both model arms then share the same resulting record. Compute separate frozen seasonal/region references per protocol. Review labels separately before seeing arm results. Historical timing needs source versions known at a common decision cutoff, including availability of observations and reference/calibration dependencies and runtime processing completion. Otherwise call the signal a retrospective acquisition-date experiment, never a verified operational alert. Do not feed catalogue rows directly into the performance evaluator, and do not claim a changed success rate here.
