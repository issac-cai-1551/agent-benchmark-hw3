"""Offline audit and stage-level export. Add --three to include current-only, --export for CSV."""
import csv
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "report/d7-fresh"
STAGES = ("initial", "revision", "rollback")
SECRET = re.compile(rb"sk-[a-z0-9_-]{15,}|Bearer [a-z0-9_-]{15,}|C:\\{1,4}Users\\{1,4}|reasoning_content\"|api_key\"", re.I)


def read(path):
    return json.loads(path.read_text("utf-8-sig"))


def lines(path):
    return [json.loads(s) for s in path.read_text("utf-8-sig").splitlines()]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def normalized(path):
    if not path.is_file():
        return None
    if path.suffix == ".json":
        return read(path)
    with path.open(encoding="utf-8-sig", newline="") as f:
        header, *rows = csv.reader(f)
    # Ledger transactions and timeline clips have a required order.
    if path.name not in ("ledger.csv", "timeline.csv"):
        rows.sort()
    return header, rows


def validate_one(task, folder, prompts, base_users):
    record = read(folder / "result.json")
    cfg = read(folder / "config.json")
    fresh = cfg["context_mode"] == "fresh"
    current_only = cfg.get("context_variant") == "current_only"
    assert record["task_id"] == task.name and record["run_id"] == folder.name
    assert record["primary"] is not fresh and cfg["status"] == "frozen"
    assert [s["name"] for s in record["stages"]] == list(STAGES)
    assert record["status"] == record["stages"][-1]["status"]
    assert record["reward"] == record["stages"][-1]["reward"]
    for key in ("duration_sec", "input_tokens", "output_tokens"):
        assert round(sum(s[key] for s in record["stages"]), 3) == record[key]
    assert {p.name: sha(p.read_bytes()) for p in (task / "environment/workspace").iterdir()} == cfg["inputs"]
    for file in folder.rglob("*"):
        if file.is_file():
            assert not SECRET.search(file.read_bytes()), file
    trace = lines(folder / record["trace_path"])
    grades = lines(folder / record["score_path"])
    assert [g["stage"] for g in grades] == list(STAGES)
    history, result, start = [], [], 0
    for i, s in enumerate(record["stages"]):
        name = s["name"]
        snap = read(folder / s["snapshot_path"])
        work = folder / name / snap["root"]
        assert {p.relative_to(work).as_posix(): sha(p.read_bytes())
                for p in work.rglob("*") if p.is_file()} == snap["files"]
        verifier = task / "steps" / name / "tests/verify.py"
        check = subprocess.run([sys.executable, "-I", str(verifier)], cwd=work, capture_output=True,
                               encoding="utf-8", timeout=60)
        g = grades[i]
        assert (check.returncode, check.stdout, check.stderr) == (g["exit_code"], g["stdout"], g["stderr"])
        assert not check.stderr and check.returncode in (0, 1)
        status = "TIMEOUT" if s["exit_status"] in ("LimitsExceeded", "TimeExceeded") else (
            "PASS" if s["exit_status"] == "Submitted" and not check.returncode else "FAIL")
        assert status == s["status"] and s["reward"] == int(status == "PASS")
        events = [x for x in trace if x["stage"] == name]
        assert events == trace[start:start+len(events)]
        start += len(events)
        assert [x["index"] for x in events] == list(range(len(events)))
        msgs = [e["message"] for e in events]
        assert [m["role"] for m in msgs[:2]] == ["system", "user"] and msgs[-1]["role"] == "exit"
        assert all(m["role"] in ("assistant", "tool") for m in msgs[2:-1])
        assert s["replay_messages"] == len(history)
        assert s["replay_sha256"] == sha(json.dumps(history, sort_keys=True, ensure_ascii=False).encode())
        assert s["instruction_sha256"] == sha(prompts[i].encode())
        assert prompts[i] in msgs[1]["content"]
        if current_only:
            assert fresh and not history and s["resent_instructions"] == 0
            assert s["prompt_sha256"] == s["instruction_sha256"]
            assert (msgs[0], msgs[1]["content"]) == base_users[i]
        elif fresh:
            assert not history and s["resent_instructions"] == i
            old = [f"【此前已发布的题面 {j}】\n{t}" for j, t in enumerate(prompts[:i], 1)]
            task_input = "\n".join([*old, "【本阶段题面】\n" + prompts[i]]) if i else prompts[i]
            assert sha(task_input.encode()) == s["prompt_sha256"]
            assert msgs[0] == base_users[i][0]
            assert msgs[1]["content"] == base_users[i][1].replace(prompts[i], task_input)
        else:
            base_users.append((msgs[0], msgs[1]["content"]))
        turn = msgs[1:-1]
        if s["exit_status"] == "Submitted":
            assert "COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT" in str(turn[-1])
            turn.pop()
        tool_calls = [c for m in turn for c in m.get("tool_calls", [])]
        assert all(c["function"]["name"] == "bash" for c in tool_calls)
        assert [c["id"] for c in tool_calls] == [m["tool_call_id"] for m in turn if m["role"] == "tool"]
        if not fresh:
            history.extend(turn)
        calls = [e for e in events if e.get("model")]
        assert len(calls) == s["calls"] and all(e["model"] == cfg["request_model"] for e in calls)
        usage = [e["usage"] for e in calls]
        cached = sum(u["prompt_cache_hit_tokens"] for u in usage)
        missed = sum(u["prompt_cache_miss_tokens"] for u in usage)
        assert cached + missed == sum(u["prompt_tokens"] for u in usage) == s["input_tokens"]
        assert sum(u["completion_tokens"] for u in usage) == s["output_tokens"]
        result.append(dict(task=task.name, stage=name, context=cfg.get("context_variant", cfg["context_mode"]),
                           run=folder.name,
                           status=status, reward=s["reward"], calls=len(calls), seconds=s["duration_sec"],
                           replay_messages=s["replay_messages"],
                           resent_instructions=s.get("resent_instructions", 0),
                           first_input=usage[0]["prompt_tokens"], input_tokens=s["input_tokens"],
                           cached=cached, uncached=missed, output_tokens=s["output_tokens"],
                           total_tokens=s["input_tokens"] + s["output_tokens"]))
    assert start == len(trace)
    return result

