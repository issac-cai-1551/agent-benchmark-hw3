"""Local authoring checks for trusted task code. Requires Python 3.10+."""
import argparse
import csv
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TASKS = ROOT / "tasks"
IDS = {f"task-{i:03}" for i in range(1, 51)}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def new(number):
    name = "task-" + number
    require(name in IDS, "Use 001 through 050")
    dst = TASKS / name
    shutil.copytree(ROOT / "example", dst, ignore=shutil.ignore_patterns("__pycache__"))
    meta = dict.fromkeys(json.loads((dst / "metadata.json").read_text("utf-8")), "")
    meta.update(id=name, version=1)
    (dst / "metadata.json").write_text(json.dumps(meta, indent=2) + "\n", "utf-8")
    print("Draft created. Replace demo files in", dst)


def check(task):
    meta = json.loads((task / "metadata.json").read_text("utf-8"))
    require(meta["id"] == task.name and all(meta.get(k) for k in
            "author reviewer category capability source version".split()), "Incomplete metadata")
    require(meta["author"] != meta["reviewer"], "Independent reviewer required")
    require(not any(p.is_symlink() for p in task.rglob("*")), "No symlinks allowed")
    prompt = (task / "public/instruction.md").read_text("utf-8").strip()
    require(prompt, "Empty instruction")
    if task.name != "example":
        demo = ROOT / "example"
        for file in ["public/instruction.md", "private/solve.py", "private/verify.py"]:
            require((task / file).read_bytes() != (demo / file).read_bytes(), "Replace demo " + file)
    private = task / "private"
    for case, expected in [("reference", 0), ("valid", 0), ("wrong", 1), ("empty", 1)]:
        with tempfile.TemporaryDirectory() as d:
            work = Path(d) / "work"
            shutil.copytree(task / "public", work)

            def run(script):
                return subprocess.run([sys.executable, "-I", str(private / script)],
                                      cwd=work, timeout=60, capture_output=True)

            if case == "reference":
                solve = run("solve.py")
                require(solve.returncode == 0, repr(solve.stderr))
            elif case != "empty":
                shutil.copytree(private / case, work, dirs_exist_ok=True)
            result = run("verify.py")
            require(result.returncode == expected and not result.stderr,
                    f"{task.name} {case} rc={result.returncode} {result.stderr!r}")
            print(task.name, case, "OK")


def summary():
    with (ROOT / "results/records.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    seen, primary, configs = set(), {}, set()
    for row in rows:
        name, run = row["task_id"], row["run_id"]
        require(name in IDS and run and run not in seen, "Unknown task or duplicate run")
        seen.add(run)
        require(row["primary"] in {"0", "1"}, "Use primary=0 or 1")
        if row["primary"] == "1":
            require(name not in primary and row["status"] in {"PASS", "FAIL", "TIMEOUT"},
                    "Duplicate or invalid primary result: " + name)
            require(all(row[k] for k in ["version", "task_commit", "config_sha256",
                                        "trace_path", "score_path"]), "Missing evidence fields")
            configs.add(row["config_sha256"])
            primary[name] = row["status"]
    require(len(configs) <= 1, "Mixed baseline configuration")
    n = len(primary)
    print(f"runs={len(rows)} primary={n}/50")
    if n:
        passed = list(primary.values()).count("PASS")
        print(f"Observed pass rate: {passed}/{n} = {passed/n:.1%}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["new", "check", "summary"])
    parser.add_argument("target", nargs="?")
    args = parser.parse_args()
    if args.action == "new":
        new(args.target or "")
    elif args.action == "summary":
        summary()
    elif args.target:
        require(args.target in IDS, "Use task-001 through task-050")
        check(TASKS / args.target)
    else:
        check(ROOT / "example")
        for folder in sorted(TASKS.glob("task-*")):
            require(folder.name in IDS, "Invalid ID")
            check(folder)
