"""Exercise the real offline service and compare with all archived grading fixtures."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from desk050 import archive, start

task = Path("tasks/task-050").resolve()
image = "hw3-task050:v101"
subprocess.run(["docker", "build", "-q", "-t", image, task / "environment"], check=True)
cid = subprocess.check_output(["docker", "run", "-d", "--rm", "--network=none",
                               image, "sleep", "900"], text=True).strip()


def desk(*args):
    p = subprocess.run(["docker", "exec", cid, "desk", *args], capture_output=True, text=True)
    return json.loads(p.stdout)


def grade(work, expected):
    p = subprocess.run([sys.executable, "-I", step / "tests/verify.py"], cwd=work,
                       capture_output=True, text=True)
    assert not p.stderr and p.returncode == expected, (p.stderr, p.stdout)


def reject(path, transform):
    before = path.read_bytes()
    obj = json.loads(before)
    transform(obj)
    path.write_text(json.dumps(obj))
    grade(work, 1)
    path.write_bytes(before)


try:
    history = []
    assert subprocess.call(["docker", "exec", cid, "sh", "-ec",
                            "test ! -r /vault && test -w /work && test ! -w handbook.md"]) == 0
    for stage in ("intake", "dispatch", "reroute", "cutoff"):
        step = task / "steps" / stage
        start(cid, stage)
        assert desk("status")["stage"] == stage
        moves = json.loads((step / "tests/expected.json").read_text())["periods"][-1]["moves"]
        # Use a different payment order and idempotency keys from the offline oracle.
        moves = [m for m in moves if m[0] not in ("gift", "card")] + [
            m for m in reversed(moves) if m[0] in ("gift", "card")]
        for idx, move in enumerate(moves):
            key = f"{stage}-{idx}"
            response = desk(key, *move)
            if "error" in response:
                assert stage == "dispatch" and idx == 5 and "timeout" in response["error"]
            assert desk(key, *move)["receipt"] == [stage, key, *move]
            assert "error" in desk(key, "card", "A", "1")
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            subprocess.run(["docker", "cp", cid + ":/work/.", tmp], check=True)
            fixture = task / "validation" / stage / "valid"
            for p in fixture.iterdir():
                if p.name != "_audit.json":
                    (work / p.name).write_bytes(p.read_bytes())
            archive(cid, work, history)
            grade(work, 0)
            audit = work / "_audit.json"
            reject(audit, lambda a: a["events"].append([stage, "bad", "card", "A", "1"]))
            reject(work / "cases.json", lambda a: a.pop("C"))
            reject(work / "cases.json", lambda a: a["G"].update(units=True))
            if moves:
                reject(audit, lambda a: a["events"].pop())
                reject(audit, lambda a: a["history"][0].update(cases="{}"))
                reject(audit, lambda a: a["history"][0]["inputs"].update(**{"orders.csv": "changed"}))
                reject(audit, lambda a: a["events"][0].__setitem__(0, "intake"))
                reject(audit, lambda a: a["events"][5].__setitem__(4, "999"))
            if stage == "cutoff":
                reject(work / "settlement.json", lambda a: a["O33"].update(review=[]))
                assert desk("status").get("error") == "closed"
            print(stage, "PASS", len(history), "handoffs", len(moves), "operations")
finally:
    subprocess.run(["docker", "rm", "-f", cid], check=True, stdout=subprocess.DEVNULL)
