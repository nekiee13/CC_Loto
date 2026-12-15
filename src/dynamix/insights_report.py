"""Select an ordinary saved run and explicitly generate its offline Insights report."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
import hashlib
from html import escape
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from plotly.offline import get_plotlyjs

from dynamix import constants, viz
from dynamix.rounding_comparison import ALL_ERAS, ERAS


@dataclass
class SavedRun:
    source: str
    digest: str
    summary: dict
    saved_time: float
    is_grid: bool = False

    @property
    def label(self):
        if self.is_grid:
            return f"StatGrid {self.source} · {self.digest[:12]}"
        return f"{self.summary['opt_run_id']} · {self.source} · {self.digest[:12]}"

    def input_status(self):
        segments = self.summary.get("training_segments")
        notes = []
        if isinstance(segments, list):
            relationships = [s.get("relationship") for s in segments if isinstance(s, dict)]
            if "changed history" in relationships:
                notes.append("Mixed draw data in checkpoint history.")
            if "unknown" in relationships:
                notes.append("Earlier checkpoint input provenance unknown.")
            if relationships and relationships[-1] in {"same file", "added draws", "same parsed history"}:
                notes.append(f"Latest training segment: {relationships[-1]}.")
        return " ".join([*notes, self.grid_input_status()])

    def grid_input_status(self):
        digest = self.summary.get("input_csv_sha256")
        if not isinstance(digest, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", digest):
            return "Input provenance unknown. The summary has no comparable raw CSV SHA-256."
        try:
            with Path(constants.DATA_FILE).open("rb") as stream:
                current = hashlib.file_digest(stream, "sha256").hexdigest()
        except OSError:
            return "Input provenance unknown. The configured draw file is unavailable."
        if current == digest.lower():
            return f"Verified input match. Raw CSV SHA-256 {current}."
        return f"Verified input mismatch. This run used different draw data (SHA-256 {digest})."


def read_run(path: Path) -> SavedRun:
    with path.open("rb") as stream:
        data = stream.read()
        saved_time = os.fstat(stream.fileno()).st_mtime
    summary = json.loads(data)
    if not isinstance(summary, dict) or not isinstance(summary.get("opt_run_id"), str):
        raise ValueError("Missing optimizer run identity.")
    if not summary["opt_run_id"].strip() or not isinstance(summary.get("scoreboard"), dict):
        raise ValueError("Incomplete optimizer summary.")
    if isinstance(summary.get("generated_at"), str):
        try:
            saved_time = datetime.fromisoformat(summary["generated_at"]).timestamp()
        except (OSError, OverflowError, ValueError):
            pass  # Older or damaged timestamps use the summary file's save time.
    return SavedRun(path.name, hashlib.sha256(data).hexdigest(), summary, saved_time)


def discover(reports: Path):
    runs = {}
    problems = []
    # Prefer the historical name when current and history contain identical bytes.
    for path in sorted((reports / "Optimization").glob("summary_*.json"),
                       key=lambda p: (p.name == "summary_current.json", p.name)):
        try:
            run = read_run(path)
        except (ValueError, OSError) as exc:
            problems.append(f"{path.name} is unavailable ({type(exc).__name__}).")
            continue
        runs.setdefault(run.digest, run)
    return runs, problems


def read_grid(reports: Path, name: str):
    from opt.opt_config import OptConfig
    from opt.opt_data import load_statgrid_run
    from opt.opt_permutation import expanded_grid_digest
    from dynamix.coverage_map import grid_evidence

    root = (reports / "Exports" / "StatGrid").resolve()
    directory = (root / name).resolve()
    if (not name or name in {".", ".."} or Path(name).name != name or directory.parent != root
            or not directory.is_dir()):
        raise ValueError("Choose a run directory inside the configured StatGrid folder.")
    plan = {}
    grid = load_statgrid_run(OptConfig(exports_dir=root), name, coverage_plan=plan)
    identity = [name, expanded_grid_digest(grid), plan]
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    summary = grid_evidence(grid, plan)
    if plan:
        summary.update(input_csv_sha256=plan["input_csv_sha256"], training_segments=plan["training_segments"])
    return SavedRun(name, digest, summary, 0, is_grid=True)


@dataclass(frozen=True)
class TimelineSettings:
    window: int = viz.DEFAULT_WINDOW
    position: str = viz.ALL_POSITIONS
    era: str = ALL_ERAS
    verified_star_dates: bool = False

    def __post_init__(self):
        if type(self.window) is not int or self.window < 1:
            raise ValueError("Window must be a positive whole number of events.")
        if self.position not in (viz.ALL_POSITIONS, *viz.POSITIONS):
            raise ValueError("Choose a saved lottery position or all positions.")
        if self.era not in (ALL_ERAS, *ERAS):
            raise ValueError("Choose a supported rounding comparison era.")

    def label(self):
        confirmation = "confirmed" if self.verified_star_dates else "unconfirmed"
        return (f"Timeline window {self.window} events · {self.position}. "
                f"Rounding comparison: {self.position}, {self.era}, star dates {confirmation}.")


def prepare_run(run, settings=TimelineSettings()):
    return viz.prepare({"summary": run.summary, "summary_sha256": run.digest,
                        "window": settings.window, "position": settings.position,
                        "era": settings.era, "verified_star_dates": settings.verified_star_dates})


EMPTY = "No oversight sections are available for this saved run."


def render_html(run, sections, settings=TimelineSettings()):
    body = []
    has_figures = False
    for index, section in enumerate(sections):
        title = f"<h2>{escape(section.title)}</h2>"
        if isinstance(section, viz.Unavailable):
            body.append(f"<section>{title}<p>{escape(section.reason)}</p></section>")
            continue
        # Escape HTML parser delimiters even for Plotly versions that leave them literal.
        try:
            spec = section.figure.to_json().replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
            table = section.display_table().to_html(index=False, border=0, escape=True)
        except (AttributeError, ValueError, TypeError, ArithmeticError):
            body.append(f"<section>{title}<p>Saved values could not be displayed.</p></section>")
            continue
        has_figures = True
        body.append(f"""<section>{title}<p>{escape(section.evidence)}</p><div class="pair">
