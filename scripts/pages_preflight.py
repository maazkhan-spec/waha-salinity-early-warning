"""Read-only preflight for the WAHA GitHub Pages tree."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys


REQUIRED = (
    "index.html", "alert.html", "field.html", "method.html", "pitch.html",
    "proof.html", "test.html", "deck.pdf", "assets/icon.svg", "assets/waha.css",
    "assets/waha.js", "data/messages.json", "data/series.json", "data/summary.json",
    "data/test_ui.json", "data/units.geojson", "data/img/change.png",
    *(f"data/voice/{kind}_{lang}.mp3"
      for kind in ("alert", "recovered") for lang in ("ar", "bn", "en", "hi", "ml", "ps", "ur")),
)
FULL_OID = re.compile(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})")


class PreflightError(Exception):
    pass


def read_git(repo, *args):
    # Keep pinned IDs literal, avoid optional locks, and deny all remote
    # transports even if a partial clone would normally try to fetch a blob.
    env = {
        **os.environ,
        "GIT_NO_REPLACE_OBJECTS": "1",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_NO_LAZY_FETCH": "1",
        "GIT_ALLOW_PROTOCOL": "",
    }
    try:
        result = subprocess.run(
            ["git", *args], cwd=repo, env=env,
            capture_output=True, check=False,
        )
    except OSError as error:
        raise PreflightError(str(error)) from error
    if result.returncode:
        raise PreflightError(
            result.stderr.decode("utf-8", errors="replace").strip()
            or f"git {args[0]} failed (exit {result.returncode})"
        )
    return result.stdout


def pinned_commit(repo, raw, label):
    if not FULL_OID.fullmatch(raw):
        raise PreflightError(f"{label} must be a full commit SHA, not a branch, tag or abbreviation.")
    sha = raw.lower()
    resolved = read_git(repo, "rev-parse", "--verify", f"{sha}^{{commit}}").decode().strip()
    if resolved != sha:
        raise PreflightError(f"{label} must be the full ID of the commit object: {sha}")
    return sha


def validate_tree(repo, tree):
    listing = read_git(repo, "ls-tree", "-r", "-l", "-z", tree)
    entries = {}
    for item in listing.split(b"\0"):
        if not item:
            continue
        header, path = item.split(b"\t", 1)
        mode, kind, _, size = header.split()
        if kind != b"blob" or mode not in {b"100644", b"100755"}:
            raise PreflightError(f"Only regular files belong in the Pages tree: {os.fsdecode(path)!r}")
        if not size.isdigit():
            raise PreflightError(f"File object unavailable locally: {os.fsdecode(path)!r}")
        entries[path] = int(size)

    missing = [path for path in REQUIRED if entries.get(path.encode(), 0) == 0]
    if missing:
        raise PreflightError("Missing or empty Pages assets: " + ", ".join(missing))

    # Validate the frame list from the pinned summary, not the working tree or
    # a hard-coded year range. This is the list used by the dashboard player.
    if entries[b"data/summary.json"] > 1_000_000:
        raise PreflightError("The Pages summary is unexpectedly large.")
    try:
        summary = json.loads(read_git(repo, "cat-file", "blob", f"{tree}:data/summary.json"))
    except ValueError as error:
        raise PreflightError("The Pages summary is not valid JSON.") from error
    years = summary.get("years") if isinstance(summary, dict) else None
    if (not isinstance(years, list) or any(type(year) is not int or not 1000 <= year <= 9999 for year in years)
            or len(set(years)) < 2):
        raise PreflightError("The Pages summary must list at least two distinct integer time-lapse years.")
    frames = [f"data/img/veg_{year}.png" for year in sorted(set(years))]
    missing_frames = [path for path in frames if entries.get(path.encode(), 0) == 0]
    if missing_frames:
        raise PreflightError("Missing or empty time-lapse frames: " + ", ".join(missing_frames))
    return len(entries)


def preflight(repo, raw_source, raw_pages=None):
    source = pinned_commit(repo, raw_source, "Source")
    tree = read_git(repo, "rev-parse", "--verify", f"{source}:site").decode().strip()
    if read_git(repo, "cat-file", "-t", tree).strip() != b"tree":
        raise PreflightError(f"Source commit has a site entry that is not a directory: {source}")
    files = validate_tree(repo, tree)
    lines = [f"Source commit: {source}", f"Expected Pages root tree: {tree}", f"Regular files: {files}"]
    if raw_pages is not None:
        pages = pinned_commit(repo, raw_pages, "Pages preview")
        preview_tree = read_git(repo, "rev-parse", "--verify", f"{pages}^{{tree}}").decode().strip()
        if preview_tree != tree:
            raise PreflightError(
                f"Pages root tree mismatch for {pages}: expected {tree}, found {preview_tree}."
            )
        lines.append(f"Local Pages commit matches: {pages}")
    else:
        lines.append("No Pages commit compared.")
    lines.append("Read-only preflight passed. Nothing was published.")
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, metavar="SHA", help="full source commit SHA already available locally")
    parser.add_argument("--pages-commit", metavar="SHA", help="compare a locally available Pages commit without fetching")
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="repository directory (default: current directory)")
    args = parser.parse_args(argv)
    try:
        lines = preflight(args.repo, args.source, args.pages_commit)
    except PreflightError as error:
        print(f"Pages preflight failed: {error}", file=sys.stderr)
        return 1
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
