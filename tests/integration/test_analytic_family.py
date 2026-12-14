import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from dynamix.demo import generate
from opt.opt_config import OptConfig
from opt.opt_data import compute_grid_fingerprint, load_statgrid_run


class AnalyticFamily(unittest.TestCase):
    def test_resume_distinguishes_analytic_summaries_and_accepts_legacy(self):
        from opt.opt_state import validate_resume_or_fail

        legacy = {"steps_hash": "steps", "schema_hash": "schema", "sample_true_hash": "truth", "n_steps": 12}
        state = {"grid_run_id": "synthetic", "grid_fingerprint": legacy}
        settings = {"grid_run_id": "synthetic", "config_identity": {}, "slice_info": {}}
        validate_resume_or_fail(state, grid_fingerprint=legacy.copy(), **settings)
        state["grid_fingerprint"] = dict(legacy, analytic_models=["analytic-mode"])
        with self.assertRaisesRegex(RuntimeError, "fingerprint mismatch at analytic_models"):
            validate_resume_or_fail(state, grid_fingerprint=dict(legacy, analytic_models=["analytic-mean"]), **settings)

    def test_forecast_resume_checks_next_draw_model_identity(self):
        from dynamix.entrypoints import orchestrator
        from tests._builders import SyntheticGridSpec, make_synthetic_statgrid, write_statgrid_run_shards
        from tests._util import TempOutputRoot, chdir

        frame = make_synthetic_statgrid(SyntheticGridSpec(n_steps=12))
        with TempOutputRoot() as root, chdir(root):
            cfg = OptConfig()
            write_statgrid_run_shards(frame, cfg.exports_dir / "synthetic-legacy")
            args = ["Orchestrator", "--run-id", "synthetic-legacy", "--train-end-step", "8",
                    "--eval-start-step", "9", "--optimizer", "greedy", "--max-tickets", "1",
                    "--baseline-seeds", "2", "--quiet"]
            with patch.object(sys, "argv", args):
                orchestrator.main()
            different_budget = args.copy()
            different_budget[different_budget.index("--max-tickets") + 1] = "5"
            with patch.object(sys, "argv", different_budget + ["--action", "forecast", "--resume", "latest"]):
                with self.assertRaisesRegex(RuntimeError, "config identity mismatch"):
                    orchestrator.main()
            step = frame.loc[frame.dataset_index == 12].copy()
            step["dataset_index"] = 13
            with patch.object(sys, "argv", args + ["--action", "forecast", "--resume", "latest"]):
                with patch.object(orchestrator, "_build_next_step_candidate_grid_via_stat",
                                  return_value=(step, 13, 12)):
                    orchestrator.main()
                step["model"] = "analytic-mean"
                with patch.object(orchestrator, "_build_next_step_candidate_grid_via_stat",
                                  return_value=(step, 13, 12)):
                    with self.assertRaisesRegex(ValueError, "analytic models differ"):
                        orchestrator.main()

    def test_installed_forecasts_exports_and_resume(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = root / "synthetic-analytic.csv"
        generate(path, 200, 15003)
        checkout = Path(__file__).resolve().parents[2]
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (checkout / "src", checkout))),
                   DYNAMIX_MODELS="analytic", DYNAMIX_DATA_FILE=str(path),
                   DYNAMIX_MODEL_CACHE_DIR=str(root / "cache"))

        def run(*args, expected=0):
            p = subprocess.run([sys.executable, *args], cwd=root, env=env, capture_output=True,
                               encoding="utf-8", errors="replace", timeout=90)
            self.assertEqual(p.returncode, expected, p.stdout + p.stderr)
            return p.stdout + p.stderr

        def export(name, summary, family="analytic"):
            output = root / name
            env.update(DYNAMIX_OUTPUT_DIR=str(output), DYNAMIX_ANALYTIC_SUMMARY=summary, DYNAMIX_MODELS=family)
            run("-m", "dynamix.stat", "--warmup", "198", "--workers", "2")
            directory, = (output / "Reports/Exports/StatGrid").iterdir()
            schema = json.loads((directory / "schema.json").read_text(encoding="utf-8"))
            self.assertEqual(schema["analytic_models"], [f"analytic-{summary}"])
            run("-c", "from dynamix.stat import CandidateGridExporter; "
                "from pathlib import Path; import sys; folder = Path(sys.argv[1]); "
                "CandidateGridExporter(folder.parent, folder.name, 1, dedupe=sys.argv[2] == 'True')",
                str(directory), str(schema["dedupe"]))
            return load_statgrid_run(OptConfig(), str(directory))

        listing = run("-m", "dynamix.entrypoints.run_cli", "--list-models")
        for name in ("analytic-mode", "analytic-mean"):
            self.assertIn(name, listing)
        worker_probe = root / "synthetic_workers.py"
        worker_probe.write_text("""
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
import pandas as pd
from dynamix.candidate_grid import _forecast_single_series

if __name__ == "__main__":
    golden = [1, 13, 25, 38, 50, 1, 12]
    with ProcessPoolExecutor(2, mp_context=get_context("spawn")) as workers:
        for horizon in (1, 3):
            tasks = [(f"TS_{i}", pd.DataFrame({f"TS_{i}": [value]}), horizon)
                     for i, value in enumerate(golden, 1)]
            for (name, forecasts, errors), value in zip(workers.map(_forecast_single_series, tasks), golden):
                assert forecasts == {"analytic-mode": value} and not errors
""", encoding="utf-8")
        env["DYNAMIX_ANALYTIC_SUMMARY"] = "mode"
        run(str(worker_probe))
        grid = export("mode", "mode")
        means = export("mean", "mean")
        run("-c", """
from pathlib import Path
from dynamix.stat import CandidateGridExporter
from dynamix import constants
base = Path("mode/Reports/Exports/StatGrid")
folder, = base.iterdir()
try:
    CandidateGridExporter(base, folder.name, 1)
except ValueError as exc:
    assert "analytic summary conflicts" in str(exc)
else:
    raise AssertionError("mean writer accepted the mode export")
""")
        for data, name, golden in ((grid, "analytic-mode", [1,13,25,38,50,1,12]),
                                   (means, "analytic-mean", [8.5,17,25.5,34,42.5,13/3,26/3])):
            self.assertEqual(set(data.model), {name})
            for _, draw in data.groupby("dataset_index"):
                points = draw.groupby("ts").pred.first()
                np.testing.assert_allclose(points, golden, atol=1e-12, rtol=0)
                self.assertEqual(len(draw), 49)
                np.testing.assert_array_equal(draw.hit, draw.rounded == draw.true)
                np.testing.assert_allclose(draw.abs_err, abs(draw.pred - draw.true))
        mid = means.loc[means.ts == "TS_3"].sort_values("rounding_id")
        self.assertEqual(set(mid.rounded), {25, 26})
        fingerprint = lambda d: compute_grid_fingerprint(d, OptConfig().ts_list)
        self.assertNotEqual(fingerprint(grid), fingerprint(means))
        env["DYNAMIX_ANALYTIC_SUMMARY"] = "mode"
        self.assertIn("Checkpoint model selection", run("-m", "dynamix.stat", "--warmup", "198",
                      "--statgrid-export", "none", "--resume", "199", expected=1))
        # Replace future draws at both evaluated origins with legal, distinct truth.
        changed = pd.read_csv(path)
        changed.iloc[-2:, 1:] = [1, 2, 3, 4, 5, 1, 2]
        changed.to_csv(path, index=False)
        repeated = export("repeat", "mean", "naive-analytic")
        self.assertEqual(set(repeated.model), {"naive-last", "naive-freq", "analytic-mean"})
        repeated = repeated.loc[repeated.model == "analytic-mean"].reset_index(drop=True)
        pd.testing.assert_frame_equal(repeated[["ts", "pred", "rounded"]], means[["ts", "pred", "rounded"]])
        self.assertFalse(repeated.true.equals(means.true))
        cli = run("-m", "dynamix.entrypoints.run_cli", "--target", "TS_3", "--horizon", "3")
        self.assertEqual(sum("25.5" in line and "analytic-mean" in line for line in cli.splitlines()), 3)
        run("-c", """
from dynamix.entrypoints.orchestrator import _build_next_step_candidate_grid_via_stat
from opt.opt_config import OptConfig
g,i,n = _build_next_step_candidate_grid_via_stat(cfg=OptConfig(), forecast_horizon=3)
assert i == n == 200 and len(g) == 147
assert set(g.loc[(g.model == 'analytic-mean') & (g.ts == 'TS_3'), 'pred']) == {25.5}
""")
