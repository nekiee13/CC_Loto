"""Map all baseline Python modules to an audit feature or explicit auxiliary role."""

import csv
from pathlib import Path


AUDIT = Path(__file__).resolve().parents[1]
NODES = AUDIT / "evidence" / "module_graph_nodes.csv"
TESTS = AUDIT / "evidence" / "module_test_map.csv"
OUTPUT = AUDIT / "evidence" / "module_feature_trace.csv"


def feature(module: str, component: str) -> tuple[str, str]:
    if component == "verification":
        return "Verification", "AR-Q03"
    if component == "auxiliary tools":
        return "Auxiliary QA/maintenance", "none (outside product requirements)"
    if component == "optimizer":
        return "Portfolio optimization / ticket forecast", "AR-F04; AR-F05"
    if component == "webapp":
        return "Web controls", "AR-F07"
    if component == "backtest and StatGrid":
        return "Backtest / checkpoint", "AR-F03; AR-F06"
    if module.endswith("data_utils"):
        return "CSV intake", "AR-F01"
    if module.endswith("candidate_grid"):
        return "Candidate grid", "AR-F03"
    if module.endswith("constants"):
        return "Runtime configuration", "AR-Q04"
    if component == "forecast/data core":
        return "Forecast models and display", "AR-F02"
    if module.endswith("entrypoints.run_cli"):
        return "Forecast command", "AR-F02; AR-F08"
    if module.endswith("entrypoints.orchestrator"):
        return "Optimization / ticket command", "AR-F04; AR-F05; AR-F08"
    if module.endswith("entrypoints.stat_report"):
        return "Checkpoint report command", "AR-F06; AR-F08"
    if module.endswith("entrypoints.gui"):
        return "Tk controls", "AR-F07"
    if component == "application entry points":
        return "Package entry infrastructure", "AR-F08"
    if module == "run_tests":
        return "Native test runner", "AR-Q03"
    if module in {"app", "gui"}:
        return "Graphical entry shim", "AR-F07"
    if module in {"run_cli", "orchestrator", "stat", "stat_report"}:
        return "Console entry shim", "AR-F08"
    raise ValueError(f"unclassified module: {module} ({component})")


def main() -> None:
    with NODES.open(newline="", encoding="utf-8") as stream:
        nodes = list(csv.DictReader(stream))
    with TESTS.open(newline="", encoding="utf-8") as stream:
        tests = {row["module"]: row for row in csv.DictReader(stream)}
    if len(nodes) != 110 or len({row["module"] for row in nodes}) != 110:
        raise ValueError("module inventory is not the frozen 110-module set")

    rows = []
    for node in nodes:
        label, requirement = feature(node["module"], node["component"])
        test = tests.get(node["module"])
        rows.append({
            "module": node["module"], "file": node["file"],
            "component": node["component"], "feature": label,
            "requirement": requirement,
            "mapping_basis": "component/path classification; inferred, not dynamic coverage",
            "test_mapping": (test["identified_test_files"] if test and test["identified_test_files"] else
                             ("native test module" if node["component"] == "verification"
                              else "no direct static test mapping")),
        })

    with OUTPUT.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    auxiliary = [row for row in rows if row["component"] == "auxiliary tools"]
    unmapped = [row for row in rows if row["test_mapping"] == "no direct static test mapping"]
    print(f"modules={len(rows)} feature_mapped={sum(bool(r['feature']) for r in rows)} "
          f"auxiliary_without_product_requirement={len(auxiliary)} "
          f"without_direct_static_test_map={len(unmapped)} output={OUTPUT}")


if __name__ == "__main__":
    main()
