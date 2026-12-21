"""Create pending review forms from committed files only. No task code is executed."""
import argparse
import json
from pathlib import Path
import subprocess
import tomllib

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True, encoding="utf-8").strip()


def render(sha, number, reviewer, round_no):
    task = f"task-{number:03}"
    def read(path):
        return git("show", f"{sha}:{path}").lstrip("\ufeff")

    spec = tomllib.loads(read(f"tasks/{task}/task.toml"))
    meta = json.loads(read(f"tasks/{task}/validation/metadata.json"))
    if reviewer.strip().lstrip("@").casefold() == meta["author"].strip().lstrip("@").casefold():
        raise ValueError(f"{task} 不能由作者自审")
    runs = git("ls-tree", "--name-only", f"{sha}:results/{task}").splitlines()
    primary = []
    for run in runs:
        if run.startswith("run-"):
            result = json.loads(read(f"results/{task}/{run}/result.json"))
            if result["primary"]:
                primary.append(f"{run} · {result['task_version']} · {result['status']}")
    values = dict(TASK=task, ROUND=str(round_no), VERSION=spec["task"]["version"],
                  CATEGORY=meta["category"], LEVEL=meta["difficulty"], AUTHOR=meta["author"],
                  REVIEWER=reviewer, SHA=sha, PRIMARY=" / ".join(primary) or "未找到",
                  URL=f"https://github.com/lcdmiku/agent-benchmark-hw3/tree/{sha}",
                  STAGES=" → ".join(step["name"] for step in spec["steps"]))
    text = (ROOT / "templates/peer-review.md").read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace(f"@{key}@", value)
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("numbers", nargs="+", type=int, choices=range(1, 51), metavar="NNN")
    parser.add_argument("--reviewer", required=True)
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--round", type=int, default=1)
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    if args.round < 1 or not args.reviewer.strip().lstrip("@"):
        parser.error("请提供有效的审核人及正整数轮次")
    try:
        sha = git("rev-parse", "--verify", "--end-of-options", args.ref + "^{commit}")
        forms = {}
        for number in dict.fromkeys(args.numbers):
            path = ROOT / "reviews/peer" / f"task-{number:03}" / f"r{args.round:02}.md"
            if path.exists() and not args.preview:
                parser.error(f"{path} 已存在，复核请指定新的 --round")
            forms[path] = render(sha, number, args.reviewer, args.round)
        for path, text in forms.items():
            if args.preview:
                print(text)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("x", encoding="utf-8") as out:
                    out.write(text)
                print(path.relative_to(ROOT))
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        parser.error(f"无法生成审核表，请核对送审提交、题号及材料。{exc}")


if __name__ == "__main__":
    main()
