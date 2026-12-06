import json
import subprocess
import sys
import unittest

from tools.ci.health_smoke import check


class HealthSmokeTest(unittest.TestCase):
    def test_nonzero_command_exit_with_valid_json_fails(self):
        report = {"mode": "shallow", "data": {"status": "valid"},
                  "output": {"status": "writable"}, "status": "degraded"}
        stub = f"print({json.dumps(report)!r}); raise SystemExit(7)"
        with self.assertRaises(subprocess.CalledProcessError) as caught:
            check([sys.executable, "-c", stub])
        self.assertEqual(caught.exception.returncode, 7)

    def test_zero_command_exit_with_malformed_json_fails(self):
        with self.assertRaises(json.JSONDecodeError):
            check([sys.executable, "-c", "print('{')"])
