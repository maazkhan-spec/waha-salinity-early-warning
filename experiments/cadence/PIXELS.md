# Tiled QA: from catalogue candidates to block pixels

**First complete run:** 246/246 preselected block-months met the joint pixel-quality gate, with zero unresolved. Four shared scene-window reads supplied 123 actual polygons in each of two months. A later replay encountered public COG connection failures in every job; see [the repeatability check](PIXEL_RETRY.md). This is coverage for a bounded sample only, **not the complete 547-block retrospective holdout, not performance and not 100% accurate warnings**.

| Holdout band | Month | Passed / planned | Unknown or below coverage | Joint valid / total polygon cells | Earliest qualifying tile scene |
|---|---|---:|---:|---:|---|
| 53.4°E | Jul 2023 | 89/89 | 0 | 10,905/10,905 | `S2A_39QYF_20230705_0_L2A` |
| 53.4°E | Aug 2024 | 89/89 | 0 | 10,905/10,905 | `S2A_39QYF_20240808_1_L2A` |
| 54.2°E | Jul 2023 | 34/34 | 0 | 5,200/5,200 | `S2A_40QBL_20230705_0_L2A` |
| 54.2°E | Aug 2024 | 34/34 | 0 | 5,200/5,200 | `S2A_40QBL_20240805_0_L2A` |

All admitted cells were SCL class **5** (classified as non-vegetated by this product), not class 4 or 7. The gate preserves the production convention of admitting classes 4, 5, 6 and 7 for spectral measurement; do not interpret the coverage count as confirmed canopy, agricultural health, an accuracy claim, or proof of cloud-free pixels. Median raw NDVI values varied by block; these values are not the same as normalized vigour. Treat any clipping/no-data, cloud and classification artifacts as a data-quality question, not a positive or negative alert.

## Frozen sample and input evidence

Before inspecting pixel outcomes, fix the westernmost and easternmost nonempty, buffered holdout bands and their complete 89+34 polygons; choose the earliest quarterly month and earliest off-quarter month **in the holdout period of the preflight manifest** (Jul 2023 and Aug 2024). The 123 blocks and two months were not sampled randomly and are not representative of all blocks or seasons. The unit and scene inputs are byte-pinned to the previous cohort commit, including SHA checks. Each job shares one raster window per intersecting scene and reuses its red, NIR and SCL values for all pending polygons. Within each UTC calendar month choose earliest eligible acquisition, then scene ID for ties. A prior unresolved asset blocks selection for the affected polygon; it is not treated like a scene that was read and failed coverage.

Use the original WAHA fixed EPSG:4326 raster grid (5,231 × 1,667, about 20 m) and count every pixel center in each entire geometry, including cells outside a scene. Warped science bands use area-average and SCL nearest. DN nodata remains invalid after scaling; avoid double application of BOA offset. A cell enters the numerator only if both bands and SCL qualify and NDVI is physically bounded with positive denominator. No resampling across time, cross-scene fill, or replacement polygons. Tile/scene bounding boxes are used only to skip non-overlapping jobs, never to infer usable pixels.

The [summary](pixel-sample-summary.json) and [compressed per-block result](pixel-sample.json.gz) preserve the full denominator, raw measurements, accepted classes, scene and SAFE product identity, exact acquisition UTC, Earth Search record dates, baseline version, source assets, and nullable actionability. Earth Search record creation does not prove availability to a farm or an alert pipeline; even verified version-specific channel publication is not operational readiness. The versioned west August product is independently listed in the [Copernicus Data Space catalogue](https://catalogue.dataspace.copernicus.eu/odata/v1/Products(765524da-f41c-442f-9a84-3c775230df1c)), but warning timing is not established. Reuse the pinned Earth Search v1 manifest rather than switching catalogue versions. All historic actionable dates remain unknown.

## Reproduce

Requires system GDAL Python bindings and NumPy, and HTTPS range access to the public Sentinel-2 GeoTIFFs.

```sh
for b in 534 542; do
  for m in 2023-07 2024-08; do
    /usr/bin/python3 experiments/cadence/pixels.py site/data/units.geojson \
      experiments/cadence/preflight-manifest.json.gz --band "$b" --month "$m" > "$b-$m.json"
  done
done
(cd experiments/cadence && /usr/bin/python3 -m unittest -v test_pixels test_inventory test_score)
gzip -dc experiments/cadence/pixel-sample.json.gz | sha256sum
# 39ae46865727dcafe6253cd399fa133040665dfbfef78eb78bdfd96d4b025bb7
```

**Next benchmark gate:** Obtain all frozen monthly inputs across the rest of the held-out region and both years of seasonal references, normalize without test leakage, and pre-lock independent outcome labels. Do not compare monthly and quarterly recall or healthy false-alert rates from these two windows. No production rule, site or submission change.
