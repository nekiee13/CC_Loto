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


@dataclass
class SavedRun:
    source: str
    digest: str
    summary: dict
    saved_time: float

    @property
    def label(self):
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


def prepare_run(run):
    return viz.prepare({"summary": run.summary, "summary_sha256": run.digest})


EMPTY = "No oversight sections are available for this saved run."


def render_html(run, sections):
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
<p>Summary SHA-256 {run.digest}</p><p>{escape(run.input_status())}</p>{content}</body></html>"""


def write_report(run, sections, reports: Path):
    directory = reports / "Insights"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"run-{run.digest}.html"
    html = render_html(run, sections)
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
    parser.add_argument("summary", type=Path, help="ordinary optimizer summary JSON")
    args = parser.parse_args()
    try:
        run = read_run(args.summary)
        print(write_report(run, prepare_run(run), Path(constants.OUTPUT_REPORTS_DIR)))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Report unavailable ({type(exc).__name__}): {exc}\n")


if __name__ == "__main__":
    main()
