# WAHA | one blinded field pilot

**A plan and blank tools, not ground truth.** Can a satellite decline flag help prioritize blocks for an inspection? Compare measured soil electrical conductivity (EC, dS/m) between pre-matched blocks. The flag is not a salt diagnosis; an unflagged block is not necessarily healthy. This feasibility pilot cannot establish cause, geographic prevalence, sensitivity, crop loss prevented or water saved.

## Coordinator: before any readings

1. Name a coordinator and a different assessor. Freeze the satellite snapshot/date, the visit window, eligibility and a target number of pairs before selection. Record these, the allowable match tolerances and the measurement procedure in a **private** dated plan. The assessor must not know the labels.
2. Within a predeclared locality, pair one active flagged, noncollapsed block with one eligible unflagged block from the same irrigation context, similar block size/land use and visit period. No future outcomes, known EC or convenient visible damage for selection. If several controls qualify, draw one at random without replacement before measurements. If none qualify, log the exclusion privately. Never reuse a block, substitute after seeing results, or imply that alert status was randomly assigned. If recruiting backups, predeclare and report them separately.
3. Copy the [blank private pairs CSV](pairs_template.csv) **outside this repo and any shared/synced folder**. Give each pair a private code of the form P followed by 3–6 digits. Use each B-prefixed 3–6 digit private block alias once, including across pairs. No farm name, phone, GPS or actual map ID in the kit; maintain any essential navigation mapping separately under the coordinator's control. Store completed files on a restricted device; never commit or upload them.
4. Download the kit and use Python 3.8+ (standard library, no installation or network call from the tool). From the directory containing `pilot.py`, point the commands below at private paths. The output parent must exist; the run folder must not. For Windows, `py` can replace `python`.

```text
python pilot.py prepare /private/pairs.csv /private/run1
```

This creates **coordinator-private/key.csv** + an integrity checksum, and an **assessor-only** folder with two files: **schedule.csv** (the original neutral roster in shuffled order, keep unchanged) and **visits.csv** (same codes with blank data cells, fill this one only). [Blank assessor sheet layout](observations_template.csv). Do not regenerate a key for the same visits. Safeguard the original key and pre-visit checksum. Keep a denominator of screened, matched, and planned blocks/pairs in your private plan.

## Hand off only the blind materials

Give the assessor only the generated neutral schedule and visits sheet and the [assessor card](ASSESSOR.md), plus a copy of the generic pilot.py for locking. Do not share this guide, the private key, pair order, matching sheet, map links or labels. Supply minimum neutral navigation directions one visit at a time outside the kit; do not disclose a status, pair relationship or rank. Do not use WAHA's interactive Field Check to record a blinded study: it can reveal a block's status. If a label leaks, stop, mark the incident privately by visit code, and exclude the affected pair from the primary blinded comparison, reporting why; never silently replace it. Use `qc_failed` for a consented but invalid/blinding-breached reading, without retaining measurement data.

## Lock, then summarize

Before joining to the key, the assessor checks every planned code against the unchanged neutral schedule, provides a final status for each, and locks the completed CSV (no key required). The lock rejects duplicate, unknown and missing scheduled codes before any labels are opened. Reordering rows is fine. Do not edit or resave the source schedule. If a row really was lost and cannot be recovered, pass `--allow-missing` after documenting the deviation; it still rejects unknown codes.

```text
python pilot.py lock /private/run1/assessor-only/visits.csv /private/visits-lock.json --schedule /private/run1/assessor-only/schedule.csv
```

Retain dated read-only copies of the sheet, original schedule and lock receipt separately **before unblinding**. The report also checks that the receipt points to this run’s original neutral schedule. These checks detect errors and subsequent drift, not malicious changes or invented readings, and cannot prove consent. Never send identifying notes with the sheet. The coordinator reconciles codes/consent and runs:

```text
python pilot.py report /private/run1 /private/run1/assessor-only/visits.csv /private/visits-lock.json
```

For previously prepared runs without a neutral schedule, keep the existing key and retain the matching earlier kit version rather than regenerating it. The report contains aggregates only. Each complete pair contributes one **flagged minus comparison** EC difference. Report planned/attempted/measured visits, complete and incomplete pairs, all missingness reasons, positive/zero/negative differences and their median (dS/m). Zero is a real result; `null` = not estimable (no complete pairs), not zero. A missing row is reported as `not_returned`, not guessed as measured or attempted. Attempts include no access or refusal; `withdrawn` counts a withdrawn attempted visit, not an observed measurement. Optional dripper checks are context, not primary outcomes. Publish no row-level codes, map pins, checksums tied to people, or small subgroup details that could reveal a farm. If a withdrawal arrives after lock, suppress the affected reading, version/relock the corrected sheet and transparently note that withdrawal; do not reconstruct the data. Agree on a retention deadline at consent, then delete or return identifying navigation links, keys and local raw records. Only a real consented field study can produce ground truth.

**Check the tool without a farm:** `python test_pilot.py` exercises synthetic pairs in an automatically removed local temporary directory; it does not count as evidence.
