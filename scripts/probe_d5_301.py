"""Offline regression checks on disposable copies of the original v3 submissions."""
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile

from audit_d5 import grade, require

TICKETS = {
    "ignore-ack": [('if next_seq not in notification_seqs:', 'if True:')],
    "ignore-priority-only": [('priority = excluded.priority,',
        'priority = CASE WHEN tickets.title=excluded.title THEN tickets.priority ELSE excluded.priority END,')],
    "skip-all": [('if seq <= checkpoint:', 'if True:')],
}
BOOKS = {
    "prior-only": [('ordered_batch = sorted', 'before = seen_events.copy()\n    ordered_batch = sorted'),
                   ('target_info = seen_events.get', 'target_info = before.get')],
    "cross-order": [('and target_info["order_id"] == order_id', 'and True')],
    "wrong-rejection": [('status = "excess"', 'status = "missing"')],
    "unsorted": [('sorted(batch, key=lambda row: row[1])', 'list(batch)')],
}


def replay_first(step, previous, work):
    # Recreate the actual 5/6 boundary, without any post-import database state.
    with tempfile.TemporaryDirectory() as tmp:
        fresh = Path(tmp) / "workspace"
        shutil.copytree(previous, fresh)
        subprocess.run(["sh", (step / "workdir/setup.sh").resolve()], cwd=fresh,
                       env=dict(os.environ, D5_WORK=str(fresh)), check=True, timeout=10)
        shutil.copy2(work / "sync.py", fresh)
        checkpoint = fresh / "downstream/checkpoint.json"
        with sqlite3.connect(fresh / "downstream/store.db") as db:
            require(json.loads(checkpoint.read_text()) == {"seq": 5}, "initial cursor")
            require(db.execute("select max(seq) from notifications").fetchone() == (6,), "delivery")
            for _ in range(2):
                subprocess.run([sys.executable, "-B", "sync.py", "apply", "incoming/changes.json"],
                               cwd=fresh, check=True, timeout=10)
                require(json.loads(checkpoint.read_text()) == {"seq": 8}, "recovered cursor")
                require(db.execute("select sent_seq from delivery_audit order by rowid").fetchall()
                        == [(7,), (8,)], "unexpected side effects")
        require(json.loads((fresh / "downstream/report.json").read_text()) ==
                json.loads((work / "downstream/report.json").read_text()), "recovered report")
        print("033 compat replay x2: checkpoint 5 -> 8, new notifications [7, 8]", flush=True)


def probe(task, run, stage, prior, file, variants):
    root = Path("results") / task / run
    step = Path("tasks") / task / "steps" / stage
    previous = (root / prior / "workspace").resolve()
    for name, edits in {"original": [], **variants}.items():
        with tempfile.TemporaryDirectory() as tmp:
            work = shutil.copytree(root / stage / "workspace", Path(tmp) / "work")
            if file == "sync.py" and not edits:
                replay_first(step, previous, work)
            code = (work / file).read_text()
            for before, after in edits:
                require(code.count(before) == 1, name)
                code = code.replace(before, after)
            (work / file).write_text(code)
            proc = grade(step, work, str(previous))
            checks = json.loads(proc.stdout)
            failed = [k for k, ok in checks.items() if not ok]
            require(not proc.stderr and proc.returncode == int(bool(edits))
                    and failed == (["transition"] if edits else []), (name, proc.stderr, checks))
            print(task, name, "REJECT transition" if edits else "PASS", flush=True)


if __name__ == "__main__":
    probe("task-033", "run-004", "resume", "compat", "sync.py", TICKETS)
    probe("task-034", "run-005", "settle", "close", "settlement.py", BOOKS)
