"""Run with python3 -I reviews/peer/task-001/r02/retest.py [001 ... 007].
In an isolated copy of R02, place the original R01 tasks under before/tasks/.
All grading uses temporary copies. No model calls. JSONL goes to stdout.
"""
import csv
import hashlib
import json
import platform
import runpy
import shutil
import sys
import tempfile
import tomllib
from collections import Counter
from pathlib import Path

ROOT = Path.cwd()
PRIOR = Path(__file__).resolve().parents[1] / "r01/review.py"
assert hashlib.sha256(PRIOR.read_bytes()).hexdigest() == "1266e215c1161593c577fa0df6c851bf3ee0a673bc1938d03e7d4dfbd644920e"
r1 = runpy.run_path(str(PRIOR))
read, run, emit = (r1[k] for k in ("read", "run", "emit"))
STAGES = ["initial", "revision"]


def record(t, folder, primary, current, source, n):
    result = read(folder / "result.json")
    cfg = read(folder / "config.json")
    spec = tomllib.loads((current / "task.toml").read_text("utf8"))
    meta = read(t / "validation/metadata.json")
    assert result["primary"] is primary and result["run_id"] == folder.name
    assert result["task_version"] == spec["task"]["version"] and result["task_id"] == t.name
    assert result["reward"] == 1 and result["status"] == "PASS"
    assert all(cfg[k] == v for k, v in read(ROOT / "configs/baseline.json").items())
    assert cfg["provider"] == "Bailian" and cfg["status"] == "frozen" and cfg["network"] is False
    assert cfg["context_mode"] == "replay" and cfg["preserve_workspace"]
    events = [json.loads(line) for line in (folder / result["trace_path"]).read_text("utf8").splitlines()]
    scores = (folder / result["score_path"]).read_text("utf8").splitlines()
    assert [s["name"] for s in result["stages"]] == STAGES and len(scores) == 2
    for key, token in [("input_tokens", "prompt_tokens"), ("output_tokens", "completion_tokens")]:
        assert sum(e["usage"].get(token, 0) for e in events) == result[key]
    assert round(sum(s["duration_sec"] for s in result["stages"]), 3) == result["duration_sec"]
    offset = 0
    for j, stage in enumerate(result["stages"]):
        st = stage["name"]
        assert stage["reward"] == 1 and stage["exit_status"] == "Submitted"
        assert scores[j].split() == [st, "0", stage["status"]] and stage["status"] == "PASS"
        budget = cfg["budgets"][st]
        assert stage["calls"] <= budget["max_steps"] == meta["budgets"][st]["max_steps"]
        assert stage["duration_sec"] <= budget["timeout_sec"] == spec["steps"][j]["agent"]["timeout_sec"]
        group = [e for e in events if e["stage"] == st]
        assert group == events[offset:offset+len(group)]
        msgs = [e["message"] for e in group]
        assert [m["role"] for m in msgs] == ["system", "user"] + ["assistant", "tool"] * (stage["calls"]-1) + ["assistant", "exit"]
        assert (t / "steps" / st / "instruction.md").read_text("utf8").strip() in msgs[1]["content"]
        calls = group[2::2]
        for i, event in enumerate(calls):
            assert event["model"] == cfg["model"]
            tool, = event["message"]["tool_calls"]
            assert tool["function"]["name"] == "bash"
            if i < len(calls)-1:
                assert msgs[3+2*i]["tool_call_id"] == tool["id"]
            else:
                assert "COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT" in tool["function"]["arguments"]
        snap = folder / st / "workspace"
        files = r1["hashes"](snap)
        assert files == read(folder / stage["snapshot_path"])
        assert source.read_bytes() == (snap / source.name).read_bytes()
        oracle = r1["independent"](n, read(source), j)
        assert set(files) == set(oracle) | {source.name}
        for name, expected in oracle.items():
            path = snap / name
            if name.endswith(".json"):
                assert read(path) == expected
            else:
                with path.open(encoding="utf8", newline="") as f:
                    rows = list(csv.reader(f))
                if name == "due.csv":
                    assert rows[0] == expected[0] and [r[:2] for r in rows] == [r[:2] for r in expected]
                    assert Counter(map(tuple, rows)) == Counter(map(tuple, expected))
                else:
                    assert rows == expected, (t.name, st, name)
        emit(task=t.name, stage=st, case="record", run=folder.name, version=result["task_version"],
             original=scores[j], primary=primary, task_commit=result["task_commit"], files=len(files),
             lines=[offset+1, offset+len(group)], calls=len(calls), seconds=stage["duration_sec"],
             first_input=calls[0]["usage"]["prompt_tokens"], budget=budget, hashes_match=True, independent_match=True)
        offset += len(group)
        verify(t, st, "snapshot_" + folder.name, snap, 0, compare=not primary)
    assert offset == len(events)