OUTPUTS = {
    43: ["catalog.csv"], 44: ["checkin.csv"], 45: ["roster.csv"],
    46: ["ledger.csv", "balances.json"], 47: ["overrides.json", "effective.json"],
    48: ["timeline.csv", "chapters.json"], 49: ["allocation.csv", "summary.json"],
}


def pair(n, three=False):
    task = ROOT / "tasks" / f"task-{n:03}"
    parent = ROOT / "results" / task.name
    a, b = parent / "run-001", parent / "run-002"
    cfg = read(a / "config.json")
    assert cfg["context_mode"] == "replay"
    assert read(b / "config.json") == cfg | dict(context_mode="fresh", resend_prior_instructions=True,
                                                replay_assistant_and_tools=False)
    ra, rb = (read(p / "result.json") for p in (a, b))
    assert rb["paired_run"] == ra["run_id"]
    assert all(ra[k] == rb[k] for k in ("task_id", "task_version", "task_commit"))
    prompts = [(task / "steps" / name / "instruction.md").read_text("utf-8") for name in STAGES]
    users = []
    first = validate_one(task, a, prompts, users)
    second = validate_one(task, b, prompts, users)
    runs = [(a, first), (b, second)]
    if three:
        c = parent / "run-003"
        assert read(c / "config.json") == cfg | dict(context_mode="fresh", context_variant="current_only",
                                                     resend_prior_instructions=False, replay_assistant_and_tools=False)
        rc = read(c / "result.json")
        assert rc["paired_run"] == ra["run_id"]
        assert all(ra[k] == rc[k] for k in ("task_id", "task_version", "task_commit"))
        runs.append((c, validate_one(task, c, prompts, users)))
    for i, s in enumerate(STAGES):
        for folder, rows in runs:
            if three:
                stage = read(folder / "result.json")["stages"][i]
                grade = lines(folder / "verifier.txt")[i]
                rows[i]["exit_status"] = stage["exit_status"]
                rows[i]["artifact_pass"] = grade["exit_code"] == 0
                usage = [e["usage"] for e in lines(folder / "trace.jsonl") if e["stage"] == s and e.get("model")]
                reasoning = [u.get("completion_tokens_details", {}).get("reasoning_tokens") for u in usage]
                rows[i]["reasoning_tokens"] = sum(reasoning) if None not in reasoning else None
            ref = folder if three else b
            outputs = [(a / s / "workspace" / k, ref / s / "workspace" / k) for k in OUTPUTS[n]]
            rows[i]["pair_same_bytes"] = all(p.is_file() and q.is_file() and p.read_bytes() == q.read_bytes()
                                             for p, q in outputs)
            try:
                same = all(p.is_file() and q.is_file() and normalized(p) == normalized(q) for p, q in outputs)
            except (ValueError, UnicodeError, csv.Error):
                same = False
            rows[i]["pair_same_content"] = same
        print(task.name, s, *(rows[i]["status"] for _, rows in runs), flush=True)
    return [row for _, rows in runs for row in rows]


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so that all assertions are checked")
    three = "--three" in sys.argv
    if three:
        REPORT = ROOT / "report/d7-current-only"
    all_rows = [row for n in OUTPUTS for row in pair(n, three)]
    if "--export" in sys.argv:
        REPORT.mkdir(parents=True, exist_ok=True)
        with (REPORT / "stages.csv").open("w", encoding="utf-8-sig", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=list(all_rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(all_rows)
