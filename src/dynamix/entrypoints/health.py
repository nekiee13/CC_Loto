"""Installed runtime diagnostics command."""

import argparse
import sys

from dynamix.health import build_health_report, serialize_health_report


def _text(report):
    lines = [f"Forecast capability: {report['forecast_capability']}  |  Health: {report['status']}",
             f"Python: {report['python']['version']} ({report['python']['platform']}, {report['python']['environment']})"]

    def describe(label, item):
        details = [item["status"]]
        if "shape" in item:
            rows, columns = item["shape"]
            details.append(f"{rows} rows, {columns} columns")
        if "domain_valid" in item:
            details.append("draw values valid" if item["domain_valid"] else "validation failed")
        for field in ("version", "device", "reason", "next_step"):
            if item.get(field):
                details.append(item[field])
        lines.append(f"{label}: " + "  ".join(details))

    describe("Package", report["package"])
    for name, result in report["core"].items():
        describe(name, result)
    for name, result in report["optional"].items():
        describe(name, result)
    for name in ("data", "device", "output"):
        describe(name.title(), report[name])
    for family, result in report.get("probes", {}).items():
        for model, outcome in result["models"].items():
            describe(f"{family} / {model}", outcome)
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Diagnose the DynaMix runtime.")
    parser.add_argument("--json", action="store_true", help="write one JSON report")
    parser.add_argument("--deep", action="store_true", help="run bounded synthetic forecasts")
    args = parser.parse_args(argv)
    report = build_health_report(deep=args.deep)
    if args.json:
        sys.stdout.buffer.write(serialize_health_report(report))
    else:
        print(_text(report))
    return 2 if report["status"] == "fatal" else 0


if __name__ == "__main__":
    raise SystemExit(main())
