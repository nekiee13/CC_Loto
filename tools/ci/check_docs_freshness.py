"""Emit advisory CI annotations for architecture and SRS review dates."""

from collections import Counter
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path
import re
import subprocess


THRESHOLD = 10
DOCUMENTS = ("architecture.md", "SRS.md")
REGISTER = "docs/INDEX.md"
REVIEW_HEADING = "### Substantive reviews\n"
REVIEW_ROW = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*([^|]*)\|", re.MULTILINE)


def _git(root, *args):
    return subprocess.check_output(
        ["git", "-C", str(root), *args], stderr=subprocess.PIPE, timeout=30
    )


def _review_values(markdown):
    section = markdown.partition(REVIEW_HEADING)[2]
    section = re.split(r"^#{1,6} ", section, maxsplit=1, flags=re.MULTILINE)[0]
    rows = {name: [] for name in DOCUMENTS}
    for name, value in REVIEW_ROW.findall(section):
        if name in rows:
            rows[name].append(value.strip())
    return rows


def _review_date(values, today):
    if not values or values == [""] or values == ["Not established"]:
        raise ValueError("the substantive review date is not established")
    if len(values) != 1 or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", values[0]):
        raise ValueError("expected one substantive review date in YYYY-MM-DD format")
    try:
        reviewed = date.fromisoformat(values[0])
    except ValueError as exc:
        raise ValueError("the substantive review date is not a valid calendar date") from exc
    if reviewed > today:
        raise ValueError("the substantive review date is in the future")
    return reviewed


def _production_python(path):
    return path.startswith(b"src/") and path.endswith(b".py")


@lru_cache(maxsize=256)
def _normalized_source(root, oid):
    content = _git(root, "cat-file", "blob", oid.decode("ascii"))
    return tuple(value for line in content.splitlines() if (value := b"".join(line.split())))


def _substantive_change(root, commit, parent):
    # Detect exact renames before filtering paths, so crossing the scope boundary
    # is visible even when the file's contents are unchanged.
    endpoints = (parent, commit) if parent else ("--root", commit)
    raw = _git(
        root, "diff-tree", "-r", "--raw", "-z", "--no-abbrev", "--no-commit-id",
        "--find-renames=100%", *endpoints,
    )
    fields = iter(raw.split(b"\0"))
    added, removed = Counter(), Counter()
    for item in fields:
        if not item:
            break
        _, _, before, after, status = item.split()
        path = next(fields)
        if status == b"R100":
            destination = next(fields)
            if _production_python(path) != _production_python(destination):
                return True
            continue
        if not _production_python(path) or before == after:
            continue
        if status == b"A":
            if source := _normalized_source(root, after):
                added[source] += 1
        elif status == b"D":
            if source := _normalized_source(root, before):
                removed[source] += 1
        elif _normalized_source(root, before) != _normalized_source(root, after):
            return True
    # Similarity heuristics can represent a short whitespace-only rename as a
    # deletion and addition. Equal normalized in-scope content cancels out.
    return added != removed


def _change_dates(root, since):
    log = _git(root, "log", "--first-parent", "--format=%H%x09%ct%x09%P", "HEAD")
    for line in log.decode("ascii").splitlines():
        commit, timestamp, parents = line.split("\t")
        committed = datetime.fromtimestamp(int(timestamp), tz=timezone.utc).date()
        # Walk the whole first-parent history. Committer dates need not be monotonic.
        if committed > since and _substantive_change(root, commit, parents.partition(" ")[0]):
            yield committed


def _warning(message):
    print(f"::warning file={REGISTER},title=Documentation freshness::{message}")


def check(root, today):
    if _git(root, "rev-parse", "--is-shallow-repository").strip() == b"true":
        _warning("Cannot assess docs/architecture.md or docs/SRS.md in a shallow checkout. Fetch full history.")
        return

    values = _review_values((root / REGISTER).read_text(encoding="utf-8"))
    dates = {}
    for name in DOCUMENTS:
        try:
            dates[name] = _review_date(values[name], today)
        except ValueError as exc:
            _warning(f"Cannot assess docs/{name}: {exc}. Record its date after reviewing the document.")
    if not dates:
        return

    changes = list(_change_dates(root, min(dates.values())))
    for name, reviewed in dates.items():
        count = sum(committed > reviewed for committed in changes)
        if count >= THRESHOLD:
            print(
                f"::notice file=docs/{name},title=Documentation freshness::"
                f"docs/{name} has {count} qualifying source commits after {reviewed} UTC "
                f"(threshold {THRESHOLD}). Review the document against the current source, "
                f"then update its substantive review date in {REGISTER}."
            )


def main():
    try:
        check(Path.cwd(), datetime.now(timezone.utc).date())
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        _warning(f"Could not assess documentation freshness ({type(exc).__name__}). Check the register and Git history.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
