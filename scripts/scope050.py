"""Compare submitted handoffs with two time windows, without modifying scores."""
import csv
import json
from pathlib import Path
import sys

root = Path("tasks/task-050/steps")
for run in sys.argv[1:] or ["run-001","run-002","run-003"]:
    previous = {}
    folder = Path("results/task-050") / run
    for line in (folder / "verifier.txt").read_text().splitlines():
        stage, rc, checks = line.split(" ", 2)
        step = folder / stage / "workspace"
        spec = json.loads((root / stage / "tests/expected.json").read_text())["periods"][-1]
        cases = json.loads((step / "cases.json").read_text())
        with (step / "ledger.csv").open() as f:
            paid = {r["line"]: [int(r["card"]), int(r["gift"])] for r in csv.DictReader(f)}
        mismatches = {"cumulative": [], "shift": []}
        current = {}
        for key, expected in spec["cases"].items():
            current[key] = [expected["units"], *spec["ledger"][key]]
            shift = [a-b for a,b in zip(current[key], previous.get(key, [0]*3))]
            actual = [cases[key]["units"], *paid[key]]
            for label, target in [("cumulative", current[key]), ("shift", shift)]:
                if actual != target:
                    mismatches[label].append(key)
        state = [k for k,v in cases.items() if any(v[x] != spec["cases"][k][x] for x in ("state","sku"))]
        print(run, stage, "different lines", mismatches, "state/sku", state,
              "failed checks", [k for k,v in json.loads(checks).items() if not v])
        previous = current
