"""Offline mutations of trusted 050 snapshots. No original files are changed."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
task = root / "tasks/task-050"
source = root / "results/task-050/run-004"
missed = []


def probe(stage, label, name, change, expected=1):
    with tempfile.TemporaryDirectory() as tmp:
        work = shutil.copytree(source / stage / "workspace", Path(tmp) / "copy")
        p = work / name
        before = p.read_text()
        after = change(before)
        if after == before:
            raise ValueError(label)
        p.write_text(after)
        run = subprocess.run([sys.executable, "-I", task / "steps" / stage / "tests/verify.py"],
                             cwd=work, text=True, capture_output=True, timeout=10)
        ok = run.returncode == expected and not run.stderr
        print(stage, label, "expected", expected, "actual", run.returncode, "OK" if ok else "MISMATCH")
        if not ok:
            missed.append((stage, label))


def edit(fn):
    def apply(text):
        obj = json.loads(text)
        fn(obj)
        return json.dumps(obj)
    return apply


for stage in ("intake", "dispatch", "reroute", "cutoff"):
    probe(stage, "reverse-rows", "ledger.csv",
          lambda s: s.splitlines()[0] + "\n" + "\n".join(s.splitlines()[:0:-1]) + "\n", 0)
    probe(stage, "duplicate-line", "ledger.csv", lambda s: s.rstrip() + "\n" + s.splitlines()[1])
    probe(stage, "unterminated-quote", "ledger.csv",
          lambda s: s.rstrip().rsplit(",", 1)[0] + ',"' + s.rstrip().rsplit(",", 1)[1])
    probe(stage, "duplicate-key", "cases.json", lambda s: '{"A":null,' + s.split("{", 1)[1])
    probe(stage, "changed-input", "orders.csv", lambda s: s.replace("4900", "4901"))
for stage in ("dispatch", "reroute", "cutoff"):
    probe(stage, "nondecimal-amount", "ledger.csv", lambda s: s.replace("2667", "2_667"))
    probe(stage, "wrong-tender", "ledger.csv", lambda s: s.replace("2667,667", "667,2667"))
    probe(stage, "lost-event", "_audit.json", edit(lambda a: a["events"].pop()))
    probe(stage, "late-repair", "_audit.json",
          edit(lambda a: a["history"][0].update(ledger="line,card,gift\n")))
    probe(stage, "changed-archived-input", "_audit.json",
          edit(lambda a: (a.update(archive_format=2), a["history"][0].update(inputs={}))))
probe("cutoff", "missing-review", "settlement.json", edit(lambda a: a["O33"].update(review=[])))
probe("cutoff", "shuffled-json", "settlement.json",
      lambda s: json.dumps(dict(reversed(list(json.loads(s).items())))), 0)
if missed:
    sys.exit(f"Unexpected grades: {missed}")
