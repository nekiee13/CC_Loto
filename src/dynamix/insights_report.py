"""Generate a self-contained Insights report from a saved run or draw CSV."""
from __future__ import annotations

import argparse
from dataclasses import dataclass, replace
from datetime import datetime
import hashlib
from html import escape
from io import BytesIO
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from plotly.offline import get_plotlyjs

from dynamix import constants, viz
from dynamix.rounding_comparison import ALL_ERAS, ERAS
from dynamix.webapp.optimize_results import PermutationEvidence, read_permutation

STAR_TEN_START = "2014-10-10"


@dataclass
class SavedRun:
    source: str
    digest: str
    summary: dict
    saved_time: float
    is_grid: bool = False
    permutation: PermutationEvidence | None = None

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

    def control_provenance(self):
        if self.permutation and self.permutation.digest:
            return f"Permutation control {self.permutation.source} · SHA-256 {self.permutation.digest}"
        return ""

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


@dataclass(frozen=True)
class DrawHistory:
    source: str
    digest: str
    evidence: dict
    verified_star_dates: bool

    @property
    def label(self):
        return f"Draw CSV {self.source}"

    def input_status(self):
        return (f"{self.evidence['draws']} draws · {self.evidence['first_date']} "
                f"through {self.evidence['last_date']}")


def read_draw_history(path: Path, data: bytes, *, verified_star_dates=False):
    """Keep the original CSV identity while limiting stars to supported eras."""
    import pandas as pd
    from dynamix.data_utils import read_draw_csv
    from dynamix.fairness import STAR_CHANGE, analyze

    try:
        result = analyze(data, path.name, verified_star_dates=verified_star_dates)
        positions = [r for r in result["tests"] if r["kind"] == "position"]
        if result["first_date"] < STAR_TEN_START:
            raw = read_draw_csv(BytesIO(data))
            dates = pd.to_datetime(raw[constants.DATE_COL], format=constants.DATE_FORMAT)
            older = dates < STAR_TEN_START
            earlier = raw.loc[~older & (dates < STAR_CHANGE)]
            supported_rows = []
            if verified_star_dates and not earlier.empty:
                supported = earlier.to_csv(index=False, sep=constants.CSV_SEPARATOR).encode(constants.CSV_ENCODING)
                split = analyze(supported, path.name, verified_star_dates=True)
                supported_rows = [r for r in split["tests"] if r["kind"] == "position" and r["era"] == "2/10"]
            if not supported_rows:
                reason = ("No draws in the supported 2/10 era." if verified_star_dates
                          else "Confirm the draw dates to include star odds.")
                supported_rows = [{"era": "2/10", "observed": None, "conclusion": reason}]
            count = int(older.sum())
            unsupported = {"era": "Before 2014-10-10", "observed": None,
                           "conclusion": f"The earlier 2/8 star rules applied to {count} "
                                         f"{'draw' if count == 1 else 'draws'}."}
            positions = ([r for r in positions if r["era"] == "all"] + [unsupported] + supported_rows
                         + [r for r in positions if r["era"] == "2/12"])
    except (ValueError, KeyError) as exc:
        raise ValueError("Check the draw CSV format, dates and sorted ball columns.") from exc
    evidence = {k: result[k] for k in ("draws", "first_date", "last_date")}
    evidence["positions"] = positions
    return DrawHistory(path.name, result["sha256"], evidence, verified_star_dates)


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


def attach_permutation(run: SavedRun, directory: Path) -> SavedRun:
    return replace(run, permutation=read_permutation(directory, run.summary, run.summary["scoreboard"]))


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
    if isinstance(run, DrawHistory):
        return viz.position_distributions(run.evidence)
    return viz.prepare({"summary": run.summary, "summary_sha256": run.digest,
                        "window": settings.window, "position": settings.position,
                        "era": settings.era, "verified_star_dates": settings.verified_star_dates,
                        "permutation": run.permutation})


