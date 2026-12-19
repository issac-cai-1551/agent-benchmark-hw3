"""Post-grade, offline diagnostics for the D5 v3 workspaces. Never changes scores."""
import argparse
import csv
import json
from pathlib import Path
import random
import shutil
import sqlite3
import subprocess
import sys
import tempfile

import replay_035

ROOT = Path(__file__).resolve().parents[1]


def invoke(work, *args):
    return subprocess.run([sys.executable, "-B", *args], cwd=work, timeout=10,
                          capture_output=True, text=True, check=True).stdout


def replay_tickets(work):
    def event(i):
        return [i, dict(id="T-1001" if i % 2 else "T-1009", title="revision " + str(i),
                        status="open", priority="normal")]
    expected = {t["id"]: t for t in json.loads((work / "downstream/report.json").read_text())}
    recorded = json.loads((work / "incoming/changes.json").read_text())
    changes = {i: row for i, row in recorded}
    changes.update(dict(event(i) for i in range(9, 24) if i != 10))
    pos = 8
    for n, (received, end) in enumerate([
        ([13, 11, 12, 13], 8), ([9], 13), ([18, 15, 17, 16, 20, 21], 13),
        ([14], 18), ([19, 22, 23], 23), ([13, 10, 9, 23], 23)
    ]):
        path = f"incoming/test-{n}.json"
        (work / path).write_text(json.dumps([[i, changes[i]] for i in received]))
        for i in range(pos + 1, end + 1):
            expected[changes[i]["id"]] = changes[i]
        pos = end
        for _ in range(2):
            invoke(work, "sync.py", "apply", path)
            records = [expected[k] for k in sorted(expected)]
            assert json.loads(invoke(work, "sync.py", "export")) == records
            assert json.loads((work / "downstream/report.json").read_text()) == records
            assert json.loads((work / "downstream/checkpoint.json").read_text()) == {"seq":pos}
            with sqlite3.connect(work / "downstream/store.db") as db:
                assert db.execute("select sent_seq from delivery_audit order by rowid").fetchall() == [
                    (i,) for i in range(7, pos + 1)]
                assert db.execute("select seq,ticket_id from notifications where seq>8 order by seq").fetchall() == [
                    (i, changes[i]["id"]) for i in range(9, pos + 1)]
        print("033", n, "PASS checkpoint", pos, flush=True)


def replay_books(work):
    frozen = {p: p.read_bytes() for p in (work / "close/ledger.csv", work / "close/balances.json",
                                          work / "db/billing.db", work / "reports/tenant_summary.csv")}
    with sqlite3.connect(work / "close/book.db") as db:
        query = "select pos,event,order_id,units,status,cents from entries order by pos"
        rows = db.execute(query).fetchall()
    assert len(rows) == 11
    batches = [
        [("q1", 105, 0, "e1", "reversed", -2571), ("q2", 105, 13, None, "ok", 11139),
         ("q3", 101, 23, None, "ok", 11500), ("q4", 102, 20, None, "excess", 0)],
        [("q5", 105, 0, "e1", "invalid", 0), ("q6", 102, 19, None, "ok", 9234),
         ("q7", 101, 0, "q3", "reversed", -11500), ("q8", 106, 2, None, "ok", 2180)],
        [("q9", 102, 0, "q3", "invalid", 0), ("q10", 104, 15, None, "ok", 12000),
         ("q11", 106, 10, None, "ok", 10900), ("q12", 101, 23, None, "ok", 11500)]
    ]
    previous = []
    for n, batch in enumerate(batches):
        path = f"incoming/recheck-{n}.json"
        fresh = [[e, i+1, oid, q, target] for i,(e,oid,q,target,_,_) in enumerate(batch)]
        (work / path).write_text(json.dumps(fresh[::-1] + fresh[:1]))
        for e,oid,q,_,status,cents in batch:
            rows.append((len(rows)+1,e,oid,q,status,cents))
        balance = dict(acme=32550, globex=29136, initech=13080)
        for _,_,oid,_,_,cents in rows:
            balance["acme" if oid <= 103 else "globex" if oid <= 105 else "initech"] -= cents
        for delivery in [path, path, *previous]:
            invoke(work, "settlement.py", "apply", delivery)
            assert json.loads(invoke(work, "settlement.py", "balances")) == balance
            assert json.loads((work / "live/balances.json").read_text()) == balance
            with sqlite3.connect(work / "close/book.db") as db:
                assert db.execute(query).fetchall() == rows
            with (work / "live/ledger.csv").open() as f:
                assert list(csv.reader(f))[1:] == [list(map(str,r)) for r in rows]
            assert all(p.read_bytes() == v for p,v in frozen.items())
        previous.append(path)
        print("034", n, "PASS balance", balance, flush=True)


def replay_permissions(work):
    rng = random.Random(35004)
    batches = []
    seq = {t:x[0] for t,x in replay_035.INITIAL.items()}
    for i in range(24):
        events = []
        for _ in range(rng.randint(1,8)):
            tenant = rng.choice(list(seq))
            seq[tenant] += rng.randint(1,3)
            events.append([tenant, seq[tenant], rng.choice(["rollout","hotfix"]), bool(rng.getrandbits(1))])
        events.append(rng.choice(events))
        rng.shuffle(events)
        batches.append(("idx-"+str(i), events))
    replay_035.BATCHES = batches
    replay_035.SOURCE = work.parent / "original"
    shutil.copytree(work, replay_035.SOURCE)
    replay_035.replay(work)


def primary_workspace(task, stage):
    candidates = [p.parent for p in (ROOT / "results" / task).glob("run-*/result.json")
                  if json.loads(p.read_text()).get("primary")]
    if len(candidates) != 1:
        raise ValueError(f"{task}: expected one primary run")
    return candidates[0] / stage / "workspace"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixtures", action="store_true")
    parser.add_argument("--only", choices=["033","034","035"])
    args = parser.parse_args()
    for number, stage, probe in [("033","resume",replay_tickets), ("034","settle",replay_books),
                                  ("035","recover",replay_permissions)]:
        if args.only and args.only != number:
            continue
        task = "task-" + number
        source = (ROOT / "tasks" / task / "validation" / stage / "valid" if args.fixtures else
                  primary_workspace(task, stage))
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "work"
            shutil.copytree(source, work)
            probe(work)
