"""Recheck D5 evidence from the repository root. Use an offline disposable container."""
import hashlib
import os
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def require(ok, label):
    if not ok:
        raise ValueError(label)


def grade(step, workspace, previous):
    return subprocess.run([sys.executable, "-I", (step / "tests/verify.py").resolve()],
                          cwd=workspace, env=dict(os.environ, D5_PREVIOUS=previous), capture_output=True, text=True, timeout=75)


def files(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


def audit(folder, *, include_tool_errors=False):
    task = Path("tasks") / folder.parent.name
    result = json.loads((folder / "result.json").read_text())
    cfg = json.loads((folder / "config.json").read_text())
    trace = [json.loads(line) for line in (folder / result["trace_path"]).read_text().splitlines()]
    for key, total in [("prompt_tokens", "input_tokens"), ("completion_tokens", "output_tokens")]:
        require(sum((x.get("usage") or {}).get(key, 0) for x in trace) == result[total], key)
    logged = {}
    for line in (folder / result["score_path"]).read_text().splitlines():
        name, code, checks = line.split(" ", 2)
        require(name not in logged, "duplicate verifier entry")
        logged[name] = (int(code), json.loads(checks))
    require(list(logged) == [s["name"] for s in result["stages"]], "stage order")
    previous = ""
    for stage in result["stages"]:
        name = stage["name"]
        step = task / "steps" / name
        messages = [m for m in trace if m["stage"] == name]
        responses = [m for m in messages if m["message"]["role"] == "assistant"]
        if include_tool_errors:
            # mini 2.4.6 can wrap a billed model response without a tool call
            # as a corrective user message, retaining the provider response ID.
            responses.extend(m for m in messages if m["message"]["role"] == "user"
                             and m.get("id") and m.get("usage")
                             and m["message"]["content"].startswith("Tool call error:"))
        require(len(responses) == stage["calls"], "call count")
        require(all(x["model"] == cfg["model"] for x in responses), "model")
        prompt = next(m["message"]["content"] for m in messages if m["message"]["role"] == "user")
        require((step / "instruction.md").read_text().strip() in prompt, "instruction")
        work = folder / name / "workspace"
        require(files(work) == json.loads((folder / stage["snapshot_path"]).read_text()), "snapshot")
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(work, tmp, dirs_exist_ok=True)
            proc = grade(step, tmp, previous)
            previous = str(work.resolve())
            require(proc.returncode in (0, 1) and not proc.stderr, proc.stderr)
            require((proc.returncode, json.loads(proc.stdout)) == logged[name], "check mismatch: " + name)
            if stage["status"] != "TIMEOUT":
                require(1 - proc.returncode == stage["reward"], "grade mismatch")
            print(task.name, name, stage["status"], len(responses), flush=True)


if __name__ == "__main__":
    for path in sorted(Path("results").glob("task-03[0-5]/run-*")):
        if json.loads((path / "result.json").read_text())["primary"]:
            audit(path)
