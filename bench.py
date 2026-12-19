"""Task authoring and run validation. Only execute trusted task code."""
import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
IDS = {f"task-{i:03}" for i in range(1, 51)}
VALID = {"PASS": 1, "FAIL": 0, "TIMEOUT": 0}
ERRORS = {"API_ERROR", "ENV_ERROR", "VERIFIER_ERROR", "INVALID_TASK"}


def require(value, msg):
    if not value:
        raise ValueError(msg)


def read(p):
    return json.loads(p.read_text("utf-8-sig"))


def save(p, data):
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", "utf-8")


def task(name):
    require(name in IDS, "Expected task-001 through task-050")
    return ROOT / "tasks" / name


def direction(name):
    task(name)
    n = int(name[-3:])
    return f"D{(n - 1) // 7 + 1}" if n <= 49 else ""


def create(number, index=None):
    if index is not None:
        require(re.fullmatch("D[1-7]", number) and 1 <= index <= 7, "Use new D1..D7 1..7")
        number = f"{(int(number[1]) - 1) * 7 + index:03d}"
    dst = task("task-" + number)
    require(not (RESULTS / dst.name).exists(), "Results already exist for this ID")
    shutil.copytree(ROOT / "templates/task", dst)
    for file in ["task.toml", "validation/metadata.json"]:
        p = dst / file
        p.write_text(p.read_text("utf-8").replace("task-000", dst.name), "utf-8")
    p = dst / "validation/metadata.json"
    save(p, read(p) | {"category": direction(dst.name)})
    print("Draft created:", dst)


def config(folder):
    return tomllib.loads((folder / "task.toml").read_text("utf-8-sig"))["task"]


DIMENSIONS = ("requirement_reasoning", "impact_scope", "constraint_complexity",
              "state_management", "artifact_consistency")


def difficulty(meta):
    scores = meta.get("difficulty_scores")
    require(isinstance(scores, dict) and set(scores) == set(DIMENSIONS),
            "Provide all five difficulty_scores")
    require(all(type(v) is int and 0 <= v <= 2 for v in scores.values()),
            "Difficulty scores must be integers 0, 1 or 2")
    total = sum(scores.values())
    level = "easy" if total <= 3 else "medium" if total <= 7 else "hard"
    require(meta.get("difficulty") == level, f"Score {total}/10 requires difficulty={level}")
    return level, total


def check_baseline(cfg):
    baseline = read(ROOT / "configs/baseline.json")
    for key, expected in baseline.items():
        require(key in cfg and type(cfg[key]) is type(expected) and cfg[key] == expected,
                "Baseline mismatch: " + key)
    for key in ("provider", "environment_digest", "token_limit"):
        require(cfg.get(key) is not None and cfg[key] != "", "Missing " + key)
    require(type(cfg.get("network")) is bool, "Record actual network access as true/false")


def check(folder):
    name = folder.name
    require(not folder.is_symlink() and not any(p.is_symlink() for p in folder.rglob("*")),
            "No symlinks in task")
    cfg = config(folder)
    require(cfg["name"] == "hw3/" + name and re.fullmatch(r"\d+\.\d+\.\d+", cfg["version"]),
            "Check task name and version")
    meta = read(folder / "validation/metadata.json")
    require(meta["id"] == name and all(meta[k].strip() for k in
            "author category capability source".split()), "Incomplete metadata")
    require(meta["author"].strip() != meta["reviewer"].strip(), "Independent reviewer required")
    steps = stages(folder)
    if not steps:
        require(name == "example", "Formal tasks require multiple stages")
        check_step(folder, folder, folder / "validation")
        return
    level, score = difficulty(meta)
    print(name, level, str(score) + "/10")
    spec = tomllib.loads((folder / "task.toml").read_text("utf-8-sig"))
    require(spec.get("multi_step_reward_strategy") == "final" and
            all("min_reward" not in x for x in spec["steps"]), "Use final reward without early stopping")
    expected = direction(name)
    require(not expected or meta["category"] == expected, f"{name} belongs to {expected}")
    require(len(steps) >= 2 and re.fullmatch("D[1-7]", meta["category"]), "Check stages and category")
    with tempfile.TemporaryDirectory() as tmp:
        shared = Path(tmp) / "work"
        shutil.copytree(folder / "environment/workspace", shared)
        for step in steps:
            limit = meta["budgets"][step]["max_steps"]
            require(limit == "unlimited" or (type(limit) is int and limit > 0), "Set max_steps")
            check_step(folder, folder / "steps" / step, folder / "validation" / step, shared)


def stages(folder):
    entries = tomllib.loads((folder / "task.toml").read_text("utf-8-sig")).get("steps", [])
    names = [v["name"] for v in entries]
    require(all(v["agent"]["timeout_sec"] > 0 for v in entries), "Set stage timeouts")
    require(len(names) == len(set(names)) and all(re.fullmatch("[a-z][a-z0-9_-]*", x)
            for x in names), "Invalid stage names")
    return names


