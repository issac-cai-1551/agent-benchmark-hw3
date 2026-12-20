"""Generalized multi-stage baseline runner for D5 tasks (task-029 .. task-035).

Usage (inside WSL / Linux with Docker + mini-swe-agent==2.4.6 + BAILIAN_API_KEY):
    python3 scripts/run_d5_task.py task-030 run-001 --build --primary
"""
import argparse
import hashlib
import importlib.metadata
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import yaml
import minisweagent
from minisweagent.agents.default import DefaultAgent
from minisweagent.environments.docker import DockerEnvironment
from minisweagent.models.litellm_model import LitellmModel

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import bench  # noqa: E402


def read_json(p: Path):
    return json.loads(p.read_text("utf-8"))


def save_json(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", "utf-8", newline="\n")


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def clean_snapshot_copy(work: Path) -> None:
    for pycache in list(work.rglob("__pycache__")):
        if pycache.is_dir() and not pycache.is_symlink():
            shutil.rmtree(pycache)
    for pyc in list(work.rglob("*.py[cod]")):
        if pyc.is_file() and not pyc.is_symlink():
            pyc.unlink()


def ensure_image(task_dir: Path, image: str, force_build: bool) -> str:
    inspect = subprocess.run(
        ["docker", "image", "inspect", image, "--format", "{{.Id}}"],
        capture_output=True,
        text=True,
    )
    if force_build or inspect.returncode != 0:
        subprocess.run(
            ["docker", "build", "-t", image, str(task_dir / "environment")],
            check=True,
        )
        inspect = subprocess.run(
            ["docker", "image", "inspect", image, "--format", "{{.Id}}"],
            capture_output=True,
            text=True,
            check=True,
        )
    return inspect.stdout.strip()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run official mini-swe-agent 2.4.6 replay baseline on a D5 task.")
    parser.add_argument("task_id", help="Task ID, e.g. task-030")
    parser.add_argument("run_id", help="Run ID, e.g. run-001")
    parser.add_argument("--image", help="Docker image tag (default: hw3-taskNNN:v1)")
    parser.add_argument("--build", action="store_true", help="Build/rebuild task Docker image before running")
    parser.add_argument("--primary", action="store_true", help="Freeze config and mark run as primary if valid")
    args = parser.parse_args()

    if minisweagent.__version__ != "2.4.6":
        raise SystemExit(f"Expected mini-swe-agent 2.4.6, got {minisweagent.__version__}")

    task_dir = bench.task(args.task_id)
    dest = bench.run_dir(args.task_id, args.run_id)
    rel = task_dir.relative_to(ROOT).as_posix()
    subprocess.run(["git", "cat-file", "-e", "HEAD:" + rel + "/task.toml"], cwd=ROOT, check=True)
    if subprocess.check_output(["git","status","--porcelain","--untracked-files=all","--",rel,"scripts/run_d5_task.py","bench.py","configs/baseline.json"],cwd=ROOT):
        raise SystemExit("Commit task, runner and baseline changes first")
    if not (dest / "result.json").is_file():
        bench.init_run(args.task_id, args.run_id)
    if (dest / "trace.jsonl").exists():
        raise SystemExit(f"Run directory {dest} already has trace.jsonl; use a fresh run ID")

    image = args.image or f"hw3-{args.task_id.replace('-', '')}:v1"
    image_digest = ensure_image(task_dir, image, args.build or args.primary)

    model_name = "deepseek-v4.1-flash-1214"
    raw_yaml = Path(minisweagent.__file__).parent / "config/mini.yaml"
    base = yaml.safe_load(raw_yaml.read_text("utf-8"))
    base["agent"].pop("mode", None)
    base["agent"]["cost_limit"] = 0

    os.environ["OPENAI_API_KEY"] = os.environ["BAILIAN_API_KEY"]
    os.environ["OPENAI_API_BASE"] = os.environ["BAILIAN_BASE_URL"].rstrip("/")
    base["model"]["model_kwargs"] = dict(
        extra_body=dict(enable_thinking=True, reasoning_effort="high"),
        timeout=150,
        num_retries=1,
    )
    model = LitellmModel(model_name="openai/" + model_name, cost_tracking="ignore_errors", **base["model"])

    cfg = read_json(dest / "config.json")
    result = read_json(dest / "result.json")
    cfg.update(
        agent="mini-swe-agent",
        agent_version="2.4.6",
        agent_commit="a83fcae82d2a08f0ee0c688f9d137b3566c097f8",
        model=model_name,
        provider="Bailian",
        reasoning="high",
        enable_thinking=True,
        tools=["bash"],
        network=False,
        context_mode="replay",
        token_limit="provider default",
        environment_digest=image_digest,
        system_prompt_sha256=hashlib.sha256(base["agent"]["system_template"].encode("utf-8")).hexdigest(),
        template_sha256=sha256_file(raw_yaml),
        litellm=importlib.metadata.version("litellm"),
    )
    save_json(dest / "config.json", cfg)

    task_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    result.update(
        task_commit=task_commit,
        runner="mini-docker",
        input_tokens=0,
        output_tokens=0,
        duration_sec=0,
    )
    save_json(dest / "result.json", result)

    Path("runs").mkdir(exist_ok=True)
    env = DockerEnvironment(image=image, cwd="/work", run_args=["--rm", "--network=none"], **base["environment"])
    history = []
    print("started", args.task_id, args.run_id, "mini-swe-agent", minisweagent.__version__, flush=True)

    class Replay(DefaultAgent):
        def add_messages(self, *msgs):
            if not self.messages and history:
                msgs = (msgs[0], *history, msgs[-1])
            return super().add_messages(*msgs)

    try:
        previous = None
        handoffs = []
        for part in result["stages"]:
            key = part["name"]
            dst = dest / key
            step = task_dir / "steps" / key
            budget = cfg["budgets"][key]
            if args.task_id == "task-050":
                import desk050
                desk050.start(env.container_id, key)
            setup = step / "workdir/setup.sh"
            if setup.is_file():
                subprocess.run(["docker", "exec", "-i", "-w", "/work", env.container_id,
                                "sh", "-s"], input=setup.read_bytes(), check=True)
            agent = Replay(
                model,
                env,
                **(
                    base["agent"]
                    | dict(
                        step_limit=budget["max_steps"],
                        wall_time_limit_seconds=budget["timeout_sec"],
                        output_path=Path("runs") / f"{args.task_id}-{args.run_id}-{key}.json",
                    )
                ),
            )
            start = time.monotonic()
            exitinfo = agent.run(task=(step / "instruction.md").read_text("utf-8"))
            elapsed = round(time.monotonic() - start, 3)

            fresh = [agent.messages[0]] + agent.messages[1 + len(history):]
            with (dest / "trace.jsonl").open("a", encoding="utf-8", newline="\n") as f:
                for m in fresh:
                    response = m.get("extra", {}).get("response") or {}
                    usage = response.get("usage") or {}
                    result["input_tokens"] += usage.get("prompt_tokens") or 0
                    result["output_tokens"] += usage.get("completion_tokens") or 0
                    public = {k: m[k] for k in ("role", "content", "tool_calls", "tool_call_id") if k in m}
                    print(
                        json.dumps(
                            dict(
                                stage=key,
                                message=public,
                                usage=usage,
                                model=response.get("model"),
                                id=response.get("id"),
                            ),
                            ensure_ascii=False,
                        ),
                        file=f,
                    )

            history = agent.messages[1:-1]
            if history and history[-1]["role"] == "assistant" and history[-1].get("tool_calls"):
                history = history[:-1]

            work = dst / "workspace"
            work.mkdir()
            subprocess.run(["docker", "cp", env.container_id + ":/work/.", str(work)], check=True)
            if any(p.is_symlink() or not (p.is_file() or p.is_dir()) for p in work.rglob("*")):
                raise ValueError("Unexpected snapshot file type")
            clean_snapshot_copy(work)
            if args.task_id == "task-050":
                desk050.archive(env.container_id, work, handoffs)
            save_json(
                dst / "snapshot.json",
                {p.relative_to(work).as_posix(): sha256_file(p) for p in sorted(work.rglob("*")) if p.is_file()},
            )

            # Never import or execute submitted code on the host.
            grade = subprocess.run([
                "docker", "run", "--rm", "--network=none", "--cap-drop=ALL",
                "--security-opt=no-new-privileges", "--memory=1g", "--cpus=2",
                "--pids-limit=128", "--read-only", "--tmpfs", "/tmp:size=256m",
                *(["-v", f"{previous}:/previous:ro", "-e", "D5_PREVIOUS=/previous"] if previous else []),
                "-v", f"{work}:/snapshot:ro", "-v", f"{step / 'tests'}:/grader:ro",
                "-w", "/tmp", "python:3.12-slim-bookworm", "sh", "-ec",
                "cp -R /snapshot /tmp/work && cd /tmp/work && exec python -I /grader/verify.py"
            ], capture_output=True, text=True, timeout=100)
            previous = work
            if grade.returncode not in (0, 1) or grade.stderr:
                raise RuntimeError(f"Grader failure {key}: {grade.returncode} {grade.stderr}")
            with (dest / "verifier.txt").open("a", encoding="utf-8", newline="\n") as f:
                print(key, grade.returncode, grade.stdout.strip(), file=f)

            status = "PASS" if grade.returncode == 0 else "FAIL"
            if exitinfo["exit_status"] in ("LimitsExceeded", "TimeExceeded"):
                status = "TIMEOUT"
            part.update(
                status=status,
                reward=int(status == "PASS"),
                exit_status=exitinfo["exit_status"],
                calls=agent.n_calls,
                duration_sec=elapsed,
            )
            result.update(
                status=status,
                reward=part["reward"],
                duration_sec=round(result["duration_sec"] + elapsed, 3),
            )
            save_json(dest / "result.json", result)
            print(args.task_id, part, flush=True)

        if args.primary and result["status"] in bench.VALID:
            cfg["status"] = "frozen"
            result["primary"] = True
            save_json(dest / "config.json", cfg)
            save_json(dest / "result.json", result)

        bench.validate(dest)
        print("validated", dest, "status=", result["status"], "primary=", result["primary"], flush=True)
    finally:
        env.cleanup()


if __name__ == "__main__":
    main()
