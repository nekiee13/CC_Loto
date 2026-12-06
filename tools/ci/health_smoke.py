"""Run the installed shallow CLI with disposable, valid input in the core CI matrix."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sysconfig
import tempfile


def check(command=None):
    if command is None:
        cli = shutil.which("dynamix-health", path=sysconfig.get_path("scripts"))
        if cli is None:
            raise FileNotFoundError("The active Python installation has no dynamix-health console script.")
        command = [cli, "--json"]
    with tempfile.TemporaryDirectory(prefix="dynamix-health-ci-") as work:
        root = Path(work)
        draws = root / "synthetic.csv"
        draws.write_text(
            "Date,TS_1,TS_2,TS_3,TS_4,TS_5,TS_6,TS_7\n"
            + "01/01/2026,1,2,3,4,5,1,2\n" * 200,
            encoding="utf-8",
        )
        output = root / "output"
        output.mkdir()
        env = dict(os.environ, DYNAMIX_DATA_FILE=str(draws), DYNAMIX_OUTPUT_DIR=str(output),
                   DYNAMIX_MODEL_CACHE_DIR=str(root / "cache"))
        result = subprocess.run(command, cwd=root, env=env, stdout=subprocess.PIPE,
                                check=True, timeout=30)
        report = json.loads(result.stdout)
        if (report["mode"] != "shallow" or report["data"]["status"] != "valid"
                or report["output"]["status"] != "writable" or report["status"] not in {"healthy", "degraded"}):
            raise ValueError("Expected a usable shallow report for valid input and writable output.")
        print(f"Installed dynamix-health --json exited 0; parsed {report['status']} shallow report.")


if __name__ == "__main__":
    check()
