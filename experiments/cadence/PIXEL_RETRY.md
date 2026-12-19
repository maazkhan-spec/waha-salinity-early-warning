# Public raster endpoint reliability

The [pixel sample](PIXELS.md) reports the first complete run finished at approximately 16:24 UTC on 19 December 2026 (**246/246 usable**, no unknown or low coverage). Two independently reread polygons reproduced center-cell counts and raw NDVI to within 0.000002. This does not show that coverage can be fetched reliably at any later time.

A second four-job run against **the same manifest and inputs, with the final extraction script**, finished at 16:26:39 UTC. GDAL reported connection timeouts while opening the first candidate's red asset in **all four** jobs. The runner correctly marked **246/246 unknown_raster_error**, 0 usable and 0 below coverage; it did not silently choose a later scene or treat the network failure as poor vegetation coverage.

| Band | Month | First run usable | Repeat unresolved after the built-in retry |
|---|---|---:|---:|
| 53.4°E | Jul 2023 | 89/89 | 89/89 |
| 53.4°E | Aug 2024 | 89/89 | 89/89 |
| 54.2°E | Jul 2023 | 34/34 | 34/34 |
| 54.2°E | Aug 2024 | 34/34 | 34/34 |

A single-job retry of east July finished after 16:27 UTC and again returned 34/34 unresolved, with the same first-asset connection warning. Thus simply dropping concurrency did not produce a recovery within this check.

Both outcomes are part of the feasibility finding. Archive the measured rows/COG windows once retrieved, checkpoint all jobs, retry failed windows sequentially if needed, and preserve error denominators. Do not overwrite a dated successful evidence file with a failed retry or use network availability as an ecological outcome. Still no efficacy or historic actionability claim.
