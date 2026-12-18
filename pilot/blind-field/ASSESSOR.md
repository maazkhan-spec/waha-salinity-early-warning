# Assessor card | coded inspection

Take only this card, **schedule.csv** (leave unchanged), **visits.csv** (your editable sheet), the private procedure agreed before visits, and minimum directions provided separately. Do not look up the blocks on a public map or open WAHA's alert pages. Use the supplied random visit order when practical. If you learn a block's alert or pair, stop measuring and notify the coordinator privately; never guess missing measurements.

**Before entering or measuring**, explain the one-time inspection, what will be recorded, who will see it, the planned deletion date, voluntary participation and withdrawal route. Obtain explicit permission from the authorized owner/manager. No permission, no measurements. Do not record names, addresses, phones, coordinates or photos on this sheet.

**Measure the same way at every visit.** With an appropriate meter and trained local partner, preselect and record one soil EC method for both groups. Follow the meter's validated calibration/check and temperature-compensation instructions. Use the agreed comparable point, depth (the WAHA plan uses 0–15 cm), time relative to irrigation, replicate rule and **same method and units** (dS/m). Do not mix a direct probe with a soil-extract reading or EC with another measure; if the meter reports different units, follow the agreed verified conversion or mark QC failed. Do not report an estimate by eye. Check drippers only with permission; observe up to 10 by the same agreed selection rule. Do not diagnose salinity or change irrigation.

**Fill one row per visit code.** Do not edit the code. Enter decimal numbers with a dot, no unit suffix or thousands separators. Use the pre-agreed single EC reading or replicate summary (0 is valid if actually measured). Record optional dripper counts together: number checked (1–10) and number blocked (0–number checked), or leave both blank.

| Situation | visit_outcome | permission | meter_qc | EC and dripper counts |
|---|---|---|---|---|
| Observed under permission, QC passed | measured | yes | pass | EC required; counts optional |
| Permission declined | declined | no | blank | blank |
| Permission withdrawn | withdrawn | withdrawn | blank | blank; remove any earlier observations |
| No access / unable to get permission | no_access | not_obtained | blank | blank |
| Never attempted | not_visited | not_obtained | blank | blank |
| Permission obtained but method/QC failed or blindness was broken | qc_failed | yes | fail | blank |

“Blank” means **leave the cell empty**, not the word “blank”. When finished, inspect every line for omissions and mistakes while still blind. Keep the sheet private. Lock it against the unchanged schedule before the coordinator shares any labels: `python pilot.py lock PATH_TO_COMPLETED_CSV NEW_LOCK_JSON --schedule PATH_TO_SCHEDULE_CSV`. Correct any unknown or missing code while still blind. If an outcome really was lost, explain the missing row privately and add `--allow-missing` to lock; do not guess it. Use the exact saved bytes; an edited file needs a new, documented lock. This sheet is not for real-time advice, payment, or communication with producers.
