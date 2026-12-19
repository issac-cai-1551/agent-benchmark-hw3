"""Recheck the D5 stability sample from the repository root in offline Docker."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_d5 import audit, require
import replay_d5_v3 as replay


def check(number, baseline, run, probe, batches):
    root = Path("results") / f"task-{number:03}"
    base = root / f"run-{baseline:03}"
    folder = root / f"run-{run:03}"
    key = f"{number}-{run}"
    require((folder / "config.json").read_bytes() == (base / "config.json").read_bytes(), key)
    result = json.loads((folder / "result.json").read_text())
    require(result["primary"] == (run == baseline), "Incorrect primary flag")
    print(key, "config identical", flush=True)
    audit(folder)
    stage = result["stages"][-1]["name"]
    with tempfile.TemporaryDirectory() as tmp:
        work = shutil.copytree(folder / stage / "workspace", Path(tmp) / "work")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            probe(work)
        require(len(output.getvalue().splitlines()) == batches, "Unexpected replay length")
        print(key, "extra replay PASS", batches, flush=True)


if __name__ == "__main__":
    for task, first, probe, count in [
        (33, 4, replay.replay_tickets, 6),
        (34, 5, replay.replay_books, 3),
        (35, 4, replay.replay_permissions, 24),
    ]:
        # The first additional attempt in each series was interrupted by the host.
        for run in (first, first + 2, first + 3):
            check(task, first, run, probe, count)
