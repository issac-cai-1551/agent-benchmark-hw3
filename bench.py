"""Task authoring and run validation. Only execute trusted task code."""
import argparse
import hashlib
import json
import math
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


def create(number):
    dst = task("task-" + number)
    shutil.copytree(ROOT / "templates/task", dst)
    for file in ["task.toml", "validation/metadata.json"]:
        p = dst / file
        p.write_text(p.read_text("utf-8").replace("task-000", dst.name), "utf-8")
    print("Draft created:", dst)


def config(folder):
    return tomllib.loads((folder / "task.toml").read_text("utf-8-sig"))["task"]


def check(folder):
    name = folder.name
    require(not folder.is_symlink() and not any(p.is_symlink() for p in folder.rglob("*")),
            "No symlinks in task")
    cfg = config(folder)
    require(cfg["name"] == "hw3/" + name and re.fullmatch(r"\d+\.\d+\.\d+", cfg["version"]),
            "Check task name and version")
    meta = read(folder / "validation/metadata.json")
    require(meta["id"] == name and all(meta[k].strip() for k in
            "author reviewer category capability source".split()), "Incomplete metadata")
    require(meta["author"].strip() != meta["reviewer"].strip(), "Independent reviewer required")
    for f in ["instruction.md", "environment/Dockerfile", "solution/solve.sh",
              "tests/test.sh", "solution/solve.py", "tests/verify.py"]:
        data = (folder / f).read_text("utf-8-sig").strip()
        require(data and "TODO" not in data, "Complete " + f)
    for case, expected in [("reference", 0), ("valid", 0), ("wrong", 1), ("empty", 1)]:
        with tempfile.TemporaryDirectory() as d:
            work = Path(d) / "work"
            shutil.copytree(folder / "environment/workspace", work)

            def run(script):
                return subprocess.run([sys.executable, "-I", str(folder / script)],
                                      cwd=work, timeout=60, capture_output=True)

            if case == "reference":
                solve = run("solution/solve.py")
                require(solve.returncode == 0, repr(solve.stderr))
            elif case != "empty":
                shutil.copytree(folder / "validation" / case, work, dirs_exist_ok=True)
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
    record = dict(task_id=name, task_version=version, run_id=run, runner="custom",
                  status=None, reward=None, primary=False, task_commit="",
                  duration_sec=None, input_tokens=None, output_tokens=None,
                  trace_path="trace.jsonl", score_path="verifier.txt")
    if trial:
        raw = read(Path(trial) / "result.json")
        require(raw["task_name"].split("/")[-1] == name, "Trial task mismatch")
        info = raw["agent_info"]
        cfg.update(agent=info["name"], agent_version=info["version"],
                   model=(info.get("model_info") or {}).get("name"))
        record["runner"] = "harbor"
        reward = ((raw.get("verifier_result") or {}).get("rewards") or {}).get("reward")
        if not raw.get("exception_info") and reward in (0, 1):
            record.update(status="PASS" if reward else "FAIL", reward=reward)
        for key in ("input_tokens", "output_tokens"):
            record[key] = (raw.get("agent_result") or {}).get("n_" + key)
    out.mkdir(parents=True, exist_ok=False)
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
        for key in read(ROOT / "configs/baseline.json"):
            require(cfg.get(key) is not None and cfg[key] != "", "Incomplete baseline: " + key)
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
    digest = hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()
    return r, digest


def summary(name=None):
    root = RESULTS
    if name:
        task(name)
        root = RESULTS / name
    primary = set()
    groups = defaultdict(Counter)
    total = Counter()
    for f in sorted(root.glob("*" if name else "*/*")):
        if not f.is_dir():
            continue
        r, digest = validate(f)
        total[r["status"]] += 1
        if r["primary"]:
            require(r["task_id"] not in primary, "Duplicate primary: " + r["task_id"])
            primary.add(r["task_id"])
            groups[digest][r["status"]] += 1
    require(not name or total, "No runs for " + str(name))
    print("runs", sum(total.values()), dict(total), "primary", len(primary))
    for key, counts in groups.items():
        n = sum(counts.values())
        print(key[:12], dict(counts), f"PASS {counts['PASS']}/{n} = {counts['PASS']/n:.1%}")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    for cmd in ["new", "check", "init-result", "import-harbor", "check-result", "summary"]:
        p = sub.add_parser(cmd)
        if cmd != "summary":
            p.add_argument("target", nargs="?" if cmd == "check" else None)
        if cmd in ("init-result", "import-harbor"):
            p.add_argument("run")
        if cmd == "import-harbor":
            p.add_argument("trial")
    args = parser.parse_args()
    if args.action == "new":
        create(args.target)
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