<div id="plot-{index}" class="plot"></div><div class="values">{table}</div></div>
<script>(function(){{const f={spec};Plotly.newPlot("plot-{index}",f.data,f.layout,
{{responsive:true,displaylogo:false}});}})();</script></section>""")
    library = f"<script>{get_plotlyjs()}</script>" if has_figures else ""
    content = "".join(body) or f"<p>{EMPTY}</p>"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Run insights</title><style>
body{{font:1rem system-ui,sans-serif;margin:2vw;color:#182538}}section{{margin:2rem 0}}
.pair{{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:1rem}}
.values{{overflow:auto;max-height:32rem}}th,td{{padding:.35rem .65rem;text-align:right}}
th{{background:#e8eef4;position:sticky;top:0}}p{{overflow-wrap:anywhere}}
@media(max-width:760px){{.pair{{grid-template-columns:minmax(0,1fr)}}}}
</style>{library}</head><body><h1>Run insights</h1><p>{escape(run.label)}</p>
<p>{'StatGrid evidence' if run.is_grid else 'Summary'} SHA-256 {run.digest}</p>
<p>{escape(settings.label())}</p><p>{escape(run.input_status())}</p>{content}</body></html>"""


def write_report(run, sections, reports: Path, settings=TimelineSettings()):
    directory = reports / "Insights"
    directory.mkdir(parents=True, exist_ok=True)
    suffix = "" if settings == TimelineSettings() else f"-w{settings.window}-{settings.position.replace(' ', '-')}"
    if settings.era != ALL_ERAS:
        suffix += "-" + settings.era.replace(" ", "-")
    if settings.verified_star_dates:
        suffix += "-verified-stars"
    target = directory / f"{'grid' if run.is_grid else 'run'}-{run.digest}{suffix}.html"
    html = render_html(run, sections, settings)
    with NamedTemporaryFile(dir=directory, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        temporary.write_text(html, encoding="utf-8")
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("summary", nargs="?", type=Path, help="ordinary optimizer summary JSON")
    sources.add_argument("--grid", help="run name under the configured Reports/Exports/StatGrid")
    parser.add_argument("--window", type=int, default=viz.DEFAULT_WINDOW, help="trailing events (default 50)")
    parser.add_argument("--position", choices=viz.POSITIONS, help="show one position (default all)")
    parser.add_argument("--era", choices=(ALL_ERAS, *ERAS), default=ALL_ERAS, help="rounding comparison date filter")
    parser.add_argument("--verified-star-dates", action="store_true", help="confirm this run's saved draw dates")
    args = parser.parse_args()
    try:
        settings = TimelineSettings(args.window, args.position or viz.ALL_POSITIONS, args.era, args.verified_star_dates)
        reports = Path(constants.OUTPUT_REPORTS_DIR)
        run = read_run(args.summary) if args.summary is not None else read_grid(reports, args.grid)
        print(write_report(run, prepare_run(run, settings), reports, settings))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Report unavailable ({type(exc).__name__}): {exc}\n")


if __name__ == "__main__":
    main()
