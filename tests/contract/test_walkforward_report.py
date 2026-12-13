import json
from pathlib import Path
import tempfile
import unittest

import pandas as pd

from opt.opt_config import COMPARATOR_VERSION, OptConfig
from opt.opt_diagnostics import build_strategy_scoreboard
from opt.opt_walkforward import publish_walkforward


class FoldStatistics(unittest.TestCase):
    def test_control_identity_exposure_and_population_dispersion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = OptConfig(validation="walk-forward", fold_train_size=2, fold_eval_size=2, opt_dir=root)
            completed = []
            for fold, profits in enumerate(([-3, -3], [0, 2]), start=1):
                held = [fold * 2 + 1, fold * 2 + 2]
                train = [held[0] - 2, held[0] - 1]
                membership = dict(fold=fold, train_steps_dataset_index=train, eval_steps_dataset_index=held)
                base = dict(observations=[dict(dataset_index=i, profit=-2) for i in held], net_eur=-4, n_tickets=1, draws=2, best_hits_per_draw=[0, 0])
                distribution = dict(net_eur_by_seed=[0, 0], p50=0)
                data = [dict(optimizer="greedy", dataset_index=i, profit=p, tickets_count=1,
                             hit_threshold=2 + k, success_ge_H=k, q_any=.4) for k, (i, p) in enumerate(zip(held, profits))]
                data.append(dict(data[0], optimizer="bandit", tickets_count=0, profit=0))
                if fold == 2:
                    data.extend(dict(r, optimizer="bandit") for r in data[1:2])
                    data[-2].update(tickets_count=1)
                board = build_strategy_scoreboard(pd.DataFrame(data), baseline=base, eval_steps=held,
                                                  distribution=distribution)
                path = root / str(fold) / "summary_current.json"
                path.parent.mkdir()
                path.write_text(json.dumps(dict(comparator_version=COMPARATOR_VERSION, scoreboard=board, baseline=base, baseline_distribution=distribution,
                                                uncertainty_settings=dict(control_seed=123))))
                completed.append((membership, {}, path))
            legacy = json.loads(path.read_text())
            current = path.read_text()
            del legacy["comparator_version"]
            path.write_text(json.dumps(legacy))
            with self.assertRaisesRegex(ValueError, "Fold comparator version"):
                publish_walkforward(cfg, "mixed", "grid", "hash", {"dropped_tail": []}, completed)
            path.write_text(current)
            path = publish_walkforward(cfg, "case", "grid", "hash", {"dropped_tail": []}, completed)
            def reject_nonfinite(value):
                self.fail(f"nonfinite JSON value {value}")
            report = json.loads(path.read_text(), parse_constant=reject_nonfinite)
            stats = {r["strategy"]: r for r in report["aggregates"]}
            self.assertEqual(stats["greedy"], dict(strategy="greedy", planned_folds=2, observed_folds=2,
                                                  included_folds=2, mean_edge_eur=2, median_edge_eur=2,
                                                  min_edge_eur=-2, max_edge_eur=6, std_edge_eur=4))
            self.assertEqual(stats["milp"]["observed_folds"], 0)
            self.assertIsNone(stats["milp"]["mean_edge_eur"])
            self.assertEqual(stats["bandit"]["observed_folds"], 2)
            self.assertEqual(stats["bandit"]["included_folds"], 1)
            self.assertEqual(stats["bandit"]["std_edge_eur"], 0)
            rows = pd.read_csv(path.with_suffix(".csv")).set_index(["fold", "strategy"])
            self.assertEqual(rows.loc[(1, "bandit"), "edge_eur"], 4)
            self.assertFalse(rows.loc[(1, "bandit"), "included"])
            self.assertTrue(pd.isna(rows.loc[(1, "bandit"), "baseline_percentile"]))
            self.assertTrue(pd.isna(rows.loc[(1, "milp"), "edge_eur"]))
            self.assertEqual(rows.loc[(1, "greedy"), "edge_eur_ci_low"], -2)
            self.assertEqual(rows.loc[(2, "greedy"), "edge_eur_ci_high"], 8)
