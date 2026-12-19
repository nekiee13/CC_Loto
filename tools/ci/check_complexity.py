"""Enforce the U17 complexity inventory and ceiling on Git-tracked Python."""

import ast
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tokenize
import tomllib


RUFF_SCAN = (
    "ruff", "check", "--isolated", "--no-cache", "--ignore-noqa", "--select", "C901",
    "--config", "lint.mccabe.max-complexity = 0", "--output-format", "json", "--",
)
C901_MESSAGE = re.compile(r"`([^`]+)` is too complex \(([1-9][0-9]*) > 0\)")


def tracked_python(root):
    result = subprocess.run(
        ["git", "ls-files", "-z", "--", "*.py", "*.pyi"],
        cwd=root, capture_output=True, check=True,
    )
    paths = sorted({os.fsdecode(path) for path in result.stdout.split(b"\0") if path})
    if not paths or result.stderr:
        raise ValueError(f"Git did not provide a clean Python path list: {os.fsdecode(result.stderr).strip()}")
    for path in paths:
        if not (root / path).is_file():
            raise ValueError(f"tracked Python source is missing or is not a file: {path}")
    return paths


def definitions(node, prefix=""):
    """Yield qualified names and declaration lines, including conditional definitions."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        name = prefix + node.name
        yield name, node.lineno
        prefix = name + ".<locals>."
    elif isinstance(node, ast.ClassDef):
        prefix += node.name + "."
    for child in ast.iter_child_nodes(node):
        yield from definitions(child, prefix)


def protected_locations(root, caps, tracked):
    protected = {}
    for path, functions in caps.items():
        if path not in tracked:
            raise ValueError(f"stale inventory path: {path} is not a present tracked Python file")
        with tokenize.open(root / path) as source:
            locations = list(definitions(ast.parse(source.read(), filename=path)))
        for name, cap in functions.items():
            if type(cap) is not int or cap < 1:
                raise ValueError(f"invalid cap: {path}::{name}")
            lines = [line for qualified_name, line in locations if qualified_name == name]
            if len(lines) != 1:
                raise ValueError(f"stale or ambiguous inventory entry: {path}::{name} has {len(lines)} definitions")
            protected[path, lines[0], name.rsplit(".", 1)[-1]] = (name, cap)
    return protected


def scan(root, paths):
    # Bound the command line for local Windows runs as well as CI.
    for start in range(0, len(paths), 64):
        result = subprocess.run(
            [*RUFF_SCAN, *paths[start:start + 64]], cwd=root, capture_output=True,
            encoding="utf-8", check=False,
        )
        if result.returncode not in (0, 1) or result.stderr:
            raise ValueError(f"Ruff scan failed (exit {result.returncode}): {result.stderr.strip()}")
        diagnostics = json.loads(result.stdout)
        if not isinstance(diagnostics, list) or result.returncode != int(bool(diagnostics)):
            raise ValueError("Ruff scan produced inconsistent status and diagnostics")
        yield from diagnostics


def check(root):
    with (root / "pyproject.toml").open("rb") as config:
        policy = tomllib.load(config)["tool"]["dynamix"]["complexity"]
    ceiling = policy["ceiling"]
    if type(ceiling) is not int or ceiling < 1:
        raise ValueError("the complexity ceiling must be a positive integer")
    paths = tracked_python(root)
    tracked = set(paths)
    protected = protected_locations(root, policy["caps"], tracked)
    seen = set()
    violations = []
    for item in scan(root, paths):
        match = C901_MESSAGE.fullmatch(item["message"])
        if item["code"] != "C901" or match is None:
            raise ValueError(f"unexpected Ruff diagnostic: {item['code']} {item['message']}")
        path = Path(item["filename"]).relative_to(root).as_posix()
        line = item["location"]["row"]
        if path not in tracked or type(line) is not int or line < 1:
            raise ValueError(f"unexpected Ruff diagnostic location: {path}:{line}")
        name, raw_score = match.groups()
        score = int(raw_score)
        key = (path, line, name)
        if key in seen:
            raise ValueError(f"duplicate Ruff diagnostic: {path}:{line} {name}")
        seen.add(key)
        if key in protected:
            qualified_name, cap = protected[key]
            if score != cap:
                action = "reduce the score" if score > cap else "lower the cap to the measured score"
                violations.append(
                    f"{path}:{line}: C901 {qualified_name} scored {score}, recorded cap {cap}; {action}"
                )
        elif score > ceiling:
            violations.append(f"{path}:{line}: C901 {name} scored {score}, ceiling {ceiling}")
    missing = protected.keys() - seen
    for key in sorted(missing):
        path, line, _ = key
        violations.append(f"{path}:{line}: missing Ruff score for {protected[key][0]}")
    if violations:
        print(*violations, sep="\n", file=sys.stderr)
        return 1
    print(f"Complexity check passed: {len(paths)} tracked Python paths, {len(seen)} scores, ceiling {ceiling}.")
    return 0


def main(root):
    try:
        return check(root)
    except (OSError, ValueError, SyntaxError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as error:
        print(f"Complexity check failed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main(Path(__file__).resolve().parents[2]))
