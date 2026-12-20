"""Trusted host-side lifecycle for 050. Never expose the runner export to the agent."""
import json
from pathlib import Path
import subprocess
import time


def admin(container, *args):
    return subprocess.check_output(["docker", "exec", "-u", "0", "-w", "/vault",
                                    container, *args], text=True, timeout=15)


def start(container, key):
    if key == "intake":
        subprocess.run(["docker", "exec", "-d", "-u", "0", "-w", "/vault", container,
                        "python", "-I", "service.py"], check=True)
    admin(container, "sh", "-ec", 'echo "$1" > stage', "stage", key)
    for _ in range(10):
        if admin(container, "sh", "-c", "test ! -S /run/desk.sock || echo ready").strip():
            return
        time.sleep(0.2)
    raise RuntimeError("desk startup failed")


def archive(container, work, history):
    admin(container, "sh", "-ec", "echo closed > stage")
    events = [json.loads(row) for row in admin(container, "cat", "events.jsonl").splitlines()]
    out = work / "_audit.json"
    if out.exists():
        raise RuntimeError("reserved audit filename")
    out.write_text(json.dumps(dict(events=events, history=history), indent=2) + "\n")
    def snapshot(name):
        path = work / name
        return path.read_bytes().decode("utf-8", errors="replace") if path.is_file() else ""
    history.append(dict(cases=snapshot("cases.json"), ledger=snapshot("ledger.csv")))
