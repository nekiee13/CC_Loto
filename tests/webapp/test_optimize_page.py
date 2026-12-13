import csv
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dynamix import constants
from tests._builders import SyntheticGridSpec, make_synthetic_statgrid, write_statgrid_run_shards
from tests._util import chdir


class OptimizePageTests(unittest.TestCase):
    def setUp(self):
        try:
            from streamlit.testing.v1 import AppTest
            from streamlit.runtime.memory_media_file_storage import MemoryMediaFileStorage
        except ModuleNotFoundError as exc:
            if exc.name == "streamlit":
                self.skipTest("Streamlit GUI extra absent")
            raise
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = root
        reports = root / "Output" / "Reports"
        self.enterContext(patch.object(constants, "OUTPUT_REPORTS_DIR", reports))
        self.enterContext(patch.object(constants, "DATA_FILE", root / "synthetic.csv"))
        (root / "synthetic.csv").write_text("Date,TS_1,TS_2,TS_3,TS_4,TS_5,TS_6,TS_7\n"
                                            "01/01/2026,1,2,3,4,5,1,2\n")
        write_statgrid_run_shards(make_synthetic_statgrid(SyntheticGridSpec()),
                                  reports / "Exports" / "StatGrid" / "u1")
        self.summary = reports / "Optimization" / "summary_current.json"
        self.summary.parent.mkdir()
        self.storage = MemoryMediaFileStorage("/mock/media")
        self.enterContext(patch("streamlit.testing.v1.app_test.MemoryMediaFileStorage",
                                return_value=self.storage))
        app = Path(__file__).resolve().parents[2] / "src/dynamix/webapp/app.py"
        self.page = AppTest.from_file(str(app), default_timeout=60).run()

    def render(self):
        self.page.sidebar.radio[0].set_value("4. Optimize").run()
        self.assertFalse(self.page.exception)
        self.assertEqual(self.page.header[0].value, "4. Optimize & Score")
        table = self.page.dataframe[0].value.iloc[0]
        key = self.page.get("download_button")[0].proto.url.rsplit("/", 1)[1]
        data = self.storage.get_file(key).content.decode()
        exported, = csv.DictReader(io.StringIO(data))
        self.assertEqual(exported["verdict"], table["verdict"])
        self.assertTrue(any("still lose money" in cap.value for cap in self.page.caption))
        self.assertTrue(any(table["verdict"] in md.value for md in self.page.markdown))
        return table, exported

    def test_legacy_comparator_is_identified_in_table_and_caption(self):
        self.summary.write_text(json.dumps({
            "selection_policy": "unknown_truth_train_tuned_v1",
            "uncertainty_settings": {"control_seed": 123},
            "scoreboard": {"greedy": {"edge_eur": 2, "verdict": "NO_EDGE"}},
        }))
        table, exported = self.render()
        self.assertEqual(table["comparator"], "Historical simulated-draw control")
        self.assertEqual(exported["comparator"], table["comparator"])
        self.assertTrue(any("Historical simulated draws and fixed control total" in cap.value
                            for cap in self.page.caption))

    def test_reads_real_optimize_output(self):
        from dataclasses import replace
        from dynamix.entrypoints.orchestrator import _run_optimize
        from opt.opt_config import OptConfig

        with chdir(self.root):
            cfg = OptConfig(grid_run_id="u1", optimizer="greedy", seed_check=2,
                            max_tickets_per_draw=1, quiet=True)
            _run_optimize(cfg)
            _run_optimize(replace(cfg, control="permutation", control_seed=77, control_replicates=2))
            _run_optimize(replace(cfg, control="permutation", control_seed=123, control_replicates=1))
        summary = json.loads(self.summary.read_text())
        stamp = summary["detector_calibration"]
        observed = summary["scoreboard"]["greedy"]
        table, exported = self.render()
        self.assertTrue(any("Matching controls: 2. Showing newest. Master seed 123." in c.value
                            for c in self.page.caption))
        control = max(self.summary.parent.glob("control_*.json"), key=lambda p: p.stat().st_mtime_ns)
        shuffle = json.loads(control.read_text())["scientific"]["scoreboard"]["greedy"]
        self.assertEqual(shuffle["valid"], 1)
        self.assertEqual(table["permutation_p"], shuffle["permutation_p"])
        self.assertEqual(float(exported["permutation_p"]), shuffle["permutation_p"])
        self.assertTrue(any(stamp["suite"] in c.value and stamp["state"] in c.value
                            and stamp["tested_profile"] in c.value and stamp["power_report"] in c.value
                            for c in self.page.caption))
        self.assertTrue(any("greedy · not_applicable" in item.value for item in self.page.markdown))
        for field in ("net_eur", "edge_eur", "net_eur_ci_low", "net_eur_ci_high",
                      "edge_eur_ci_low", "edge_eur_ci_high", "baseline_percentile",
                      "realized_rate_ci_low", "realized_rate_ci_high"):
            self.assertEqual(table[field], observed[field])
            self.assertEqual(float(exported[field]), observed[field])
        self.assertEqual(table["verdict"], observed["verdict"])
        self.assertTrue(any("seed-123" in cap.value for cap in self.page.caption))

    def test_positive_edge_with_zero_crossing(self):
        import pandas as pd
        from opt.opt_config import OptConfig
        from opt.opt_diagnostics import write_final_summary
        from dynamix.entrypoints.orchestrator import _print_scoreboard_verdict
        rows = [dict(optimizer="greedy", dataset_index=i, profit=profit,
                     tickets_count=1, q_any=.5, success_ge_H=i, hit_threshold=3)
                for i, profit in enumerate((-5, -1))]
        control = dict(observations=[dict(dataset_index=i, profit=-4) for i in range(2)], net_eur=-8, draws=2, n_tickets=1, best_hits_per_draw=[0, 3])
        with chdir(self.root):
            cfg = OptConfig()
            board = write_final_summary(cfg, "u1", "u1", {}, {"eval_steps_dataset_index": [0, 1]},
                                        {}, pd.DataFrame(rows), pd.DataFrame(), baseline=control,
                                        distribution=dict(net_eur_by_seed=[-8, -8, -6, -6],
                                                          p5=-8, p50=-7, p95=-6, n_seeds=4),
                                        control_seed=123)
            with self.assertLogs("dynamix.opt", level="INFO") as logs:
                _print_scoreboard_verdict(board, cfg)
        self.assertTrue(any("greedy" in line and "[NO_EDGE]" in line for line in logs.output))
        fields = {"edge_eur": 2.0, "net_eur": -6.0, "baseline_eur": -8.0,
                  "edge_eur_ci_low": -2.0, "edge_eur_ci_high": 6.0,
                  "net_eur_ci_low": -10.0, "net_eur_ci_high": -2.0,
                  "realized_rate_ci_low": 0.0, "realized_rate_ci_high": 1.0,
                  "baseline_percentile": 75.0}
        table, exported = self.render()
        for key, value in fields.items():
            self.assertEqual(table[key], value)
            self.assertEqual(float(exported[key]), value)
        self.assertEqual(table["verdict"], "NO_EDGE")
        self.assertTrue(any("no evidence" in w.value for w in self.page.warning))
        self.assertFalse(self.page.success)

    def test_missing_calibration_and_invalid_draw_measurements(self):
        import pandas as pd
        from opt.opt_config import OptConfig
        from opt.opt_diagnostics import write_final_summary
        from dynamix.entrypoints.orchestrator import _print_scoreboard_verdict
        rows = [dict(optimizer="greedy", dataset_index=i, profit=1 + i % 2, tickets_count=1,
                     q_any=0, success_ge_H=0, hit_threshold=3) for i in range(12)]
        rows[0]["q_any"] = None
        for invalid_draw in (False, True):
            with self.subTest(invalid_draw=invalid_draw), chdir(self.root):
                if invalid_draw:
                    rows[0]["profit"] = None
                cfg = OptConfig()
                board = write_final_summary(cfg, "u1", "u1", {}, {"eval_steps_dataset_index": list(range(12))},
                                            {}, pd.DataFrame(rows), pd.DataFrame(),
                                            baseline=dict(observations=[dict(dataset_index=i, profit=-1) for i in range(12)], net_eur=-12, draws=12, n_tickets=1))
                with self.assertLogs("dynamix.opt", level="INFO") as logs:
                    _print_scoreboard_verdict(board, cfg)
                console, = [line for line in logs.output if "greedy" in line]
                self.assertIn("measurements unavailable" if invalid_draw else "N/A", console)
                table, exported = self.render()
                self.assertEqual(table["verdict"], "UNCERTAIN")
                self.assertEqual(exported["q_any ECE"], "")
                self.assertEqual(exported["net_eur"] == "", invalid_draw)

    def test_legacy_and_partial(self):
        for row in ({"edge_eur": 2}, {"edge_eur": 2, "edge_eur_ci_low": 0.1,
                                     "verdict": "ROBUST_EDGE"}):
            with self.subTest(row=row):
                self.summary.write_text(json.dumps({"scoreboard": {"greedy": row}}))
                table, exported = self.render()
                self.assertEqual(table["verdict"], "Unavailable")
                self.assertEqual(exported["edge_eur_ci_high"], "")
                self.assertEqual(exported["baseline_percentile"], "")
                self.assertTrue(any("unavailable" in info.value for info in self.page.info))
                self.assertFalse(self.page.success)