def check_step(folder, stage, fixtures, shared=None):
    name = stage.name
    require((folder / "environment/Dockerfile").is_file(), "Missing Dockerfile")
    for f in ["instruction.md", "solution/solve.sh",
              "tests/test.sh", "solution/solve.py", "tests/verify.py"]:
        data = (stage / f).read_text("utf-8-sig").strip()
        require(data and "TODO" not in data, "Complete " + f)
    for case, expected in [("reference", 0), ("valid", 0), ("wrong", 1), ("empty", 1)]:
        with tempfile.TemporaryDirectory() as d:
            if shared and case == "reference":
                work = shared
            else:
                work = Path(d) / "work"
                shutil.copytree(folder / "environment/workspace", work)

            env = os.environ.copy()
            if case == "reference" and shared and stage.name != stages(folder)[0]:
                prior = Path(d) / "previous"
                shutil.copytree(work, prior)
                env["D5_PREVIOUS"] = str(prior)

            def run(script):
                return subprocess.run([sys.executable, "-I", str(stage / script)],
                                      cwd=work, timeout=60, capture_output=True, env=env)

            if case == "reference":
                setup = stage / "workdir/setup.sh"
                if setup.is_file():
                    subprocess.run(["sh", setup.resolve()], cwd=work, check=True,
                                   env=dict(os.environ, D5_WORK=str(work)))
                solve = run("solution/solve.py")
                require(solve.returncode == 0, repr(solve.stderr))
            elif case != "empty":
                shutil.copytree(fixtures / case, work, dirs_exist_ok=True)
            result = run("tests/verify.py")
            require(result.returncode == expected and not result.stderr,
                    f"{name} {case} rc={result.returncode} {result.stderr!r}")
            print(name, case, "OK")


def run_dir(name, run):
    task(name)
    require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}", run), "Invalid run ID")
    return RESULTS / name / run


def init_run(name, run, trial=None):
    out = run_dir(name, run)
    version = config(task(name))["version"]
    cfg = read(ROOT / "configs/baseline.json")
    cfg.update(status="draft", provider=None, network=None, token_limit=None,
               environment_digest=None, repeats=1)
    record = dict(task_id=name, task_version=version, run_id=run, runner="custom",
                  status=None, reward=None, primary=False, task_commit="",
                  duration_sec=None, input_tokens=None, output_tokens=None,
                  trace_path="trace.jsonl", score_path="verifier.txt")
    names = stages(task(name))
    if names:
        record["stages"] = [dict(name=k, status=None, reward=None,
                                 snapshot_path=f"{k}/snapshot.json") for k in names]
        cfg["budgets"] = read(task(name) / "validation/metadata.json")["budgets"]
        for entry in tomllib.loads((task(name) / "task.toml").read_text())["steps"]:
            cfg["budgets"][entry["name"]]["timeout_sec"] = entry["agent"]["timeout_sec"]
    if trial:
        raw = read(Path(trial) / "result.json")
        require(raw["task_name"].split("/")[-1] == name, "Trial task mismatch")
        info = raw["agent_info"]
        cfg.update(agent=info["name"], agent_version=info["version"],
                   model=(info.get("model_info") or {}).get("name"))
        record["runner"] = "harbor"
        if names:
            for part, src in zip(record["stages"], raw.get("step_results") or []):
                require(part["name"] == src["step_name"], "Wrong stage order")
                value = ((src.get("verifier_result") or {}).get("rewards") or {}).get("reward")
                if not src.get("exception_info") and value in (0, 1):
                    part.update(status="PASS" if value else "FAIL", reward=value)
        reward = ((raw.get("verifier_result") or {}).get("rewards") or {}).get("reward")
        if not raw.get("exception_info") and reward in (0, 1):
            record.update(status="PASS" if reward else "FAIL", reward=reward)
        for key in ("input_tokens", "output_tokens"):
            record[key] = (raw.get("agent_result") or {}).get("n_" + key)
    out.mkdir(parents=True, exist_ok=False)
    for k in names:
        (out / k).mkdir()
    save(out / "config.json", cfg)
    save(out / "result.json", record)
    print(out, "Fill actual settings, review status and attach sanitized evidence.")


