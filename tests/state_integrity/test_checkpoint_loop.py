"""Checkpoint invariants over deterministic local statistics updates.

Run with python run_tests.py --layer state-integrity
--pattern test_checkpoint_loop.py --verbosity 2.
"""

from __future__ import annotations

import copy
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from dynamix import stat


def _overlay_sum(state: dict) -> int:
    return sum(state["overlay_dist"].values())


def _total_hits(state: dict) -> int:
    return sum(
        count
        for models in state["stats"].values()
        for series in models.values()
        for count in series.values()
    )


class TestCheckpointLoop(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.stats_dir = Path(temporary.name) / "Stats"
        self.initial_history = stat.MIN_STAT_HISTORY
        # A miss between hit checkpoints exercises unchanged cumulative hits too.
        self.hit_steps = (True, False, False, True)
        self.processed_steps = tuple(
            range(self.initial_history, self.initial_history + len(self.hit_steps))
        )
        self.checkpoints = []
        state = {
            "last_step": self.initial_history - 1,
            "stats": stat.init_stats(),
            "multi_hit": stat.init_multi_hit_counts(),
            "hit_dist": stat.init_hit_distribution(),
            "overlay_dist": stat.init_overlay_distribution(),
            "start_time_offset": 123.25,
        }
        truth = pd.Series(dict(zip(stat.TS_LIST, (5, 10, 15, 20, 25, 3, 7))))
        self.assertEqual(len(truth), 7)
        model = stat.MODEL_NAMES[0]
        for processed_count, (step, hit) in enumerate(
            zip(self.processed_steps, self.hit_steps), start=1
        ):
            forecasts = {ts: float(value + (0 if hit else 1)) for ts, value in truth.items()}
            stat.update_stats_for_step(
                stats=state["stats"],
                multi_hit_counts=state["multi_hit"],
                hit_distribution=state["hit_dist"],
                overlay_distribution=state["overlay_dist"],
                true_row=truth,
                model_forecasts={model: forecasts},
                dataset_index=step,
                step_date="2026-01-01",
            )
            state["last_step"] = step
            # Production stores elapsed seconds here, independently of dataset indices.
            state["start_time_offset"] = 123.25 + 2.5 * processed_count
            stat.save_checkpoint(self.stats_dir, step, state)
            path = stat.validate_local_checkpoint_path(
                stat.checkpoint_path(self.stats_dir, step), self.stats_dir
            )
            # Resume the next update from the serialized state, as production does.
            state = stat.load_checkpoint(path)
            # Keep each loaded snapshot independent of the next resumed update.
            self.checkpoints.append((path, copy.deepcopy(state)))
        self.assertEqual(len(self.checkpoints), 4)
        self.assertEqual(len({path for path, _ in self.checkpoints}), 4)

    def test_checkpoint_schema_has_expected_keys(self) -> None:
        required_types = {
            "stats": dict,
            "multi_hit": dict,
            "hit_dist": dict,
            "overlay_dist": dict,
            "last_step": int,
            "start_time_offset": float,
        }
        for path, state in self.checkpoints:
            with self.subTest(checkpoint=path.name):
                self.assertIsInstance(state, dict)
                for key, expected_type in required_types.items():
                    self.assertIn(key, state)
                    self.assertIsInstance(state[key], expected_type)
                self.assertEqual(set(state["stats"]), set(stat.RoundingMode))
                self.assertEqual(set(state["hit_dist"]), set(stat.RoundingMode))
                self.assertEqual(set(state["multi_hit"]), set(stat.MODEL_NAMES))
                for count in state["multi_hit"].values():
                    self.assertIs(type(count), int)
                for mode in stat.RoundingMode:
                    self.assertEqual(set(state["stats"][mode]), set(stat.MODEL_NAMES))
                    self.assertEqual(set(state["hit_dist"][mode]), set(stat.MODEL_NAMES))
                    for model in stat.MODEL_NAMES:
                        counts = state["stats"][mode][model]
                        self.assertEqual(set(counts), set(stat.TS_LIST))
                        for count in counts.values():
                            self.assertIs(type(count), int)
                        buckets = state["hit_dist"][mode][model]
                        self.assertEqual(set(buckets), set(range(8)))
                        for count in buckets.values():
                            self.assertIs(type(count), int)
                self.assertEqual(set(state["overlay_dist"]), set(range(8)))
                for count in state["overlay_dist"].values():
                    self.assertIs(type(count), int)

    def test_filename_step_matches_last_step(self) -> None:
        for expected_step, (path, state) in zip(self.processed_steps, self.checkpoints):
            with self.subTest(checkpoint=path.name):
                self.assertEqual(path.name, f"stats_checkpoint_step_{expected_step}.pkl")
                self.assertEqual(state["last_step"], expected_step)

    def test_overlay_sum_consistent_with_last_step(self) -> None:
        for processed_count, (path, state) in enumerate(self.checkpoints, start=1):
            with self.subTest(checkpoint=path.name):
                self.assertEqual(_overlay_sum(state), processed_count)
                self.assertEqual(
                    state["last_step"], self.initial_history + processed_count - 1
                )
                self.assertEqual(state["start_time_offset"], 123.25 + 2.5 * processed_count)

    def _assert_overlay_progress(self, previous: dict, current: dict) -> None:
        self.assertGreater(current["last_step"], previous["last_step"])
        self.assertGreater(
            _overlay_sum(current),
            _overlay_sum(previous),
            "overlay count did not increase with processed work",
        )

    def test_overlay_sum_strictly_increases_across_checkpoints(self) -> None:
        for (_, previous), (path, current) in zip(self.checkpoints, self.checkpoints[1:]):
            with self.subTest(checkpoint=path.name):
                self._assert_overlay_progress(previous, current)

        # Negative control: save a later step without a statistics update.
        previous = self.checkpoints[-1][1]
        inconsistent = copy.deepcopy(previous)
        inconsistent["last_step"] += 1
        step = inconsistent["last_step"]
        stat.save_checkpoint(self.stats_dir, step, inconsistent)
        path = stat.validate_local_checkpoint_path(
            stat.checkpoint_path(self.stats_dir, step), self.stats_dir
        )
        with self.assertRaisesRegex(AssertionError, "overlay count did not increase"):
            self._assert_overlay_progress(previous, stat.load_checkpoint(path))

    def test_total_hits_never_decrease_across_checkpoints(self) -> None:
        previous_hits = 0
        for processed_count, (path, state) in enumerate(self.checkpoints, start=1):
            with self.subTest(checkpoint=path.name):
                hits = _total_hits(state)
                expected_hits = (
                    sum(self.hit_steps[:processed_count])
                    * len(stat.TS_LIST)
                    * len(stat.RoundingMode)
                )
                self.assertEqual(hits, expected_hits)
                self.assertGreaterEqual(hits, previous_hits)
                previous_hits = hits


if __name__ == "__main__":
    unittest.main()
