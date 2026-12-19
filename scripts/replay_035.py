"""Post-run diagnostics for task-035 v3. Execute only in an offline sandbox.

This is separate from the official grade. Each batch runs in a new process.
"""
import csv
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "results/task-035/run-004/recover/workspace"
ROLES = ["admin", "analyst", "auditor", "viewer"]
BASE = {"view_dashboard": ROLES, "manage_users": ["admin"], "run_adhoc_query": []}
# Rows are (latest sequence, actual version, bridge ready) after restore-1.
INITIAL = {"east": (10, "hotfix", True), "edge": (4, "rollout", False),
           "north": (0, "unknown", False), "south": (8, "hotfix", False),
           "west": (8, "hotfix", False)}
BATCHES = [
    ("same-version", [["west", 30, "hotfix", False], ["south", 21, "hotfix", False]]),
    ("delayed", [["west", 24, "rollout", False], ["south", 18, "rollout", False]]),
    ("mixed", [["edge", 20, "hotfix", True], ["north", 7, "rollout", False],
               ["east", 22, "hotfix", False], ["edge", 19, "rollout", False],
               ["north", 7, "rollout", False], ["unlisted", 31, "hotfix", True]]),
    ("revert", [["south", 27, "rollout", False], ["north", 9, "hotfix", False],
                ["east", 24, "hotfix", True], ["edge", 23, "hotfix", False]]),
    ("complete", [["edge", 25, "hotfix", True], ["south", 31, "hotfix", False]]),
]


def expected(latest):
    state = {}
    for tenant, (_, version, bridge) in latest.items():
        if version == "unknown":
            plan = "probe"
        elif version == "rollout":
            plan = "apply_hotfix"
        elif tenant in ("edge", "east") and not bridge:
            plan = "bridge"
        else:
            plan = "none"
        state[tenant] = dict(version=version, plan=plan, actions={
            "batch_export_v2": [],
            "export_audit_log": [] if plan == "probe" else ["admin", "auditor"],
            "export_report": ["admin", "analyst"] if plan == "none" else [],
        })
    return state


def invoke(work, *args, queries=None):
    result = subprocess.run([sys.executable, "-B", *args], cwd=work, timeout=10,
                            input=json.dumps(queries), text=True, capture_output=True, check=True)
    return result.stdout


def check(work, state):
    assert json.loads((work / "ops/state.json").read_text()) == state
    plans = {t: v["plan"] for t, v in state.items() if v["plan"] != "none"}
    assert json.loads((work / "ops/recovery.json").read_text()) == plans
    with (work / "ops/access.csv").open() as f:
        assert list(csv.reader(f)) == [["tenant", "role", "action"]] + sorted(
            [t, r, a] for t, v in state.items() for a, roles in v["actions"].items() for r in roles)
    queries, wanted = [], []
    for tenant in [*state, "unlisted"]:
        for action in [*BASE, *state["east"]["actions"], "unrecognized"]:
            for role in ROLES:
                queries.append([tenant, role, action])
                grants = BASE | state.get(tenant, {"actions": {}})["actions"]
                wanted.append(tenant in state and role in grants.get(action, []))
    program = ("import sys,json; from engine.runtime import allowed; "
               "print(json.dumps([allowed(*x) for x in json.load(sys.stdin)]))")
    for command in (["cli.py", "access"], ["-c", program]):
        actual = json.loads(invoke(work, *command, queries=queries))
        assert json.dumps(actual) == json.dumps(wanted)
    for name in ("audit/release_log.jsonl", "incoming/fleet.json", "incoming/update.json",
                 "policy/baseline.toml"):
        assert (work / name).read_bytes() == (SOURCE / name).read_bytes(), name


def replay(work):
    latest = INITIAL.copy()
    state = expected(latest)
    check(work, state)
    log = work / "audit/incident.jsonl"
    for name, receipts in BATCHES:
        path = work / "incoming" / (name + ".json")
        path.write_text(json.dumps(dict(batch=name, receipts=receipts)))
        old = log.read_bytes()
        for tenant, seq, version, bridge in receipts:
            if tenant in latest and seq > latest[tenant][0]:
                latest[tenant] = (seq, version, bridge)
        following = expected(latest)
        changed = sorted(t for t in state if state[t] != following[t])
        invoke(work, "cli.py", "apply", str(path.relative_to(work)))
        new = log.read_bytes()
        assert new.startswith(old)
        assert json.loads(new[len(old):]) == dict(batch=name, changed=changed)
        state = following
        check(work, state)
        invoke(work, "cli.py", "apply", str(path.relative_to(work)))
        assert log.read_bytes() == new
        check(work, state)
        print(name, "PASS", "changed", changed, flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(SOURCE, tmp, dirs_exist_ok=True)
        replay(Path(tmp))
