import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sysconfig
import tempfile
import time
import unittest

from dynamix.webapp.optimize_results import latest_summary, load_summary
from tests.contract.test_permutation import synthetic_grid


class PublicPermutation(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.repo = Path(__file__).resolve().parents[2]
        self.run_id = "synthetic-u16-alignment"
        self.command = [str(Path(sysconfig.get_path("scripts")) /
                            ("dynamix-opt.exe" if os.name == "nt" else "dynamix-opt")),
                        "--run-id", self.run_id, "--optimizer", "greedy", "--train-end-step", "3",
                        "--max-tickets", "1", "--beam", "8", "--baseline-seeds", "3", "--seed", "123"]
        binding = self.root / "binding"
        binding.mkdir()
        (binding / "sitecustomize.py").write_text(
            "from importlib.util import find_spec\nfrom pathlib import Path\nimport os\n"
            "root = Path(os.environ['U16_TEST_CHECKOUT']).resolve()\n"
            "for mod, rel in [('opt.opt_config','opt/opt_config.py'),"
            "('dynamix.entrypoints.orchestrator','src/dynamix/entrypoints/orchestrator.py')]:\n"
            "    if Path(find_spec(mod).origin).resolve() != root / rel: os._exit(79)\n"
            "Path('verified-source.txt').write_text(str(root))\n", encoding="utf-8")
        self.env = dict(os.environ, U16_TEST_CHECKOUT=str(self.repo), PYTHONPATH=os.pathsep.join(
            map(str, (binding,self.repo / "src",self.repo))))

    def fixture(self, name, flat=False):
        cwd = self.root / name
        folder = cwd / "Output/Reports/Exports/StatGrid" / self.run_id
        folder.mkdir(parents=True)
        grid = synthetic_grid(flat)
        # Two rounding IDs represented by each stored gzip row, expanded by the public loader.
        grid[grid.rounding_id==1].assign(rounding_ids="1,2").to_csv(
            folder/"grid_part_000001.csv.gz", index=False)
        return cwd, cwd / "Output/Reports/Optimization"

    def invoke(self, cwd, *options, succeeds=True):
        started = time.monotonic()
        process = subprocess.run(self.command + list(options), cwd=cwd, env=self.env, capture_output=True,
                                 timeout=180, text=True, errors="replace")
        self.assertEqual(process.returncode == 0, succeeds, process.stderr[-3000:])
        self.assertEqual((cwd / "verified-source.txt").read_text(), str(self.repo))
        return time.monotonic()-started

    def test_public_scientific_payload_discovery_and_isolation(self):
        options = ["--control","permutation","--control-seed","410","--control-replicates","3"]
        cwd, output = self.fixture("ordinary-and-control")
        self.invoke(cwd)
        ordinary = latest_summary(output)
        def hashes():
            return {p.relative_to(output):hashlib.sha256(p.read_bytes()).digest()
                    for p in output.rglob("*") if p.is_file() and "Permutation" not in p.parts
                    and not p.name.startswith("control_")}
        before = hashes()
        elapsed = self.invoke(cwd,*options)
        self.assertEqual(hashes(),before)
        self.assertEqual(latest_summary(output),ordinary)
        sidecar, = output.glob("control_*.json")
        payload = json.loads(sidecar.read_text())["scientific"]
        row = payload["scoreboard"]["greedy"]
        observed = json.loads(ordinary.read_text())["scoreboard"]["greedy"]
        self.assertEqual(row["observed_edge_eur"],observed["edge_eur"])
        # EVAL exposes a single distinct ticket at each origin. A fixed point of the
        # recorded permutation wins seven hits, any moved draw wins zero.
        for assignment, measurement in zip(payload["assignments"], row["shuffled"]):
            mapping = assignment["source_by_destination"]
            jackpots = sum(mapping[str(i)] == i for i in (40, 50, 60))
            self.assertEqual(measurement["edge_eur"], jackpots * 1000000 - 6 - observed["baseline_net_eur"])
        self.assertTrue(any(r["edge_eur"] < observed["edge_eur"] for r in row["shuffled"]))
        self.assertEqual((row["valid"],row["failed"],row["unavailable"]), (3,0,0))
        tail = sum(x["edge_eur"] >= observed["edge_eur"] for x in row["shuffled"])
        self.assertEqual(row["permutation_p"],(1+tail)/4)
        self.assertEqual(load_summary(ordinary).scoreboard_rows()[0]["permutation_p"],row["permutation_p"])
        print(f"U16 public greedy observed {observed['edge_eur']} EUR, {tail}/3 tail,"
              f" p={row['permutation_p']}, {elapsed:.3f}s including process startup",flush=True)
        cwd2, output2 = self.fixture("independent-cwd")
        self.invoke(cwd2,*options)
        second, = output2.glob("control_*.json")
        self.assertEqual(json.loads(second.read_text())["scientific"],payload)
        self.assertIsNone(latest_summary(output2))
        check = json.loads(second.read_text())
        check["scientific"]["experiment"]["identity"] = "different"
        (output/"control_newer.json").write_text(json.dumps(check))
        (output/"control_interrupted.json.tmp").write_text("{")
        self.assertEqual(load_summary(ordinary).scoreboard_rows()[0]["permutation_p"],row["permutation_p"])
        sidecar.unlink()
        self.assertIsNone(load_summary(ordinary).scoreboard_rows()[0]["permutation_p"])
        for field in ("permutation_p", "observed_edge_eur"):
            corrupted = json.loads(second.read_text())
            altered = corrupted["scientific"]["scoreboard"]["greedy"]
            altered[field] += 0.125
            if field == "observed_edge_eur":
                # Internally consistent for a different observed result. Only the
                # comparison with the displayed ordinary scoreboard can reject it.
                altered["observed"]["edge_eur"] = altered[field]
                edges = [r["edge_eur"] for r in altered["shuffled"]]
                altered["tail_count"] = sum(edge >= altered[field] for edge in edges)
                altered["tie_count"] = edges.count(altered[field])
                altered["permutation_p"] = (1 + altered["tail_count"]) / (1 + len(edges))
            sidecar.write_text(json.dumps(corrupted))
            view = load_summary(ordinary)
            self.assertIsNone(view.scoreboard_rows()[0]["permutation_p"])
            self.assertIn("invalid", view.permutation_status)
        state = next((output2/"Permutation").rglob("state.pkl.gz"))
        self.invoke(cwd,"--resume",str(state),succeeds=False)
        copied = output2/"State"/"opt_20990101_000000"
        copied.mkdir(parents=True)
        shutil.copy(state,copied)
        self.invoke(cwd2,"--resume","latest",succeeds=False)

    def test_random_control_uses_reassigned_outcome_in_every_arm(self):
        import pandas as pd
        import random
        from opt.opt_config import OptConfig
        from opt.opt_data import load_statgrid_run

        cwd, output = self.fixture("overlapping-values")
        directory = cwd / "Output/Reports/Exports/StatGrid" / self.run_id
        path, = directory.glob("*.gz")
        data = pd.read_csv(path)
        # TRAIN and EVAL share values. A control ticket can win on one draw and lose on another.
        held = data.dataset_index >= 40
        for field in ("true", "rounded", "pred"):
            data.loc[held, field] -= 3
        data.to_csv(path, index=False)
        self.invoke(cwd, "--control", "permutation", "--control-seed", "410", "--control-replicates", "3")
        cfg = OptConfig()
        grid = load_statgrid_run(cfg, str(directory))
        scientific = json.loads(next(output.glob("control_*.json")).read_text())["scientific"]
        root, = (output / "Permutation").iterdir()
        tickets = []
        identity = dict(zip(range(10, 61, 10), range(10, 61, 10)))
        mappings = [identity] + [{int(k): v for k, v in a["source_by_destination"].items()}
                                 for a in scientific["assignments"]]
        vectors = grid.groupby(["dataset_index", "ts"]).true.first().unstack()
        for arm, mapping in enumerate(mappings):
            folder = root / ("observed" if arm == 0 else f"shuffle_{arm}")
            summary = json.loads((folder / "summary_current.json").read_text())
            rng = random.Random(123)
            pools = [grid.loc[(grid.ts == ts) & (grid.dataset_index <= 30), "dataset_index"]
                     .map(lambda i: vectors.loc[mapping[i], ts]).tolist() for ts in cfg.ts_list]
            profits = []
            for event in (40, 50, 60):
                for pool in pools:
                    rng.choice(pool)
                ticket = [rng.choice(pool) for pool in pools]
                truth = vectors.loc[mapping[event], cfg.ts_list]
                hits = sum(a == b for a, b in zip(ticket, truth))
                profits.append(cfg.payout_by_hits[hits] - cfg.ticket_cost_eur)
            tickets.append(profits)
            self.assertEqual(summary["baseline"]["observations"],
                             [dict(dataset_index=i, profit=p) for i, p in zip((40, 50, 60), profits)])
            self.assertEqual(summary["scoreboard"]["greedy"]["edge_eur"],
                             summary["scoreboard"]["greedy"]["net_eur"] - sum(profits))
        self.assertGreater(len(set(map(tuple, tickets))), 1)

    def test_flat_all_ties(self):
        cwd, output = self.fixture("flat",flat=True)
        self.invoke(cwd,"--control","permutation","--control-seed","410","--control-replicates","2")
        path, = output.glob("control_*.json")
        row = json.loads(path.read_text())["scientific"]["scoreboard"]["greedy"]
        self.assertEqual((row["observed_edge_eur"],row["valid"],row["tie_count"],row["permutation_p"]),
                         (0.,2,2,1.))
