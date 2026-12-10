import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from dynamix import constants
from dynamix.webapp import runner


class WalkForwardPage(unittest.TestCase):
    def setUp(self):
        try:
            from streamlit.testing.v1 import AppTest
            from streamlit.runtime.memory_media_file_storage import MemoryMediaFileStorage
        except ModuleNotFoundError as e:
            if e.name == "streamlit":
                self.skipTest("Streamlit GUI extra absent")
            raise
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        reports = self.root / "Output" / "Reports"
        self.enterContext(patch.object(constants, "OUTPUT_REPORTS_DIR", reports))
        self.enterContext(patch.object(constants, "DATA_FILE", self.root / "synthetic.csv"))
        self.opt = reports / "Optimization"
        self.opt.mkdir(parents=True)
        self.storage = MemoryMediaFileStorage("/mock/media")
        self.enterContext(patch("streamlit.testing.v1.app_test.MemoryMediaFileStorage",
                                return_value=self.storage))
        self.app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "src/dynamix/webapp/app.py"),
                                     default_timeout=60)

    def check_chart(self, report_path):
        self.app.run()
        self.app.sidebar.radio[0].set_value("4. Optimize").run()
        self.assertFalse(self.app.exception)
        charts = self.app.get("vega_lite_chart") or self.app.get("arrow_vega_lite_chart")
        chart, = [c for c in charts if json.loads(c.proto.spec).get("encoding", {}).get("x", {}).get("field") == "fold"]
        encoding = json.loads(chart.proto.spec)["encoding"]
        self.assertEqual([encoding[axis]["field"] for axis in ("x", "color", "y")],
                         ["fold", "strategy", "edge_eur"])
        self.assertEqual(encoding["y"]["title"], "Edge (total EUR)")
        import pyarrow as pa
        table = pa.ipc.open_stream(chart.proto.datasets[0].data.data).read_all().to_pandas()
        expected = pd.DataFrame(json.loads(report_path.read_text())["rows"])
        cols = ["fold", "strategy", "edge_eur"]
        pd.testing.assert_frame_equal(table[cols], expected[cols], check_dtype=False)
        button, = [b for b in self.app.get("download_button") if b.proto.label == "Download fold results (CSV)"]
        key = button.proto.url.rsplit("/", 1)[1]
        content = self.storage.get_file(key).content
        self.assertEqual(content, report_path.with_suffix(".csv").read_bytes())
        pd.testing.assert_frame_equal(pd.read_csv(io.BytesIO(content))[cols], expected[cols], check_dtype=False)

    def test_chart_axes_values_missing_and_download_without_legacy_summary(self):
        path = self.opt / "walkforward_summary_fixture.json"
        rows = [dict(fold=i, strategy=s, edge_eur=e, verdict="UNCERTAIN") for i, s, e in
                [(1, "bandit", None), (1, "greedy", -2), (2, "bandit", 0), (2, "greedy", 6)]]
        path.write_text(json.dumps(dict(rows=rows, aggregates=[dict(strategy="greedy", mean_edge_eur=2)])))
        pd.DataFrame(rows).to_csv(path.with_suffix(".csv"), index=False)
        self.check_chart(path)
        self.assertTrue(any("predates strategy recommendations" in item.value for item in self.app.info))

    def test_historical_recommendation_and_reasons(self):
        path = self.opt / "walkforward_summary_render.json"
        row = dict(fold=1, strategy="bandit", edge_eur=3., verdict="ROBUST_EDGE")
        pd.DataFrame([row]).to_csv(path.with_suffix(".csv"), index=False)
        candidate = dict(strategy="bandit", score=.304, positive_votes=2, planned_folds=3,
                         gates={"ci_majority": {"passed": True, "reason": "Two qualifying intervals."}})
        evaluation = dict(recommended_strategies=["bandit"], reason="Highest eligible stability score.",
                          candidates=[candidate])
        report = dict(rows=[row], aggregates=[{"strategy": "bandit"}], strategy_evaluation=evaluation)
        path.write_text(json.dumps(report))
        self.check_chart(path)
        self.assertTrue(any("Recommended historical strategy: bandit" in item.value for item in self.app.success))
        self.assertTrue(any("Two qualifying intervals" in item.value for item in self.app.caption))
        self.assertTrue(any("can lose money" in item.value for item in self.app.caption))
        evaluation.update(recommended_strategies=["bandit", "greedy"],
                          candidates=[candidate, dict(candidate, strategy="greedy")])
        path.write_text(json.dumps(report))
        self.app.run()
        self.assertTrue(any("Tied historical recommendations: bandit, greedy" in item.value for item in self.app.success))
        candidate.update(positive_votes=1)
        candidate["gates"]["ci_majority"].update(passed=False, reason="Only one qualifying interval.")
        evaluation.update(recommended_strategies=[], candidates=[candidate], reason="No candidate passed all gates.")
        path.write_text(json.dumps(report))
        self.app.run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any("No strategy recommended" in item.value for item in self.app.info))
        self.assertTrue(any("Only one qualifying interval" in item.value for item in self.app.caption))

    def test_subprocess_arguments_and_nested_progress(self):
        cmd = runner.build_command("optimize", {"validation": "walk-forward", "fold_train_size": 3,
                                                "fold_eval_size": 2})
        self.assertEqual(cmd[-6:], ["--validation", "walk-forward", "--fold-train-size", "3", "--fold-eval-size", "2"])
        self.assertEqual(runner.build_command("optimize", {"seed_check": 3})[-2:], ["--seed-check", "3"])
        path = self.root / "job.log"
        path.write_text("[OPT][walk-forward] progress: 1/4\n[OPT][greedy] progress: 25/25 | eta=00:00:00\n")
        from unittest.mock import Mock
        job = runner.Job(Mock(), path, cmd)
        job.proc.poll.return_value = None
        view = runner.job_view(job, n_lines=1)
        self.assertEqual((view["state"], view["progress"]), ("running", (1, 4)))
        from tests._builders import SyntheticGridSpec, make_synthetic_statgrid, write_statgrid_run_shards
        write_statgrid_run_shards(make_synthetic_statgrid(SyntheticGridSpec(n_steps=7)),
                                  self.opt.parent / "Exports/StatGrid/fixture")
        self.app.run()
        self.app.session_state["job_optimize"] = job
        self.app.sidebar.radio[0].set_value("4. Optimize").run()
        self.assertFalse(self.app.exception)
        bar, = self.app.get("progress")
        self.assertEqual(bar.proto.value, 25)
        self.assertIn("folds completed 1/4", bar.proto.text)
        self.assertNotIn("eta", bar.proto.text)

    def test_discovers_real_walkforward_with_legacy_scoreboard_present(self):
        from dynamix.entrypoints.orchestrator import _run_optimize
        from dynamix.webapp.optimize_results import latest_walkforward
        from opt.opt_config import OptConfig
        from tests._builders import SyntheticGridSpec, make_synthetic_statgrid, write_statgrid_run_shards
        from tests._util import chdir
        with chdir(self.root):
            cfg = OptConfig(validation="walk-forward", fold_train_size=3, fold_eval_size=2, optimizer="bandit", seed_check=2,
                            max_tickets_per_draw=1, baseline_seeds=2, quiet=True)
            write_statgrid_run_shards(make_synthetic_statgrid(SyntheticGridSpec(n_steps=7)), cfg.exports_dir / "fixture")
            _run_optimize(cfg)
        (self.opt / "summary_current.json").write_text(json.dumps({"scoreboard": {"greedy": {"edge_eur": 9}}}))
        self.check_chart(latest_walkforward(self.opt))
        self.assertTrue(any("Legacy scoreboard" in sub.value for sub in self.app.subheader))
        self.assertTrue(any("No strategy recommended" in item.value for item in self.app.info))
        self.assertTrue(any(item.value == "Strategy seed sensitivity" for item in self.app.subheader))
        self.assertTrue(any("Eligibility stayed the same" in item.value for item in self.app.markdown))
        seed_table, = [table.value for table in self.app.dataframe if "net_eur_per_draw" in table.value]
        self.assertEqual(list(seed_table.seed), [123, 124])
        report = json.loads(latest_walkforward(self.opt).read_text())
        observations = report["seed_sensitivity"]["strategies"]["bandit"]["observations"]
        for row, sample in zip(seed_table.to_dict("records"), observations, strict=True):
            self.assertEqual({name: row[name] for name in sample["gates"]}, sample["gates"])
        from tests.integration.test_u6_evaluation import run_three_hit_grid
        with chdir(self.root):
            run_three_hit_grid()
        self.app.run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any("Recommended historical strategy: greedy" in item.value for item in self.app.success))
