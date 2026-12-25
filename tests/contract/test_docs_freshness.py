"""Exercise the advisory documentation check in disposable Git histories."""

from datetime import date, datetime, timedelta, timezone
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from tools.ci import check_docs_freshness as freshness


CHECKER = Path(freshness.__file__).resolve()
REVIEW = "2026-06-29"
SOURCE_DAY = "2026-06-30"
CHANGED = "2026-06-30T00:01:00Z"


@unittest.skipUnless(shutil.which("git"), "Requires Git to create fixture history")
class TestDocumentationFreshness(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="dynamix-doc-freshness-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "repo"
        self.root.mkdir()
        self.git("init", "-q", "--initial-branch=main")
        self.git("config", "user.name", "Synthetic Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "core.autocrlf", "false")
        self.write("src/example.py", "value = 0\n")
        self.write("docs/architecture.md", "# Synthetic architecture\n")
        self.write("docs/SRS.md", "# Synthetic requirements\n")
        self.write_register()
        self.commit("baseline", "2026-06-28T10:00:00Z")

    def git(self, *args, committed=CHANGED):
        return subprocess.check_output(
            ["git", "-C", str(self.root), *args],
            env=dict(os.environ, GIT_AUTHOR_DATE="2026-06-27T00:00:00Z", GIT_COMMITTER_DATE=committed),
            stderr=subprocess.PIPE, timeout=30,
        )

    def write(self, name, text):
        destination = self.root / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(text, encoding="utf-8", newline="\n")

    def write_register(self, architecture=REVIEW, requirements=REVIEW):
        rows = [
            f"| `{name}` | {value} | Synthetic review |\n"
            for name, value in (("architecture.md", architecture), ("SRS.md", requirements))
            if value is not None
        ]
        self.write(
            "docs/INDEX.md",
            "# Documentation index\n\n"
            "### Substantive reviews\n\n"
            "| Document | Substantive review (UTC) | Basis |\n"
            "| --- | --- | --- |\n"
            + "".join(rows)
            + "\n## Other documents\n\n"
            "| `architecture.md` | 2030-01-01 | Unrelated table |\n",
        )

    def commit(self, label, committed=CHANGED):
        self.git("add", "-A")
        self.git("commit", "-qm", label, committed=committed)

    def change_source(self, number, committed=CHANGED):
        self.write("src/example.py", f"value = {number}\n")
        self.commit(f"source change {number}", committed)

    def run_checker(self, cwd=None):
        result = subprocess.run(
            [sys.executable, str(CHECKER)], cwd=cwd or self.root,
            capture_output=True, encoding="utf-8", timeout=30, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return result.stdout

    def test_tenth_commit_posts_notices_and_each_review_clears_its_document(self):
        self.assertEqual(self.run_checker(), "")
        # Local June 30 is still the review day in UTC, so it is excluded.
        self.change_source(-1, "2026-06-30T01:00:00+02:00")
        for number in range(1, 10):
            self.change_source(number)
        self.assertEqual(self.run_checker(), "")
        self.write("opt/ignored.py", "excluded_from_src = True\n")
        self.write("README.md", "Irrelevant document.\n")
        self.commit("irrelevant paths")
        self.assertEqual(self.run_checker(), "")

        self.write("src/example.py", "value = 10\n")
        self.write("src/other.py", "other = 10\n")
        self.commit("tenth change affects two files")
        stale = self.run_checker()
        for filename in freshness.DOCUMENTS:
            with self.subTest(filename=filename):
                self.assertIn(f"::notice file=docs/{filename},title=Documentation freshness::", stale)
                self.assertIn(f"docs/{filename} has 10 qualifying source commits", stale)
        self.assertIn("update its substantive review date in docs/INDEX.md", stale)

        self.write("docs/architecture.md", "# Architecture reviewed against both modules\n")
        self.write_register(architecture=SOURCE_DAY)
        self.commit("record substantive architecture review")
        only_srs = self.run_checker()
        self.assertIn("docs/SRS.md has 10 qualifying source commits", only_srs)
        self.assertNotIn("docs/architecture.md", only_srs)

        self.write("docs/SRS.md", "# Requirements reviewed against both modules\n")
        self.write_register(requirements=SOURCE_DAY)
        self.commit("record substantive SRS review with the older architecture fixture date")
        only_architecture = self.run_checker()
        self.assertIn("docs/architecture.md has 10 qualifying source commits", only_architecture)
        self.assertNotIn("docs/SRS.md", only_architecture)

    def test_missing_invalid_and_future_dates_are_independent_diagnostics(self):
        future = (datetime.now(timezone.utc).date() + timedelta(days=7)).isoformat()
        for value, diagnosis in (
            (None, "not established"),
            ("Not established", "not established"),
            ("2026-6-29", "YYYY-MM-DD"),
            ("2026-02-31", "not a valid calendar date"),
            (future, "in the future"),
        ):
            with self.subTest(value=value):
                self.write_register(architecture=value)
                output = self.run_checker()
                self.assertIn("::warning file=docs/INDEX.md", output)
                self.assertIn("Cannot assess docs/architecture.md", output)
                self.assertIn(diagnosis, output)
                self.assertNotIn("docs/SRS.md", output)

    def test_shallow_history_and_git_failure_are_visible_and_advisory(self):
        shallow = self.root.parent / "shallow"
        self.git("clone", "-q", "--depth=1", "--no-local", self.root.as_uri(), str(shallow))
        diagnostic = self.run_checker(shallow)
        self.assertIn("shallow checkout", diagnostic)
        self.assertIn("Fetch full history", diagnostic)
        directory = self.root.parent / "outside-git"
        directory.mkdir()
        self.assertIn("Could not assess documentation freshness", self.run_checker(directory))

    def test_whitespace_and_in_scope_renames_do_not_count(self):
        old = self.root / "src/example.py"
        self.write("src/example.py", "value    =    0\n\n")
        self.commit("whitespace and blank lines")
        renamed = self.root / "src/renamed.py"
        old.rename(renamed)
        self.commit("exact rename within src")
        renamed.rename(old)
        self.write("src/example.py", "value=0\n")
        self.commit("rename with only whitespace edits")
        self.write("src/blank.py", " \n\t\n")
        self.commit("blank file")
        (self.root / "src/blank.py").unlink()
        self.commit("remove blank file")
        self.assertEqual(list(freshness._change_dates(self.root, date.fromisoformat(REVIEW))), [])

    def test_src_boundary_comments_additions_and_deletions_count(self):
        source = self.root / "src/example.py"
        outside = self.root / "example.py"
        source.rename(outside)
        self.commit("remove production module by moving")
        outside.rename(source)
        self.commit("add production module by moving")
        self.write("src/example.py", "value = 0\n# non-whitespace comment\n")
        self.commit("comment")
        self.write("src/second.py", "second = True\n")
        self.commit("addition")
        (self.root / "src/second.py").unlink()
        self.commit("deletion")
        source.rename(self.root / "src/renamed.py")
        self.write("src/renamed.py", "value = 27\n")
        self.commit("rename with substantive edit")
        self.assertEqual(list(freshness._change_dates(self.root, date.fromisoformat(REVIEW))),
                         [date.fromisoformat(SOURCE_DAY)] * 6)

    def test_merge_counts_only_the_first_parent_delta(self):
        self.git("switch", "-qc", "topic")
        self.change_source(1)
        self.change_source(2)
        self.git("switch", "-q", "main")
        self.write("README.md", "Another irrelevant change.\n")
        self.commit("main line")
        self.git("merge", "--no-ff", "-qm", "merge two source changes", "topic")
        self.assertEqual(list(freshness._change_dates(self.root, date.fromisoformat(REVIEW))),
                         [date.fromisoformat(SOURCE_DAY)])
