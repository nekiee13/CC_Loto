"""Verify packaged evidence for the synthetic detector experiment offline."""
from datetime import datetime
import hashlib
import json
from pathlib import Path

import opt


VERSION = "U14-economic-v1"
PROFILE = "naive-last + naive-freq, greedy, one EUR2 ticket, 20 TRAIN and 24 EVAL draws"
ROOT = Path(__file__).resolve().parent
EVIDENCE = ROOT / "calibration_evidence"


def source_manifest():
    """Enumerate installed product Python sources, normalizing checkout line endings."""
    manifest = {}
    for package, root in (("dynamix", ROOT), ("opt", Path(opt.__file__).resolve().parent)):
        for path in sorted(root.rglob("*.py"), key=lambda p: p.relative_to(root).as_posix()):
            name = package + "/" + path.relative_to(root).as_posix()
            payload = path.read_bytes().replace(b"\r\n", b"\n")
            manifest[name] = hashlib.sha256(payload).hexdigest()
    return manifest


def instrument_status():
    status = dict(suite=VERSION, tested_profile=PROFILE, state="unavailable", last_pass=None,
                  power_report="docs/detector_power.md")
    try:
        record = json.loads((EVIDENCE / "pair.json").read_text(encoding="utf-8"))
        if record["suite"] != VERSION or record["tested_profile"] != PROFILE:
            return dict(status, state="profile mismatch")
        if record["sources"] != source_manifest():
            return dict(status, state="stale")
        report = (EVIDENCE / "detector_power.md").read_bytes().replace(b"\r\n", b"\n")
        if record["power_sha256"] != hashlib.sha256(report).hexdigest():
            return dict(status, state="stale")
        outcomes = []
        for arm, weight in (("fair", 1), ("plant", 10)):
            observation = record[arm]
            row = observation["greedy"]
            if (observation["weight"] != weight or observation["history_length"] != 200
                    or observation["seed"] != 14001 or (weight == 10 and observation["inclusions"] != 200)
                    or row["sample_status"] != "valid" or row["exposure"] != "matched"
                    or row["actual_tickets"] != 24 or row["evaluated_draws"] != 24
                    or row["verdict"] not in {"NO_EDGE", "UNCERTAIN", "WEAK_EDGE", "ROBUST_EDGE"}):
                return status
            detected = row["verdict"] in {"WEAK_EDGE", "ROBUST_EDGE"}
            if observation["detected"] is not detected:
                return status
            outcomes.append(detected)
        when = datetime.fromisoformat(record["completed_at_utc"])
        if when.utcoffset() is None or when.utcoffset().total_seconds() != 0:
            return status
        if outcomes != [False, True]:
            return dict(status, state="pair failed", evidence_date=when.date().isoformat())
        return dict(status, state="passed", last_pass=when.date().isoformat())
    except (OSError, KeyError, ValueError, TypeError):
        return status


if __name__ == "__main__":
    print(json.dumps(instrument_status(), indent=2))
    print("Installed report:", EVIDENCE / "detector_power.md")
