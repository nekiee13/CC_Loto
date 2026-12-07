import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from dynamix.domain import TS_VALUE_DOMAINS
from opt.opt_config import OptConfig
from opt.opt_engine import _clamp_candidate_value


class OptimizerDomainTests(unittest.TestCase):
    def test_all_defaults_match(self):
        self.assertEqual(OptConfig().ts_value_domains, TS_VALUE_DOMAINS)

    def test_one_sided_drift_fails_default_contract(self):
        with patch.dict(TS_VALUE_DOMAINS, {"TS_6": (1, 11)}):
            with self.assertRaises(AssertionError):
                self.test_all_defaults_match()

    def test_configured_candidate_domain(self):
        cfg = OptConfig(ts_value_domains={**TS_VALUE_DOMAINS, "TS_6": (3, 8)})
        self.assertEqual(_clamp_candidate_value(cfg, "TS_6", 12), 8)
        self.assertEqual(_clamp_candidate_value(cfg, "TS_6", 1), 3)

    def test_config_is_standalone(self):
        root = Path(__file__).resolve().parents[2]
        script = """
import sys
sys.path.insert(0, sys.argv[1])
from opt.opt_config import OptConfig
assert OptConfig().clamp_value("TS_7", 50) == 12
assert not any(k.split(".")[0] == "dynamix" for k in sys.modules)
"""
        subprocess.run([sys.executable, "-ISB", "-c", script, str(root)], check=True)
