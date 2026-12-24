"""Consumer contracts exercised with hand-authored export rows and the public CLI."""
import gzip
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

import pandas as pd

from opt.opt_data import compute_grid_fingerprint, load_statgrid_run
from tests._cfg import TestOptConfig


GOLDEN = Path(__file__).parent / "golden" / "statgrid"
MERGE = Path(__file__).resolve().parents[2] / "tools/statgrid/statgrid_merge.py"
PART = "grid_part_000001.csv"
COLUMNS = ("run_id dataset_index step_num step_label step_date ts model rounding_id pred "
           "rounded true hit abs_err window_rounds index_mode export_mode").split()


class TestStatGridSchema(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cfg = TestOptConfig(exports_dir=str(self.root), ts_list=["TS_1"])
        for src in GOLDEN.iterdir():
            shutil.copytree(src, self.root / src.name)
        self.db = self.root / "db"

    def load(self, name):
        return load_statgrid_run(self.cfg, name)

    def schema(self, name, obj):
        (self.root / name / "schema.json").write_text(json.dumps(obj), encoding="utf-8")

    def test_golden_frames(self):
        expected = pd.DataFrame([
            ["example", 42, 7, "step_7", "2026-01-01", "TS_1", "DynaMix", rid,
             -1.25, -1, 3, 0, 4.25, 100, "absolute", "full"] for rid in (1, 2)
        ], columns=COLUMNS)
        for name in ("legacy", "plain", "deduped"):
            with self.subTest(name=name), redirect_stdout(io.StringIO()) as log:
                actual = self.load(name)
                pd.testing.assert_frame_equal(actual, expected)
                self.assertIn("schema 0 (legacy)" if name == "legacy" else "schema 1.1", log.getvalue())
                self.assertEqual(compute_grid_fingerprint(actual, ["TS_1"]),
                                 compute_grid_fingerprint(expected, ["TS_1"]))
        with self.assertRaisesRegex(ValueError, "grid_part_000001.*column=model"):
            self.load("corrupt")

    def test_metadata_precedence(self):
        path = self.root / "plain" / "schema.json"
        for raw in ("{", "null", "[]", "{}", '{"schema_version":1.1}'):
            with self.subTest(raw=raw):
                path.write_text(raw)
                with self.assertRaisesRegex(ValueError, "Damaged StatGrid metadata.*plain"):
                    self.load("plain")
        self.schema("plain", {"schema_version": "2.7"})
        for has_shard in (True, False):
            with self.subTest(has_shard=has_shard):
                if not has_shard:
                    (self.root / "plain" / PART).unlink()
                with self.assertRaisesRegex(ValueError, "unsupported version '2.7'.*plain.*supported: .*1.1"):
                    self.load("plain")

    def test_encoding_headers(self):
        src = self.root / "deduped"
        meta = json.loads((src / "schema.json").read_text())
        for flag, declared, actual in [(f,d,a) for f in (True,False,None)
                                       for d in (True,False) for a in (True,False)]:
            with self.subTest(flag=flag, declared=declared, actual=actual):
                schema = dict(meta, columns=COLUMNS + (["rounding_ids"] if declared else []))
                if flag is None:
                    del schema["dedupe"]
                else:
                    schema["dedupe"] = flag
                self.schema("deduped", schema)
                shutil.copyfile(GOLDEN / ("deduped" if actual else "plain") / PART, src / PART)
                if declared == actual and (flag == actual or (flag is None and actual)):
                    self.assertEqual(self.load("deduped").rounding_id.tolist(), [1,2])
                else:
                    with self.assertRaises(ValueError):
                        self.load("deduped")
        (src / "schema.json").unlink()
        shutil.copyfile(GOLDEN / "deduped" / PART, src / PART)
        self.assertEqual(self.load("deduped").rounding_id.tolist(), [1,2])
        self.schema("deduped", {"schema_version": "0"})
        self.assertEqual(self.load("deduped").rounding_id.tolist(), [1,2])
        shutil.copyfile(GOLDEN / "plain" / PART, src / "grid_part_000002.csv")
        with self.assertRaisesRegex(ValueError, "Mixed StatGrid.*000002"):
            self.load("deduped")

    def test_old_cell_spans_parts(self):
        directory = self.root / "plain"
        self.schema("plain", {"schema_version": "1.1", "columns": COLUMNS})
        row = pd.read_csv(directory / PART).iloc[[0]]
        cell = pd.concat([row.assign(rounding_id=i) for i in range(1,8)])
        cell.iloc[:2].to_csv(directory / PART, index=False)
        second = directory / "grid_part_000002.csv"
        cell.iloc[2:].to_csv(second, index=False)
        self.assertEqual(self.load("plain").rounding_id.tolist(), list(range(1,8)))
        cell.iloc[2:-1].to_csv(second, index=False)
        with self.assertRaisesRegex(ValueError, "Ambiguous legacy.*re-export"):
            self.load("plain")
        cell.drop(columns="model").to_csv(second, index=False)
        with self.assertRaisesRegex(ValueError, "000002.*column=model"):
            self.load("plain")

    def compress(self, name):
        path = self.root / name / PART
        path.with_suffix(".csv.gz").write_bytes(gzip.compress(path.read_bytes()))

    def test_flagless_gzip_cell_must_contain_each_mode_once_across_shards(self):
        directory = self.root / "plain"
        self.schema("plain", {"schema_version": "1.1", "columns": COLUMNS})
        row = pd.read_csv(directory / PART).iloc[[0]]
        first = directory / "grid_part_000001.csv.gz"
        second = directory / "grid_part_000002.csv.gz"

        def write_modes(path, modes):
            pd.concat([row.assign(rounding_id=mode) for mode in modes]).to_csv(path, index=False)

        write_modes(first, [1, 2, 3])
        write_modes(second, [4, 5, 6, 7])
        self.merge("plain")
        self.assertEqual(self.load("db").rounding_id.tolist(), list(range(1, 8)))
        before = self.snapshot()

        for modes in ([4, 5, 6], [4, 5, 6, 7, 3]):
            write_modes(second, modes)
            with self.subTest(modes=modes, reader="optimizer"):
                with self.assertRaisesRegex(ValueError, "Ambiguous legacy.*re-export"):
                    self.load("plain")
            with self.subTest(modes=modes, reader="merge"):
                self.merge("plain", error="Ambiguous legacy.*re-export")
                self.assertEqual(self.snapshot(), before)

    def run_cli(self, cwd, *args):
        return subprocess.run(
            [sys.executable, str(MERGE), *args], cwd=cwd, capture_output=True, text=True,
            env=dict(os.environ, DYNAMIX_OUTPUT_DIR=str(self.root / "env-output"),
                     DYNAMIX_MODEL_CACHE_DIR=str(self.root / "cache")),
        )

    def test_merge_help_from_empty_directory(self):
        cwd = self.root / "help"
        cwd.mkdir()
        proc = self.run_cli(cwd, "--help")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Merge StatGrid runs into StatGrid_DB", proc.stdout)
        for option in ("--runs", "--statgrid-root", "--db-dir", "--mode"):
            self.assertIn(option, proc.stdout)
        self.assertEqual(list(cwd.iterdir()), [])
        self.assertFalse((self.root / "env-output").exists())

    def merge(self, *runs, mode="replace", error=None):
        # A fresh cwd makes each invocation prove its own lock-directory cleanup.
        with tempfile.TemporaryDirectory(dir=self.root) as cwd:
            proc = self.run_cli(cwd, "--mode", mode, "--statgrid-root", str(self.root),
                                "--db-dir", str(self.db), "--runs", *runs, "--rows-per-part", "1")
            exports = Path(cwd) / "Output/Reports/Exports"
            self.assertTrue(exports.is_dir(), proc.stderr)
            self.assertEqual(list(exports.iterdir()), [])
        self.assertFalse((self.root / "env-output").exists())
        self.assertFalse(self.db.with_name(self.db.name + ".__tmp__").exists())
        if error is None:
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("schema 1.1", proc.stdout)
        else:
            self.assertNotEqual(proc.returncode, 0)
            self.assertRegex(proc.stderr, error)
        return proc.stdout

    def test_database_completeness_warning(self):
        self.compress("plain")
        for layout in ("plain", "deduped"):
            with self.subTest(layout=layout):
                source = self.root / layout
                self.db = self.root / ("db-" + layout)
                self.db.mkdir()
                schema = json.loads((source / "schema.json").read_text())
                self.schema(self.db.name, {"schema_version": "db-1.0", "columns": schema["columns"]})
                (self.db / (PART + ".gz")).write_bytes(gzip.compress((source / PART).read_bytes()))
                with redirect_stdout(io.StringIO()) as log:
                    rows = self.load(str(self.db))
                self.assertEqual(rows.rounding_id.tolist(), [1, 2])
                append_output = self.merge("plain", mode="append")
                for output in (log.getvalue(), append_output):
                    self.assertIn(f"WARNING: {self.db}: db-1.0 cannot prove candidate completeness", output)
                    self.assertIn("rebuild from the original exports", output)
                self.assertEqual(self.load(str(self.db)).rounding_id.tolist(), [1, 2])
        self.assertNotIn("WARNING:", self.merge("plain"))

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.db.iterdir()}

    def test_existing_working_directory_lock_refuses_merge(self):
        self.compress("plain")
        self.merge("plain")
        before = self.snapshot()

        cwd = self.root / "busy"
        lock_path = Path("Output/Reports/Exports/StatGrid_DB.lock")
        lock = cwd / lock_path
        lock.parent.mkdir(parents=True)
        lock.write_bytes(b"held by another merge")
        proc = self.run_cli(cwd, "--statgrid-root", str(self.root),
                            "--db-dir", str(self.db), "--runs", "plain")

        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(f"Lock file exists: {lock_path}", proc.stderr)
        self.assertEqual(lock.read_bytes(), b"held by another merge")
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(self.db.with_name(self.db.name + ".__tmp__").exists())

    def test_missing_model_in_gzip_fixture_preserves_db_and_retries(self):
        for run in ("plain", "corrupt"):
            self.compress(run)
        self.merge("plain")
        before = self.snapshot()

        shard = self.root / "corrupt" / (PART + ".gz")
        self.merge("plain", "corrupt",
                   error=rf"Missing required columns in {re.escape(str(shard))}: \['model'\]")
        self.assertEqual(self.snapshot(), before)

        # Give the repaired source a distinct draw so a skipped retry is visible.
        repaired = pd.read_csv(self.root / "plain" / PART).assign(dataset_index=43)
        repaired.to_csv(shard, index=False)
        self.merge("plain", "corrupt")
        rows = self.load("db")
        self.assertEqual(list(zip(rows.dataset_index, rows.rounding_id)),
                         [(42, 1), (42, 2), (43, 1), (43, 2)])

    def test_merge_overlap(self):
        for name in ("plain", "deduped"):
            self.compress(name)
        for runs in [("plain",), ("deduped",), ("plain","deduped"), ("deduped","plain")]:
            with self.subTest(runs=runs):
                self.merge(*runs)
                self.assertEqual(self.load(str(self.db)).rounding_id.tolist(), [1,2])
                schema = json.loads((self.db / "schema.json").read_text())
                self.assertEqual(schema["schema_version"], "db-1.0")
                self.assertNotIn("rounding_ids", schema["columns"])
        self.merge("deduped", mode="append")
        self.assertEqual(self.load(str(self.db)).rounding_id.tolist(), [1,2])

    def test_merge_refusal_preserves_db_and_retry(self):
        self.compress("plain")
        self.merge("plain")
        before = self.snapshot()
        self.merge("plain", "deduped", error=r"No grid_part_.*csv.gz")
        self.compress("deduped")
        second = self.root / "deduped" / "grid_part_000002.csv.gz"
        second.write_bytes(b"damaged")
        self.merge("plain", "deduped", error=r"Unreadable StatGrid shard.*000002")
        self.assertEqual(self.snapshot(), before)
        second.unlink()
        meta = self.root / "deduped" / "schema.json"
        original = meta.read_bytes()
        for raw, error in [("{", "Damaged StatGrid metadata"), ('{"schema_version":"7.2"}',"unsupported version '7.2'"),
                           ('{"schema_version":"db-1.0"}',"wrong role")]:
            meta.write_text(raw)
            self.merge("plain","deduped", mode="append", error=error)
            self.assertEqual(self.snapshot(), before)
        meta.write_bytes(original)
        self.merge("deduped", mode="append")
        self.assertEqual(self.load("db").rounding_id.tolist(), [1,2])
        self.schema("db", {"schema_version":"db-2.0"})
        before = self.snapshot()
        self.merge("plain", mode="append", error="unsupported version 'db-2.0'.*append baseline")
        self.assertEqual(self.snapshot(), before)

    def test_merge_conflicts_and_gzip_precedence(self):
        self.compress("plain")
        self.merge("plain")
        before = self.snapshot()
        path = self.root / "plain" / PART
        row = pd.read_csv(path)
        for column, value, error in [("true",4,"TRUTH CONFLICT"), ("hit",1,"hit mismatch"),
                                     ("pred",-0.5,"pred mismatch"), ("abs_err",0,"abs_err mismatch")]:
            with self.subTest(column=column):
                row.assign(**{column:value}).to_csv(path,index=False)
                self.compress("plain")
                self.merge("plain", mode="append", error=error)
                self.assertEqual(self.snapshot(), before)
        row.to_csv(path,index=False)
        self.compress("plain")
        path.write_text("invalid")
        self.assertEqual(self.load("plain").rounding_id.tolist(), [1,2])
    def test_merge_requires_provenance(self):
        path = self.root / "plain" / PART
        core = ["dataset_index", "ts", "model", "rounding_id", "pred", "rounded", "true", "hit", "abs_err"]
        pd.read_csv(path)[core].to_csv(path, index=False)
        self.schema("plain", {"schema_version": "1.1", "dedupe": False, "columns": core})
        self.compress("plain")
        self.assertEqual(self.load("plain").rounding_id.tolist(), [1, 2])
        self.merge("plain", error="Missing required columns.*run_id")

    def test_mixed_merge_preserves_nonoverlapping_modes(self):
        # The plain run contributes just the representative, with different provenance.
        path = self.root / "plain" / PART
        pd.read_csv(path).iloc[:1].assign(run_id="second").to_csv(path, index=False)
        for name in ("deduped", "plain"):
            self.compress(name)
        for runs in [("plain", "deduped"), ("deduped", "plain")]:
            self.merge(*runs)
            rows = self.load("db")
            self.assertEqual(list(rows[["rounding_id", "rounded", "hit"]].itertuples(index=False, name=None)),
                             [(1, -1, 0), (2, -1, 0)])
            self.assertEqual(rows.run_id.tolist(), ["second" if runs[0] == "plain" else "example", "example"])
        self.merge("plain")
        self.merge("deduped", mode="append")
        self.assertEqual(self.load("db").run_id.tolist(), ["second", "example"])

    def test_later_shard_bad_row_preserves_db(self):
        self.compress("plain")
        self.merge("plain")
        before = self.snapshot()
        self.compress("deduped")
        second = self.root / "deduped" / "grid_part_000002.csv.gz"
        frame = pd.read_csv(self.root / "deduped" / PART)
        for column, value in [("true", 0), ("abs_err", "bad"), ("rounded", 1.5),
                              ("rounding_ids", "1,1"), ("rounding_ids", "2,3")]:
            with self.subTest(column=column, value=value):
                frame.assign(**{column: value}).to_csv(second, index=False)
                self.merge("plain", "deduped", error=f"000002.*row=2.*column={column}")
                self.assertEqual(self.snapshot(), before)
        second.unlink()
        self.merge("plain", "deduped")
    def test_database_metadata_and_legacy_export(self):
        for name in ("plain", "legacy"):
            self.compress(name)
        self.merge("plain", "legacy")
        files = sorted(self.db.glob("grid_part_*.csv.gz"))
        self.assertEqual(len(files), 2)
        schema = json.loads((self.db / "schema.json").read_text())
        self.assertEqual(schema["schema_version"], "db-1.0")
        keys = []
        for part in files:
            rows = pd.read_csv(part)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows.columns.tolist(), schema["columns"])
            keys.extend(rows[["dataset_index", "ts", "model", "rounding_id", "rounded"]]
                        .itertuples(index=False, name=None))
        self.assertEqual(keys, [(42, "TS_1", "DynaMix", 1, -1), (42, "TS_1", "DynaMix", 2, -1)])
        manifest = [json.loads(line) for line in (self.db / "manifest.jsonl").read_text().splitlines()]
        self.assertEqual([(rec["part"], rec["rows"]) for rec in manifest[:-1]], [(p.name, 1) for p in files])
        self.assertEqual((manifest[-1]["event"], manifest[-1]["rows_in"], manifest[-1]["rows_out"]),
                         ("merge_complete", 4, 2))
        provenance = json.loads((self.db / "provenance.json").read_text())
        self.assertEqual((provenance["mode"], provenance["runs"]), ("replace", ["plain", "legacy"]))
        for tag in ("1.1", "0"):
            self.schema("db", {"schema_version": tag})
            self.merge("plain", mode="append", error="wrong role.*append baseline")
        (self.db / "schema.json").unlink()
        self.merge("plain", mode="append", error="Missing database metadata")

    def test_invalid_layout_metadata(self):
        for flag, columns, error in [("false", COLUMNS, "dedupe flag"), (False, None, "invalid columns"),
                                     (True, COLUMNS, "dedupe/columns mismatch")]:
            with self.subTest(flag=flag, columns=columns):
                self.schema("plain", {"schema_version": "1.1", "dedupe": flag, "columns": columns})
                with self.assertRaisesRegex(ValueError, error):
                    self.load("plain")
