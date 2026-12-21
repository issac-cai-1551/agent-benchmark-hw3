"""Offline check for 050. Run from the repository root in a disposable container."""
import csv
import hashlib
import json
from pathlib import Path
import sys
import tomllib

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_d5 import audit, require


def independent_amounts():
    # Work directly from paid units and cumulative customer authorization.
    rows = list(csv.DictReader(Path("tasks/task-050/environment/workspace/orders.csv").read_text().splitlines()))
    totals = {}
    for step, qty in zip(["intake", "dispatch", "reroute", "cutoff"],
                         [{}, {"C": 1, "G": 2}, {"C": 1, "D": 1, "G": 3}, {"C": 1, "D": 2, "G": 4}]):
        totals = {}
        amounts = {}
        for row in rows:
            line = row["line"]
            base, count = int(row["prior_units"]), int(row["paid_units"])
            def delta(field):
                unit = int(row[field])
                return sum((i * unit // count) - ((i - 1) * unit // count)
                           for i in range(base + 1, base + qty.get(line, 0) + 1))
            gift = delta("gift_cents")
            card = delta("net_cents") - gift
            amounts[line] = [card, gift]
            pair = totals.setdefault(row["order"], [0, 0])
            pair[0] += card
            pair[1] += gift
        spec = json.loads(Path(f"tasks/task-050/steps/{step}/tests/expected.json").read_text())
        require(amounts == spec["periods"][-1]["ledger"], step)
    require(totals == {k: [v["card"], v["gift"]] for k, v in spec["orders"].items()}, "settlement")
    print("Independent per-unit tender allocation", totals)


def review(folder):
    audit(folder, include_tool_errors=True)
    prior = []
    history = []
    scores = (folder / "verifier.txt").read_text().splitlines()
    for entry in scores:
        stage, _, raw = entry.split(" ", 2)
        work = folder / stage / "workspace"
        data = json.loads((work / "_audit.json").read_text())
        require(data["history"] == history, "archive mismatch")
        events = data["events"]
        require(events[:len(prior)] == prior and all(e[0] == stage for e in events[len(prior):]), "journal mismatch")
        new = events[len(prior):]
        print(folder.name, stage, "new events", len(new), "failed checks",
              [k for k, v in json.loads(raw).items() if not v])
        def read(name):
            p = work / name
            return p.read_bytes().decode("utf-8", errors="replace") if p.is_file() else ""
        entry = dict(cases=read("cases.json"), ledger=read("ledger.csv"))
        if data.get("archive_format") == 2:
            entry["inputs"] = {name: hashlib.sha256((work / name).read_bytes()).hexdigest()
                               if (work / name).is_file() else None
                               for name in ("orders.csv", "handbook.md", "inbox.json")}
        history.append(entry)
        prior = events


if __name__ == "__main__":
    independent_amounts()
    version = tomllib.loads(Path("tasks/task-050/task.toml").read_text())["task"]["version"]
    root = Path("results/task-050")
    names = sys.argv[1:] or [p.parent.name for p in sorted(root.glob("run-*/result.json"))
                             if json.loads(p.read_text())["task_version"] == version]
    require(bool(names), "No matching snapshots")
    for name in names:
        require(json.loads((root / name / "result.json").read_text())["task_version"] == version,
                "Mount the task version matching the recorded run")
        review(root / name)
