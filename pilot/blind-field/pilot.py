"""WAHA matched-visit pilot: offline, standard library only. See README.md."""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import secrets
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

PAIRS = "pair,flagged_block_code,comparison_block_code".split(",")
KEY = "pair,arm,block_code,visit_code".split(",")
OBS = "visit_code,visit_outcome,permission,meter_qc,ec_ds_m,drippers_checked,drippers_blocked".split(",")
OUTCOMES = {"measured", "declined", "withdrawn", "no_access", "qc_failed", "not_visited"}
BLANK_OUTCOMES = {"declined", "withdrawn", "no_access", "not_visited"}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def rows(path, fields):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        check(reader.fieldnames == fields, f"Expected columns: {','.join(fields)}")
        data = list(reader)
    for i, row in enumerate(data, 2):
        check(None not in row and None not in row.values(), f"Wrong number of fields at row {i}")
        row.update({k: v.strip() for k, v in row.items()})
    return data


def write_table(path, fields, items):
    with path.open("x", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(items)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def prepare(pair_file, directory):
    pairs = rows(pair_file, PAIRS)
    check(pairs, "Fill the private coordinator template with pre-matched pairs first.")
    seen_pairs, seen_blocks, seen_visits = set(), set(), set()
    key = []
    for r in pairs:
        pair = r["pair"]
        check(re.fullmatch(r"P[0-9]{3,6}", pair) and pair not in seen_pairs, "Invalid or repeated pair code.")
        seen_pairs.add(pair)
        for arm, col in [("flagged", PAIRS[1]), ("comparison", PAIRS[2])]:
            block = r[col]
            check(re.fullmatch(r"B[0-9]{3,6}", block) and block not in seen_blocks,
                  "Use each opaque block code once across the entire manifest.")
            seen_blocks.add(block)
            visit = "V" + secrets.token_hex(5).upper()
            while visit in seen_visits:
                visit = "V" + secrets.token_hex(5).upper()
            seen_visits.add(visit)
            key.append(dict(pair=pair, arm=arm, block_code=block, visit_code=visit))
    dest = Path(directory)
    dest.mkdir(mode=0o700, parents=False, exist_ok=False)
    private, blind = dest / "coordinator-private", dest / "assessor-only"
    private.mkdir(mode=0o700)
    blind.mkdir(mode=0o700)
    write_table(private / "key.csv", KEY, key)
    (private / "key.sha256").write_text(digest(private / "key.csv")+"\n", encoding="ascii")
    sequence = [dict(visit_code=r["visit_code"]) for r in key]
    secrets.SystemRandom().shuffle(sequence)
    write_table(blind / "visits.csv", OBS, sequence)
    print("Prepared fresh private key and separate assessor-only visits.csv. Do not share the parent folder.")


def measure(row):
    status = row["visit_outcome"]
    check(status in OUTCOMES, "Use a documented visit_outcome (no blank final rows).")
    consent, qc, ec = row["permission"], row["meter_qc"], row["ec_ds_m"]
    count, blocked = row["drippers_checked"], row["drippers_blocked"]
    if status in BLANK_OUTCOMES:
        required = {"declined":"no", "withdrawn":"withdrawn", "no_access":"not_obtained", "not_visited":"not_obtained"}[status]
        check(consent == required and not any((qc, ec, count, blocked)), "No observations allowed without current permission.")
        return None
    check(consent == "yes", "A visit observation requires affirmative permission.")
    if status == "qc_failed":
        check(qc == "fail" and not any((ec, count, blocked)), "QC failure is not a measured result.")
        return None
    check(qc == "pass" and re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,8})?", ec), "Need QC pass and measured nonnegative EC (dS/m), not blank.")
    val = float(ec)
    check(math.isfinite(val), "EC must be finite.")
    if count or blocked:
        check(re.fullmatch(r"(?:[1-9]|10)", count) and re.fullmatch(r"(?:[0-9]|10)", blocked) and int(blocked) <= int(count),
              "Optional dripper count must be 1–10, with a measured blocked count from 0 to that count.")
    return val


def lock(observations, receipt):
    data = rows(observations, OBS)
    check(data, "Cannot lock an empty assessor sheet.")
    codes = set()
    for row in data:
        code = row["visit_code"]
        check(re.fullmatch(r"V[A-F0-9]{10}", code) and code not in codes, "Invalid or repeated visit code.")
        codes.add(code)
        measure(row)
    with Path(receipt).open("x", encoding="ascii") as f:
        f.write(digest(observations)+"\n")
    print("Locked this sheet's bytes. Keep an independent dated copy before unblinding.")


def report(directory, observations, receipt):
    keypath = Path(directory) / "coordinator-private" / "key.csv"
    check(digest(keypath) == (keypath.parent / "key.sha256").read_text(encoding="ascii").strip(), "Key changed since preparation.")
    check(digest(observations) == Path(receipt).read_text(encoding="ascii").strip(), "Assessor sheet changed after lock.")
    key, obs = rows(keypath, KEY), rows(observations, OBS)
    groups = defaultdict(dict)
    allowed = {r["visit_code"] for r in key}
    seen = {}
    statuses = Counter()
    for row in obs:
        code = row["visit_code"]
        check(code in allowed and code not in seen, "Unknown or duplicate observation code.")
        seen[code] = measure(row)
        statuses[row["visit_outcome"]] += 1
    statuses["not_returned"] = len(key) - len(seen)
    for r in key:
        groups[r["pair"]][r["arm"]] = seen.get(r["visit_code"])
    diffs = [g["flagged"] - g["comparison"] for g in groups.values()
             if g.get("flagged") is not None and g.get("comparison") is not None]
    print(json.dumps(dict(planned_pairs=len(groups), planned_visits=len(key),
                          attempted_visits=sum(statuses[s] for s in ("measured","declined","no_access","qc_failed","withdrawn")),
                          visit_outcomes={s:statuses[s] for s in sorted(OUTCOMES | {"not_returned"})},
                          complete_pairs=len(diffs), incomplete_pairs=len(groups)-len(diffs),
                          positive=sum(v>0 for v in diffs), zero=sum(v==0 for v in diffs), negative=sum(v<0 for v in diffs),
                          median_flagged_minus_comparison_ds_m=round(statistics.median(diffs),6) if diffs else None),
                     indent=2, allow_nan=False))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("prepare")
    a.add_argument("pairs")
    a.add_argument("new_directory")
    a = sub.add_parser("lock")
    a.add_argument("observations")
    a.add_argument("new_receipt")
    a = sub.add_parser("report")
    a.add_argument("directory")
    a.add_argument("observations")
    a.add_argument("receipt")
    args = p.parse_args()
    os.umask(0o077)
    try:
        if args.cmd == "prepare":
            prepare(args.pairs, args.new_directory)
        elif args.cmd == "lock":
            lock(args.observations, args.new_receipt)
        else:
            report(args.directory, args.observations, args.receipt)
    except (ValueError, OSError, csv.Error) as e:
        p.exit(2, f"Pilot: {e}\n")


if __name__ == "__main__":
    main()
