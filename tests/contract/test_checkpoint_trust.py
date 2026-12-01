"""Operator checkpoint paths must stay inside configured local output roots."""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from dynamix import stat
from dynamix.entrypoints import stat_report
from opt.opt_config import OptConfig
from opt.opt_state import load_state_or_init, save_state


class TestCheckpointTrust(unittest.TestCase):
    def test_report_accepts_local_numbered_checkpoint_and_rejects_external_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            stats_dir = root / "Output" / "Stats"
            stats_dir.mkdir(parents=True)
            local = stats_dir / "stats_checkpoint_step_7.pkl"
            local.write_bytes(b"not deserialized by this test")
            external = root / "stats_checkpoint_step_8.pkl"
            external.write_bytes(b"not deserialized by this test")

            with patch.object(stat_report, "_default_stats_dir", return_value=stats_dir):
                self.assertEqual(stat_report._resolve_checkpoint_path("7"), local.resolve())
                self.assertEqual(stat_report._resolve_checkpoint_path("latest"), local.resolve())
                self.assertEqual(stat_report._resolve_checkpoint_path(str(local)), local.resolve())
                with self.assertRaisesRegex(ValueError, "directly under"):
                    stat_report._resolve_checkpoint_path(str(external))
                with patch.object(sys, "argv", ["stat_report", "--checkpoint", str(external)]):
                    with redirect_stderr(io.StringIO()) as stderr:
                        with self.assertRaises(SystemExit) as caught:
                            stat_report.main()
                self.assertEqual(caught.exception.code, 2)
                self.assertIn("directly under", stderr.getvalue())
            with self.assertRaisesRegex(ValueError, "directly under"):
                stat.validate_local_checkpoint_path(external, stats_dir)

    def test_optimizer_rejects_external_resume_before_deserialization(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            state_dir = root / "State"
            state_dir.mkdir()
            outside = root / "other-run"
            outside.mkdir()
            external = outside / "state.pkl.gz"
            external.write_bytes(b"not deserialized by this test")
            cfg = replace(OptConfig(), state_dir=state_dir, resume=str(external))

            with self.assertRaisesRegex(ValueError, "local state.pkl.gz"):
                load_state_or_init(cfg, "grid", {}, {})

    def test_optimizer_cannot_write_state_outside_configured_root(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = replace(OptConfig(), state_dir=Path(td) / "State")
            with self.assertRaisesRegex(ValueError, "local directory name"):
                save_state(cfg, "../escape", {})
            self.assertFalse((Path(td) / "escape").exists())


if __name__ == "__main__":
    unittest.main()