def verify(t, st, case, src, expected, compare=False):
    evidence = {}
    for label, directory in [("old", ROOT / "before"), ("new", ROOT)]:
        if label == "old" and not compare:
            continue
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "copy"
            shutil.copytree(src, work)
            p = run(work, directory / "tasks" / t.name / "steps" / st / "tests/verify.py")
            evidence[label] = dict(rc=p.returncode, stdout=p.stdout.strip().replace(str(work), "<copy>"), stderr=p.stderr)
    emit(task=t.name, stage=st, case=case, expected=expected, **evidence)
    assert evidence["new"]["rc"] == expected and not evidence["new"]["stderr"], (t.name, st, case, evidence)
    if compare:
        old_rc = {"quoted_newline": 0, "missing_input": 2, "tie_swap": 1}.get(case, expected)
        assert evidence["old"]["rc"] == old_rc and not evidence["old"]["stderr"]


def controls(n, t, source, st):
    revision = st == "revision"
    cases = ["equivalent", "quoted_newline", "missing_input", "changed_input", "broken_input", "extra_row"]
    if revision:
        cases.append("single_rule")
    if n == 2:
        cases.extend(["tie_swap", "wrong_key_order", "tie_omission", "tie_duplicate"])
        if revision:
            cases.append("tie_wrong_status")
    for case in cases:
        with tempfile.TemporaryDirectory() as tmp:
            w = Path(tmp)
            f = w / source.name
            shutil.copyfile(source, f)
            trial = r1["independent"](n, read(source), revision)
            rows = next(value for key, value in trial.items() if key.endswith(".csv"))
            if case == "single_rule":
                r1["wrong"](n, trial)
            elif case == "quoted_newline":
                s = rows[1][0]
                rows[1][0] = s[:1] + "\n" + s[1:]
            elif case == "missing_input":
                f.unlink()
            elif case == "broken_input":
                f.write_bytes(b"{")
            elif case == "changed_input":
                f.write_bytes(source.read_bytes() + b" ")
            elif case == "extra_row":
                rows.append(rows[-1].copy())
            elif case == "tie_swap":
                rows[2], rows[3] = rows[3], rows[2]
            elif case == "wrong_key_order":
                rows[1], rows[2] = rows[2], rows[1]
            elif case == "tie_omission":
                rows.pop(3)
            elif case == "tie_duplicate":
                rows[3] = rows[2].copy()
            elif case == "tie_wrong_status":
                rows[2][-1], rows[3][-1] = rows[3][-1], rows[2][-1]
            r1["write"](w, trial)
            expected = int(case not in {"equivalent", "tie_swap"})
            verify(t, st, case, w, expected, compare=case in {
                "equivalent", "quoted_newline", "missing_input", "changed_input", "single_rule", "tie_swap"})


def audit(n):
    t = ROOT / "tasks" / f"task-{n:03}"
    before = ROOT / "before/tasks" / t.name
    folder = ROOT / "results" / t.name
    assert sorted(p.name for p in folder.glob("run-*")) == ["run-001", "run-002"]
    source, = (t / "environment/workspace").iterdir()
    for path in t.rglob("*"):
        if path.is_file() and path.name not in {"task.toml", "verify.py"}:
            assert path.read_bytes() == (before / path.relative_to(t)).read_bytes()
    specs = [tomllib.loads((d / "task.toml").read_text("utf8")) for d in (before, t)]
    for spec in specs:
        spec["task"].pop("version")
    assert specs[0] == specs[1]
    for action in ("check", "check-result"):
        p = run(ROOT, "bench.py", action, t.name)
        emit(task=t.name, case=action, python=platform.python_version(), rc=p.returncode,
             output=p.stdout.splitlines(), stderr=p.stderr)
        assert p.returncode == 0 and not p.stderr
    record(t, folder / "run-001", False, before, source, n)
    record(t, folder / "run-002", True, t, source, n)
    for st in STAGES:
        controls(n, t, source, st)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use Python without -O")
    for number in (map(int, sys.argv[1:]) if sys.argv[1:] else range(1, 8)):
        audit(number)