def validate(folder):
    name = folder.parent.name
    require(run_dir(name, folder.name) == folder and not folder.parent.is_symlink()
            and not folder.is_symlink() and not any(p.is_symlink() for p in folder.rglob("*")),
            "Invalid results directory")
    r = read(folder / "result.json")
    cfg = read(folder / "config.json")
    # Retrospective protocol annotations cannot overwrite observed settings.
    if (folder / "protocol.json").is_file():
        cfg = read(folder / "protocol.json") | cfg
    require(r["task_id"] == name and r["run_id"] == folder.name, "Wrong task/run ID")
    require(r["runner"].strip() and re.fullmatch("[0-9a-f]{7,64}", r["task_commit"]),
            "Missing runner or task commit")
    require(type(r["primary"]) is bool, "primary must be boolean")
    status = r["status"]
    require(status in VALID or status in ERRORS, "Unknown status")
    require(r["reward"] == VALID.get(status) and type(r["reward"]) is not bool,
            "Inconsistent reward")
    require(re.fullmatch(r"\d+\.\d+\.\d+", r["task_version"]), "Invalid task version")
    require(r["trace_path"] != r["score_path"], "Separate trace and score evidence")
    if r["primary"]:
        require(status in VALID and r["task_version"] == config(task(name))["version"],
                "Primary must be valid and current")
        require(cfg.get("status") == "frozen", "Freeze baseline before primary runs")
        check_baseline(cfg)
    for k in ["agent", "agent_version", "model"]:
        require(isinstance(cfg[k], str) and cfg[k].strip(), "Missing " + k)
    for k in ("duration_sec", "input_tokens", "output_tokens"):
        v = r[k]
        require(v is None or (type(v) in (int, float) and math.isfinite(v) and v >= 0),
                "Invalid " + k)
    for k in ["trace_path", "score_path"]:
        p = (folder / r[k]).resolve()
        require(p.is_relative_to(folder.resolve()) and p.is_file() and p.stat().st_size,
                "Missing or external evidence: " + k)
    names = stages(task(name))
    if names and status in VALID and r["task_version"] != config(task(name))["version"]:
        names = list(cfg["budgets"])
        require(names, "Missing historical stage budgets")
    if names and status in VALID:
        parts = r["stages"]
        require([x["name"] for x in parts] == names, "Missing or unordered stages")
        require(cfg["context_mode"] in {"resume", "replay", "fresh"}, "Set context_mode")
        for part in parts:
            k = part["name"]
            require(part["status"] in VALID and type(part["reward"]) in (int, float)
                    and VALID[part["status"]] == part["reward"], "Bad stage reward")
            snap = (folder / part["snapshot_path"]).resolve()
            require(snap.is_relative_to((folder / k).resolve()) and snap.is_file()
                    and snap.stat().st_size, "Missing stage evidence: " + k)
            budget = cfg["budgets"][k]
            for field in ("max_steps", "timeout_sec"):
                value = budget[field]
                require(value == "unlimited" or (type(value) in (int, float)
                        and math.isfinite(value) and value > 0), "Invalid budget")
        require(parts[-1]["status"] == status, "Use final stage status")
    common = {k: cfg.get(k) for k in ("agent", "agent_version", "provider", "model",
              "reasoning", "system_prompt_sha256", "plugins", "context_mode")}
    digest = hashlib.sha256(json.dumps(common, sort_keys=True).encode()).hexdigest()
    return r, digest


def summary(name=None):
    root = RESULTS
    if name:
        task(name)
        root = RESULTS / name
    primary = set()
    groups = defaultdict(Counter)
    total = Counter()
    transitions = defaultdict(Counter)
    levels = defaultdict(lambda: defaultdict(Counter))
    for f in sorted(root.glob("*" if name else "*/*")):
        if not f.is_dir():
            continue
        r, digest = validate(f)
        total[r["status"]] += 1
        if r["primary"]:
            require(r["task_id"] not in primary, "Duplicate primary: " + r["task_id"])
            primary.add(r["task_id"])
            groups[digest][r["status"]] += 1
            if r.get("stages"):
                meta = read(task(r["task_id"]) / "validation/metadata.json")
                level, _ = difficulty(meta)
                levels[digest][level][r["status"]] += 1
                transitions[digest][r["stages"][0]["status"] + "->" + r["status"]] += 1
    require(not name or total, "No runs for " + str(name))
    print("runs", sum(total.values()), dict(total), "primary", len(primary))
    for key, counts in groups.items():
        n = sum(counts.values())
        print("initial->final", dict(transitions[key]))
        for level in ("easy", "medium", "hard"):
            bucket = levels[key][level]
            if bucket:
                print(level, "PASS", str(bucket["PASS"]) + "/" + str(sum(bucket.values())))
        print(key[:12], dict(counts), f"PASS {counts['PASS']}/{n} = {counts['PASS']/n:.1%}")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    for cmd in ["new", "check", "init-result", "import-harbor", "check-result", "summary"]:
        p = sub.add_parser(cmd)
        if cmd != "summary":
            p.add_argument("target", nargs="?" if cmd == "check" else None)
        if cmd == "new":
            p.add_argument("index", type=int, nargs="?", help="within direction, e.g. new D5 2")
        if cmd in ("init-result", "import-harbor"):
            p.add_argument("run")
        if cmd == "import-harbor":
            p.add_argument("trial")
    args = parser.parse_args()
    if args.action == "new":
        create(args.target, args.index)
    elif args.action == "check":
        if args.target:
            check(task(args.target))
        else:
            check(ROOT / "example")
            for item in sorted((ROOT / "tasks").glob("task-*")):
                check(task(item.name))
    elif args.action in ("init-result", "import-harbor"):
        init_run(args.target, args.run, getattr(args, "trial", None))
    else:
        summary(getattr(args, "target", None))


if __name__ == "__main__":
    try:
        main()
    except (KeyError, ValueError, OSError, subprocess.TimeoutExpired) as exc:
        sys.exit(str(exc))