EMPTY = "No oversight sections are available for this saved run."


def render_html(run, sections, settings=TimelineSettings()):
    body = []
    has_figures = False
    for index, section in enumerate(sections):
        heading = escape(section.title)
        if isinstance(section, viz.Section) and section.guide:
            heading = f'<a href="{escape(section.guide, quote=True)}">{heading}</a>'
        title = f"<h2>{heading}</h2>"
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
    if isinstance(run, DrawHistory):
        title = "Your numbers against the exact odds"
        source = "Draw CSV"
        setting = f"Star dates {'confirmed' if run.verified_star_dates else 'unconfirmed'}"
        control = ""
    else:
        title = "Run insights"
        source = "StatGrid evidence" if run.is_grid else "Summary"
        setting = settings.label()
        provenance = run.control_provenance()
        control = f"<p>{escape(provenance)}</p>" if provenance else ""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title><style>
body{{font:1rem system-ui,sans-serif;margin:2vw;color:#182538}}section{{margin:2rem 0}}
.pair{{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:1rem}}
.values{{overflow:auto;max-height:32rem}}th,td{{padding:.35rem .65rem;text-align:right}}
th{{background:#e8eef4;position:sticky;top:0}}p{{overflow-wrap:anywhere}}
@media(max-width:760px){{.pair{{grid-template-columns:minmax(0,1fr)}}}}
</style>{library}</head><body><h1>{title}</h1><p>{escape(run.label)}</p>
<p>{source} SHA-256 {run.digest}</p>
<p>{escape(setting)}</p><p>{escape(run.input_status())}</p>{control}{content}</body></html>"""


def write_report(run, sections, reports: Path, settings=TimelineSettings()):
    directory = reports / "Insights"
    directory.mkdir(parents=True, exist_ok=True)
    if isinstance(run, DrawHistory):
        source_id = hashlib.sha256(run.source.encode("utf-8")).hexdigest()
        suffix = "-verified-stars" if run.verified_star_dates else ""
        target = directory / f"draws-{run.digest}-{source_id}{suffix}.html"
    else:
        suffix = "" if settings == TimelineSettings() else f"-w{settings.window}-{settings.position.replace(' ', '-')}"
        if settings.era != ALL_ERAS:
            suffix += "-" + settings.era.replace(" ", "-")
        if settings.verified_star_dates:
            suffix += "-verified-stars"
        identity = run.digest
        if run.permutation and run.permutation.digest:
            identity = hashlib.sha256(f"{run.digest}:{run.permutation.digest}".encode()).hexdigest()
        target = directory / f"{'grid' if run.is_grid else 'run'}-{identity}{suffix}.html"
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
    sources.add_argument("--draw-csv", type=Path, help="draw history for comparison against exact odds")
    parser.add_argument("--window", type=int, default=viz.DEFAULT_WINDOW, help="trailing events (default 50)")
    parser.add_argument("--position", choices=viz.POSITIONS, help="show one position (default all)")
    parser.add_argument("--era", choices=(ALL_ERAS, *ERAS), default=ALL_ERAS, help="rounding comparison date filter")
    parser.add_argument("--verified-star-dates", action="store_true", help="confirm the source draw dates")
    args = parser.parse_args()
    try:
        settings = TimelineSettings(args.window, args.position or viz.ALL_POSITIONS, args.era, args.verified_star_dates)
        reports = Path(constants.OUTPUT_REPORTS_DIR)
        if args.draw_csv is not None:
            run = read_draw_history(args.draw_csv, args.draw_csv.read_bytes(), verified_star_dates=args.verified_star_dates)
        else:
            run = (attach_permutation(read_run(args.summary), args.summary.parent) if args.summary is not None
                   else read_grid(reports, args.grid))
        print(write_report(run, prepare_run(run, settings), reports, settings))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Report unavailable ({type(exc).__name__}): {exc}\n")


if __name__ == "__main__":
    main()
