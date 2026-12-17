"""Verify the Pages preflight locally with disposable, synthetic Git repos."""

import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "pages_preflight.py"
ASSETS = (
    "index.html", "alert.html", "field.html", "method.html", "pitch.html",
    "proof.html", "test.html", "deck.pdf", "assets/icon.svg", "assets/waha.css",
    "assets/waha.js", "data/messages.json", "data/series.json", "data/summary.json",
    "data/test_ui.json", "data/units.geojson", "data/img/change.png",
    "data/img/veg_2017.png", "data/img/veg_2026.png",
    *(f"data/voice/{kind}_{lang}.mp3"
      for kind in ("alert", "recovered") for lang in ("ar", "bn", "en", "hi", "ml", "ps", "ur")),
)


class TestPagesPreflight(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
        self.git("init", "-q")
        self.git("config", "user.name", "Synthetic release check")
        self.git("config", "user.email", "release-test@example.invalid")
        self.git("config", "commit.gpgSign", "false")
        self.write("README.md", "Different from the site root.\n")
        for path in ASSETS:
            self.write(f"site/{path}", f"fixture for {path}\n")
        self.write("site/data/summary.json", '{"years":[2017,2026]}')
        self.git("add", ".")
        self.source = self.commit("reviewed fixture")

    def git(self, *args, input=None, check=True):
        return subprocess.run(
            ["git", *args], cwd=self.repo, env=self.env, check=check,
            input=input, capture_output=True,
        )

    def write(self, path, content):
        file = self.repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding="utf-8")

    def commit(self, message):
        self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD").stdout.decode().strip()

    def tree(self, revision):
        return self.git("rev-parse", revision).stdout.decode().strip()

    def compare_commit(self, source):
        # Create a local Pages preview from the expected site tree. No refs move.
        return self.git("commit-tree", self.tree(source + ":site"), "-m", "synthetic projection").stdout.decode().strip()

    def state(self):
        return (
            self.git("show-ref", "--head").stdout,
            (self.repo / ".git/index").read_bytes(),
            self.git("count-objects", "-v").stdout,
            self.git("status", "--porcelain=v1", "-z").stdout,
            (self.repo / "site/index.html").read_bytes(),
        )

    def run_check(self, source=None, pages=None):
        command = [sys.executable, str(SCRIPT), "--repo", str(self.repo), "--source", self.source if source is None else source]
        if pages is not None:
            command += ["--pages-commit", pages]
        return subprocess.run(command, text=True, encoding="utf-8", capture_output=True, env=self.env)

    def test_pins_source_despite_new_head_and_dirty_tree_without_changes(self):
        preview = self.compare_commit(self.source)
        self.write("site/index.html", "newer source revision")
        self.git("add", "site/index.html")
        self.commit("unreviewed update")
        self.write("site/index.html", "uncommitted local content")
        self.write("site/untracked.html", "never part of this preview")
        self.assertNotEqual(self.tree("HEAD:site"), self.tree(self.source + ":site"))
        before = self.state()
        result = self.run_check(self.source.upper(), preview)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"Local Pages commit matches: {preview}", result.stdout)
        self.assertIn(f"Expected Pages root tree: {self.tree(self.source + ':site')}", result.stdout)
        self.assertIn("Nothing was published.", result.stdout)
        self.assertEqual(self.state(), before)

    def test_exact_tree_matches_subtree_split_if_installed(self):
        split = self.git("subtree", "split", "--prefix=site", self.source, check=False)
        if b"is not a git command" in split.stderr:
            self.skipTest("git-subtree helper not installed")
        self.assertEqual(split.returncode, 0, split.stderr)
        preview = split.stdout.decode().strip().splitlines()[-1]
        self.assertEqual(self.tree(preview + "^{tree}"), self.tree(self.source + ":site"))
        result = self.run_check(pages=preview)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_reports_both_tree_hashes_when_pages_drift(self):
        preview = self.compare_commit(self.source)
        self.write("site/test.html", "changed required file")
        self.git("add", "site/test.html")
        reviewed = self.commit("reviewed later change")
        before = self.state()
        result = self.run_check(reviewed, preview)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("Pages root tree mismatch", result.stderr)
        self.assertIn(self.tree(reviewed + ":site"), result.stderr)
        self.assertIn(self.tree(preview + "^{tree}"), result.stderr)
        self.assertEqual(self.state(), before)

    def test_missing_and_empty_required_files_fail_together(self):
        (self.repo / "site/test.html").unlink()
        self.write("site/data/test_ui.json", "")
        self.git("add", "-A")
        reviewed = self.commit("broken site")
        before = self.state()
        result = self.run_check(reviewed)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("test.html", result.stderr)
        self.assertIn("data/test_ui.json", result.stderr)
        self.assertEqual(self.state(), before)

    def test_requires_time_lapse_frames_declared_by_the_pinned_summary(self):
        self.write("site/data/summary.json", '{"years":[2017,2026,2027]}')
        self.git("add", "site/data/summary.json")
        reviewed = self.commit("new timelapse year without frame")
        result = self.run_check(reviewed)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("Missing or empty time-lapse frames: data/img/veg_2027.png", result.stderr)
        self.assertEqual(self.run_check(self.source).returncode, 0)

    def test_rejects_unusable_year_list(self):
        self.write("site/data/summary.json", '{"years":[2017,"2026"]}')
        self.git("add", "site/data/summary.json")
        reviewed = self.commit("invalid timelapse years")
        result = self.run_check(reviewed)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("integer time-lapse years", result.stderr)

    def test_rejects_ref_names_abbreviations_noncommits_and_unknown_commits(self):
        for sha in ("HEAD", "gh-pages", self.source[:12], self.tree(self.source + ":site"), "0" * 40):
            with self.subTest(source=sha):
                result = self.run_check(sha)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("Pages preflight failed", result.stderr)
        self.assertEqual(self.run_check(pages="gh-pages").returncode, 1)

    def test_sha256_repository_requires_the_complete_object_id(self):
        other = self.repo / "sha256"
        other.mkdir()
        self.repo = other
        if self.git("init", "-q", "--object-format=sha256", check=False).returncode:
            self.skipTest("Git does not support SHA-256 repositories")
        self.git("config", "user.name", "Synthetic release check")
        self.git("config", "user.email", "release-test@example.invalid")
        self.git("config", "commit.gpgSign", "false")
        for path in ASSETS:
            self.write(f"site/{path}", "fixture")
        self.write("site/data/summary.json", '{"years":[2017,2026]}')
        self.git("add", ".")
        pinned = self.commit("SHA-256 fixture")
        self.assertEqual(len(pinned), 64)
        self.assertEqual(self.run_check(pinned).returncode, 0)
        self.assertEqual(self.run_check(pinned[:40]).returncode, 1)

    def test_does_not_follow_replace_refs(self):
        self.write("site/index.html", "replacement site")
        self.git("add", "site/index.html")
        other = self.commit("replacement fixture")
        pinned_tree = self.tree(self.source + ":site")
        self.git("replace", self.source, other)
        self.assertNotEqual(self.tree(self.source + ":site"), pinned_tree)
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"Expected Pages root tree: {pinned_tree}", result.stdout)

    def test_rejects_nonregular_entries_without_touching_them(self):
        link = self.git("hash-object", "-w", "--stdin", input=b"index.html").stdout.decode().strip()
        self.git("update-index", "--add", "--cacheinfo", f"120000,{link},site/link.html")
        reviewed = self.commit("synthetic symlink entry")
        result = self.run_check(reviewed)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("regular files", result.stderr)
        self.assertIn("link.html", result.stderr)
        self.assertIn(b"120000 blob", self.git("ls-tree", reviewed + ":site", "link.html").stdout)

        self.git("update-index", "--force-remove", "site/link.html")
        self.git("update-index", "--add", "--cacheinfo", f"160000,{self.source},site/extra")
        reviewed = self.commit("synthetic submodule entry")
        result = self.run_check(reviewed)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("regular files", result.stderr)
        self.assertIn("extra", result.stderr)


if __name__ == "__main__":
    unittest.main()
