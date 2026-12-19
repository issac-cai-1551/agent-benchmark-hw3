"""Run the five trace-derived regression cases on disposable v3 snapshots."""
import json
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_d5 import grade, require


def probe(number, run, previous, stage, file, variants):
    task = f"task-{number:03}"
    root = Path("results") / task / f"run-{run:03}"
    step = Path("tasks") / task / "steps" / stage
    prior = str((root / previous / "workspace").resolve())
    for label, old, new in [("original", None, None), *variants]:
        with tempfile.TemporaryDirectory() as tmp:
            work = shutil.copytree(root / stage / "workspace", Path(tmp) / "work")
            if old:
                path = work / file
                code = path.read_text()
                require(code.count(old) == 1, label)
                changed = code.replace(old, new)
                compile(changed, file, "exec")
                path.write_text(changed)
            proc = grade(step, work, prior)
            failed = [k for k, passed in json.loads(proc.stdout).items() if not passed]
            require(not proc.stderr and proc.returncode == int(bool(old))
                    and failed == (["transition"] if old else []), (label, failed, proc.stderr))
            print(task, stage, label, "REJECT transition" if old else "PASS", flush=True)


if __name__ == "__main__":
    probe(33, 7, "compat", "resume", "client/partner.py", [
        ("retry-api", "except TimeoutError:", "except (TimeoutError, ApiError):"),
        ("wrong-default", "per_page: int = 10", "per_page: int = 20"),
    ])
    probe(34, 8, "close", "settle", "billing/close.py", [
        ("sort-in-place", "deduped: dict", "events.sort(key=lambda x:x[1])\n    deduped: dict"),
        ("lexical-sequence", "key=lambda event: event[1]", "key=lambda event: str(event[1])"),
    ])
    probe(35, 7, "reconcile", "recover", "engine/incident.py", [
        ("recent-only", "batch_id in processed_batches or batch_id in _logged_batch_ids(log_path)",
         "batch_id in processed_batches[-4:]"),
    ])
