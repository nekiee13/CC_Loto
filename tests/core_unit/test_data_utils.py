# ------------------------
# tests/core_unit/test_data_utils.py
# ------------------------
"""Tests for data_utils / Data_Utils data loading and preprocessing (supports legacy and src layouts)."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from typing import Optional, Sequence, Tuple, Any
from unittest.mock import patch

import numpy as np
import pandas as pd


def _bootstrap_import_paths() -> Path:
    """
    Ensure imports work for both legacy root-module layout and new src/ package layout.

    File location:
      repo_root/tests/core_unit/test_data_utils.py

    Therefore:
      repo_root = parents[2]
      src_dir   = repo_root / "src"
    """
    repo_root = Path(__file__).resolve().parents[2]
    src_dir = repo_root / "src"

    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    if src_dir.exists() and str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))

    return repo_root


def _import_first(names: Sequence[str]) -> ModuleType:
    last_err: Optional[BaseException] = None
    for name in names:
        try:
            __import__(name)
            return sys.modules[name]
        except Exception as e:  # pragma: no cover
            last_err = e
    raise ImportError(f"Failed to import any of: {list(names)}. Last error: {last_err!r}")


REPO_ROOT = _bootstrap_import_paths()

# Support both module naming conventions:
# - Data_Utils (legacy)
# - data_utils (new root)
# - dynamix.data_utils (src package)
DU = _import_first(("Data_Utils", "data_utils", "dynamix.data_utils"))

# Support both constants naming conventions:
# - Constants (legacy)
# - constants (new root)
# - dynamix.constants (src package)
C = _import_first(("Constants", "constants", "dynamix.constants"))


class TestDataUtils(unittest.TestCase):
    """Test suite for data utility functions."""

    def test_ingest_requires_strict_order_separately_in_each_pool(self):
        header = "Date,TS_1,TS_2,TS_3,TS_4,TS_5,TS_6,TS_7\n"
        valid = "01/01/2023,2,4,7,10,20,2,6\n"
        path = self.tmp_path
        path.write_text(header + valid, encoding="utf-8")
        values, _, _ = DU.load_lottery_data(path, min_history=1)
        self.assertEqual(values.tolist(), [[2, 4, 7, 10, 20, 2, 6]])
        for balls, pair in (
            ("4,2,7,10,20,2,6", "TS_1 < TS_2"),
            ("2,2,7,10,20,2,6", "TS_1 < TS_2"),
            ("2,7,4,10,20,2,6", "TS_2 < TS_3"),
            ("2,4,10,7,20,2,6", "TS_3 < TS_4"),
            ("2,4,7,20,10,2,6", "TS_4 < TS_5"),
            ("2,4,7,10,20,6,2", "TS_6 < TS_7"),
            ("2,4,7,10,20,6,6", "TS_6 < TS_7"),
        ):
            with self.subTest(balls=balls):
                path.write_text(header + valid + "02/01/2023," + balls + "\n", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "row position 1: expected " + pair):
                    DU.load_lottery_data(path, min_history=1)

    def test_committed_input_diagnostic_reports_only_order_failure_location(self):
        from tools.ci.validate_committed_draws import validation_failure

        self.tmp_path.write_text(
            "Date,TS_1,TS_2,TS_3,TS_4,TS_5,TS_6,TS_7\n"
            "01/01/2023,11,13,17,29,23,8,9\n", encoding="utf-8"
        )
        with self.assertRaises(ValueError) as caught:
            DU.load_lottery_data(self.tmp_path, min_history=1)
        self.assertEqual(validation_failure(caught.exception),
                         "draw order, processed row position 0, columns TS_4 and TS_5")

    def test_date_order_and_equal_date_policy(self) -> None:
        dates = ["02/01/2023", "02/01/2023", "03/01/2023", "01/01/2023", "01/12/2022"]
        frame = pd.DataFrame({"Date": dates, "TS_1": range(len(dates))}, index=[8, 3, 5, 1, 0])
        indexed = frame.drop(columns="Date").set_axis(pd.to_datetime(dates, format="%d/%m/%Y"))
        for mode, expected in (("event", [0, 1, 2]), ("calendar", [1, 2])):
            for rows in (frame, indexed):
                with self.subTest(mode=mode, index=type(rows.index)), patch.object(C, "INDEX_MODE", mode):
                    with self.assertRaises(ValueError) as caught:
                        DU._parse_and_set_datetime_index(rows)
                    self.assertEqual(str(caught.exception), "Out-of-order date at input row position 3.")
                    ordered = DU._parse_and_set_datetime_index(rows.iloc[:3])
                    self.assertEqual(ordered["TS_1"].tolist(), expected)

    def test_invalid_date_stops_without_discarding_row(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "bad-date.csv"
            path.write_text("Date,TS_1,TS_2\n01/01/2023,1,2\nbad-date,2,3\n", encoding="utf-8")
            with self.assertRaises(ValueError) as caught:
                DU.load_lottery_data(csv_path=path, expected_ts_cols=("TS_1", "TS_2"))
        self.assertIn("input row positions [1]", str(caught.exception))

    def test_all_invalid_event_row_stops_with_count(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "bad-series.csv"
            path.write_text("Date,TS_1,TS_2\n01/01/2023,1,2\n02/01/2023,,\n", encoding="utf-8")
            with patch.object(C, "INDEX_MODE", "event"):
                with self.assertRaises(ValueError) as caught:
                    DU.load_lottery_data(csv_path=path, expected_ts_cols=("TS_1", "TS_2"))
        self.assertIn("1 all-invalid row(s)", str(caught.exception))
        self.assertIn("processed row position 1", str(caught.exception))

    def test_partial_invalid_event_row_stops(self) -> None:
        rows = pd.DataFrame({"TS_1": [1, 2], "TS_2": [2, None]})
        with patch.object(C, "INDEX_MODE", "event"):
            with self.assertRaises(ValueError) as caught:
                DU._convert_to_numeric_and_align_frequency(rows, None)
        self.assertIn("column 'TS_2'", str(caught.exception))

    def test_calendar_gap_still_forward_fills(self) -> None:
        rows = pd.DataFrame(
            {"TS_1": [1, 3]}, index=pd.to_datetime(["2023-01-01", "2023-01-03"])
        )
        with patch.object(C, "INDEX_MODE", "calendar"):
            aligned = DU._convert_to_numeric_and_align_frequency(rows, "D")
        self.assertEqual(aligned["TS_1"].tolist(), [1.0, 1.0, 3.0])

    def setUp(self) -> None:
        """Create temporary test data file."""
        # Generate realistic test data
        dates = pd.date_range("2023-01-01", periods=100, freq="D")

        # Create CSV content with proper format
        self.csv_content = "Date,TS_1,TS_2,TS_3,TS_4,TS_5,TS_6,TS_7\n"
        rng = np.random.default_rng(12345)  # deterministic tests

        for i, d in enumerate(dates):
            date_str = d.strftime("%d/%m/%Y")
            # Generate ordered, in-domain synthetic draws; keep deterministic.
            main = sorted(int(x) for x in rng.choice(np.arange(1, 51), size=5, replace=False))
            bonus = sorted(int(x) for x in rng.choice(np.arange(1, 13), size=2, replace=False))
            values = [str(x) for x in main + bonus]
            row = [date_str] + values
            self.csv_content += ",".join(row) + "\n"

        # Create temp file
        self.tmp = tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".csv",
            delete=False,
            encoding="utf-8",
        )
        self.tmp.write(self.csv_content)
        self.tmp.close()
        self.tmp_path = Path(self.tmp.name)

    def tearDown(self) -> None:
        """Clean up temporary files."""
        try:
            if getattr(self, "tmp_path", None) is not None and self.tmp_path.exists():
                self.tmp_path.unlink()
        except Exception:
            pass

    def test_load_lottery_data_success(self) -> None:
        """Test successful data loading."""
        ts_arr, dt_idx, df = DU.load_lottery_data(  # type: ignore[attr-defined]
            csv_path=self.tmp_path,
            min_history=10,
        )

        # Verify structure
        self.assertEqual(df.shape[1], 7, "Should have 7 TS columns by default")
        self.assertEqual(len(df), 100, "Should have 100 rows")
        self.assertIsInstance(df.index, pd.DatetimeIndex, "Index should be DatetimeIndex in calendar mode")

        # Verify array matches DataFrame for TS-only layout
        self.assertEqual(ts_arr.shape, df.shape, "Array and DataFrame shapes should match")
        self.assertTrue(
            np.allclose(ts_arr, df.values, rtol=1e-5, atol=1e-6),
            "Array values should match DataFrame values",
        )

        # Verify returned dt_idx matches df.index
        self.assertTrue((dt_idx == df.index).all(), "Returned DatetimeIndex should match df.index")

    def test_load_lottery_data_min_history(self) -> None:
        """Test minimum history length validation."""
        with self.assertRaises(ValueError):
            DU.load_lottery_data(  # type: ignore[attr-defined]
                csv_path=self.tmp_path,
                min_history=200,  # More than available
            )

    def test_strict_event_draws_keep_values_and_report_bad_position(self) -> None:
        rows = [[1, 2, 3, 4, 5, 1, 2], [46, 47, 48, 49, 50, 11, 12]]
        columns = [f"TS_{i}" for i in range(1, 8)]
        frame = pd.DataFrame(rows, columns=columns)
        frame.insert(0, "Date", ["01/01/2026"] * 2)
        with patch.object(C, "INDEX_MODE", "event"):
            frame.to_csv(self.tmp_path, index=False)
            values, dates, result = DU.load_lottery_data(self.tmp_path, min_history=2)
            self.assertEqual(len(result), 2)
            self.assertEqual(dates[0], dates[1])
            self.assertEqual(values.tolist(), rows)
            self.assertEqual(result[columns].values.tolist(), rows)
            for col, value in (("TS_6", 13), ("TS_1", 50), ("TS_7", 2.5), ("TS_3", "inf")):
                with self.subTest(col=col, value=value):
                    bad = frame.astype(object)
                    bad.loc[1, col] = value
                    bad.to_csv(self.tmp_path, index=False)
                    with self.assertRaises(ValueError) as caught:
                        DU.load_lottery_data(self.tmp_path, min_history=2)
                    self.assertIn(f"column '{col}'", str(caught.exception))
                    self.assertIn("processed row position 1", str(caught.exception))

    def test_load_lottery_data_missing_file(self) -> None:
        """Test handling of missing file."""
        with self.assertRaises(FileNotFoundError):
            DU.load_lottery_data(csv_path="nonexistent_file.csv")  # type: ignore[attr-defined]

    def test_missing_configured_data_file_does_not_fall_back(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "DATA.csv").write_text("synthetic only\n", encoding="utf-8")
            missing = root / "missing-override.csv"
            with patch.dict(os.environ, {"DYNAMIX_DATA_FILE": str(missing)}), patch.object(
                DU, "_repo_root", return_value=root
            ):
                with self.assertRaisesRegex(FileNotFoundError, "DYNAMIX_DATA_FILE") as caught:
                    DU._resolve_data_path(None)
            self.assertIn(str(missing), str(caught.exception))

    def test_explicit_data_path_precedes_missing_override(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            explicit = root / "explicit.csv"
            explicit.write_text("synthetic only\n", encoding="utf-8")
            with patch.dict(os.environ, {"DYNAMIX_DATA_FILE": str(root / "missing.csv")}):
                self.assertEqual(DU._resolve_data_path(explicit), explicit)

    def test_existing_configured_data_path_precedes_default(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            configured = root / "configured.csv"
            configured.write_text("synthetic only\n", encoding="utf-8")
            (root / "DATA.csv").write_text("synthetic only\n", encoding="utf-8")
            with patch.dict(os.environ, {"DYNAMIX_DATA_FILE": str(configured)}), patch.object(
                DU, "_repo_root", return_value=root
            ):
                self.assertEqual(DU._resolve_data_path(None), configured)

    def test_unset_data_override_retains_default_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            default = root / "DATA.csv"
            default.write_text("synthetic only\n", encoding="utf-8")
            with patch.dict(os.environ, {"DYNAMIX_DATA_FILE": ""}), patch.object(
                C, "DATA_FILE", root / "missing.csv"
            ), patch.object(DU, "_repo_root", return_value=root):
                self.assertEqual(DU._resolve_data_path(None), default)

    def test_load_lottery_data_column_validation(self) -> None:
        """Test validation of expected columns."""
        wrong_csv = "Date,Wrong1,Wrong2\n01/01/2023,1,2\n"
        tmp2 = tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8")
        tmp2.write(wrong_csv)
        tmp2.close()
        tmp2_path = Path(tmp2.name)

        try:
            with self.assertRaises(ValueError):
                DU.load_lottery_data(csv_path=tmp2_path)  # type: ignore[attr-defined]
        finally:
            try:
                tmp2_path.unlink()
            except Exception:
                pass

    def test_markdown_table_formatting(self) -> None:
        """Test markdown table printer does not raise."""
        headers = ["Model", "TS_1", "TS_2"]
        rows = [
            ["DynaMix", "10.5", "20.3"],
            ["PCE", "11.2", "19.8"],
        ]
        try:
            DU.print_markdown_table(headers, rows)  # type: ignore[attr-defined]
        except Exception as e:
            self.fail(f"print_markdown_table raised exception: {e!r}")

    def test_ensure_output_dirs(self) -> None:
        """Test output directory creation."""
        try:
            DU.ensure_output_dirs()  # type: ignore[attr-defined]

            # OUTPUT_DIR may be configured as Path-like; normalize
            out_dir = Path(getattr(C, "OUTPUT_DIR"))
            self.assertTrue(out_dir.exists(), "OUTPUT_DIR should exist after ensure_output_dirs()")
            self.assertTrue(out_dir.is_dir(), "OUTPUT_DIR should be a directory")

            # Optional: check standard subdirs if defined
            for name in ("OUTPUT_GRAPHS_DIR", "OUTPUT_LOGS_DIR"):
                if hasattr(C, name):
                    p = Path(getattr(C, name))
                    self.assertTrue(p.exists(), f"{name} should exist after ensure_output_dirs()")
        except Exception as e:
            self.fail(f"ensure_output_dirs raised exception: {e!r}")


if __name__ == "__main__":
    unittest.main()
