"""Run an isolated Task-047 baseline. Run from a clean checkout with python -I."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

import yaml
from dotenv import dotenv_values
from platformdirs import user_config_dir

TASK = Path(__file__).resolve().parents[1]
ROOT = TASK.parents[1]
IMAGE = "hw3-task047:1.0.0"
ALIAS = "deepseek-flash"
API = "https://api.deepseek.com"
OUTPUTS = {"overrides.json", "effective.json"}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def read(path):
    return json.loads(path.read_text("utf-8"))


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", "utf-8", newline="\n")


def append(path, data):
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(data, ensure_ascii=False) + "\n")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def command(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True, encoding="utf-8", timeout=60).strip()


def public(message):
    item = {k: message[k] for k in ("role", "content", "tool_call_id") if k in message}
    if message.get("tool_calls"):
        item["tool_calls"] = [{k: call[k] for k in ("id", "type", "function")} for call in message["tool_calls"]]
    return item


def history_hash(messages):
    data = [public(m) for m in messages]
    return sha(json.dumps(data, sort_keys=True, ensure_ascii=False).encode())


def record_trace(dest, stage, agent, history, failed):
    messages = agent.messages
    if not messages:
        return
    count = len(history)
    require(history_hash(messages[1:1 + count]) == history_hash(history), "Replay mismatch")
    fresh = [messages[0], *messages[1 + count:]]
    for index, msg in enumerate(fresh):
        extra = msg.get("extra", {})
        response = extra.get("response") or {}
        event = dict(stage=stage["name"], index=index, message=public(msg))
        if failed and msg["role"] == "exit":
            event["message"]["content"] = extra.get("exit_status", "error")
        if msg["role"] == "tool":
            event["returncode"] = extra.get("returncode")
        if response and isinstance(response, dict):
            usage = response.get("usage") or {}
            event.update(model=response.get("model"), id=response.get("id"), usage=usage)
            for field, key in [("input_tokens", "prompt_tokens"), ("output_tokens", "completion_tokens")]:
                if key not in usage or stage[field] is None:
                    stage[field] = None
                else:
                    stage[field] += usage[key]
        append(dest / "trace.jsonl", event)


def snapshot(env, folder, key):
    work = folder / "workspace"
    work.mkdir()
    subprocess.run(["docker", "cp", env.container_id + ":/work/.", str(work)], check=True, timeout=60)
    hashes = {}
    for path in sorted(work.rglob("*")):
        require(not path.is_symlink() and path.resolve().is_relative_to(work.resolve()), "Unexpected link")
        if path.is_file():
            data = path.read_bytes()
            require(key.encode() not in data, "Sensitive output")
            hashes[path.relative_to(work).as_posix()] = sha(data)
    save(folder / "snapshot.json", {"root": "workspace", "files": hashes, "missing": sorted(OUTPUTS - hashes.keys())})
    return work


def grade(dest, name, work):
    verify = TASK / "steps" / name / "tests/verify.py"
    result = subprocess.run([sys.executable, "-I", verify], cwd=work, timeout=60,
                            capture_output=True, encoding="utf-8")
    append(dest / "verifier.txt", dict(stage=name, exit_code=result.returncode,
                                       stdout=result.stdout, stderr=result.stderr))
    require(result.returncode in (0, 1) and not result.stderr, "Verifier error")
    return "PASS" if not result.returncode else "FAIL"


def stage_run(dest, stage, cfg, template, env, model, history, key):
    from minisweagent.agents.default import DefaultAgent

    class Replay(DefaultAgent):
        def add_messages(self, *messages):
            if not self.messages:
                system, user = messages
                messages = (system, *history, user)
            return super().add_messages(*messages)

    name = stage["name"]
    budget = cfg["budgets"][name]
    prompt = (TASK / "steps" / name / "instruction.md").read_text("utf-8")
    agent = Replay(model, env, **(template["agent"] | dict(step_limit=budget["max_steps"],
                   cost_limit=0, wall_time_limit_seconds=budget["timeout_sec"])))
    stage.update(replay_messages=len(history), replay_sha256=history_hash(history),
                 instruction_sha256=sha(prompt.encode()), input_tokens=0, output_tokens=0)
    print(name, "started, replay:", len(history), flush=True)
    started = time.monotonic()
    stage["status"] = "API_ERROR"
    os.environ["DEEPSEEK_API_KEY"] = key
    exit_status = None
    try:
        exit_status = agent.run(task=prompt)["exit_status"]
    finally:
        os.environ.pop("DEEPSEEK_API_KEY", None)
        stage.update(duration_sec=round(time.monotonic() - started, 3), calls=agent.n_calls,
                     exit_status=exit_status)
        record_trace(dest, stage, agent, history, exit_status is None)

    stage["status"] = "ENV_ERROR"
    work = snapshot(env, dest / name, key)
    stage["status"] = "VERIFIER_ERROR"
    status = grade(dest, name, work)
    if exit_status in ("LimitsExceeded", "TimeExceeded"):
        status = "TIMEOUT"
    elif exit_status != "Submitted":
        status = "FAIL"
    stage.update(status=status, reward=int(status == "PASS"))
    updated = agent.messages[1:-1]  # keep prior turns, drop system and exit
    if exit_status == "Submitted" and updated and updated[-1]["role"] == "assistant":
        updated.pop()  # terminal tool call has no tool reply
    print(name, status, "calls:", agent.n_calls, "seconds:", stage["duration_sec"], flush=True)
    return updated


def run(run_id, key):
    import minisweagent
    from minisweagent.environments.docker import DockerEnvironment
    from minisweagent.models.litellm_model import LitellmModel

    require(re.fullmatch(r"run-[0-9]{3}", run_id), "Use run-NNN")
    require(not command("git", "status", "--porcelain", "--", "tasks/task-047", "configs/baseline.json"),
            "Commit the task first")
    commit = command("git", "rev-parse", "HEAD")
    task_record = read(TASK / "validation/metadata.json")
    base = read(ROOT / "configs/baseline.json")
    raw = (Path(minisweagent.__file__).parent / "config/mini.yaml").read_bytes()
    template = yaml.safe_load(raw)
    template["agent"].pop("mode", None)
    require(base["agent_version"] == minisweagent.__version__ == "2.4.6" and
            base["template_sha256"] == sha(raw) and base["agent_class"] == "DefaultAgent" and
            base["system_prompt_sha256"] == sha(template["agent"]["system_template"].encode()),
            "Agent or template mismatch")
    require(base["model"] == "deepseek-v4.1-flash-1214" and base["reasoning"] == "high" and
            base["enable_thinking"] and base["context_mode"] == "replay", "Review baseline change")
    body = {"thinking": {"type": "enabled"}, "reasoning_effort": base["reasoning"]}
    template["model"]["model_kwargs"] = dict(api_base=API, extra_body=body, timeout=90, num_retries=0)
    model = LitellmModel(model_name="deepseek/" + ALIAS, cost_tracking="ignore_errors", **template["model"])
    image_id = command("docker", "image", "inspect", IMAGE, "--format", "{{.Id}}")
    task_id = task_record["id"]
    root = ROOT / "results" / task_id
    dest = root / run_id
    require(not dest.exists(), "Run ID already used")
    env = DockerEnvironment(image=image_id, cwd="/work", container_timeout="40m",
                            run_args=["--rm", "--network=none", "--pull=never"], **template["environment"])
    try:
        network = command("docker", "inspect", env.container_id, "--format", "{{.HostConfig.NetworkMode}}")
        require(network == "none", "Unexpected network access")
        files = {p.name: sha(p.read_bytes()) for p in (TASK / "environment/workspace").iterdir()}
        observed = command("docker", "exec", env.container_id, "sh", "-c", "ls -A /work").splitlines()
        require(sorted(files) == sorted(observed), "Wrong initial workspace")
        for name, digest in files.items():
            require(command("docker", "exec", env.container_id, "sha256sum", name).split()[0] == digest,
                    "Wrong input data")
        command(sys.executable, "-I", "-X", "utf8", "bench.py", "init-result", task_id, run_id)
        cfg = read(dest / "config.json")
        record = read(dest / "result.json")
        cfg.update(provider="DeepSeek", endpoint=API, request_model=ALIAS, request_extra_body=body,
                   model_mapping="https://api-docs.deepseek.com/updates/ (2026-12-14)",
                   network=False, token_limit="provider default", image=IMAGE, environment_digest=image_id,
                   litellm=version("litellm"), python=sys.version.split()[0], status="frozen",
                   agent_commit="a83fcae82d2a08f0ee0c688f9d137b3566c097f8",
                   container_python=command("docker", "exec", env.container_id, "python", "-V"),
                   command_timeout_sec=30, api_timeout_sec=90, max_query_attempts=2,
                   cpu_memory_limits="Docker Desktop defaults", cost_limit=0, inputs=files)
        save(dest / "config.json", cfg)
        record.update(task_commit=commit, runner="mini-docker-deepseek", started_at=datetime.now(timezone.utc).isoformat())
        save(dest / "result.json", record)
        history = []
        completed = []
        for stage in record["stages"]:
            completed.append(stage)
            try:
                history = stage_run(dest, stage, cfg, template, env, model, history, key)
            except Exception as exc:
                detail = dict(stage=stage["name"], error=type(exc).__name__, status=stage["status"])
                append(dest / "trace.jsonl", detail)
                append(dest / "verifier.txt", detail)
                raise
            finally:
                for field in ("input_tokens", "output_tokens", "duration_sec"):
                    values = [p.get(field) for p in completed]
                    record[field] = None if None in values else round(sum(values), 3)
                record.update(status=stage["status"], reward=stage["reward"])
                save(dest / "result.json", record)
        previous = [read(p) for p in root.glob("*/result.json") if p.parent != dest]
        record["primary"] = not any(p["primary"] and p["task_version"] == record["task_version"] for p in previous)
        record["finished_at"] = datetime.now(timezone.utc).isoformat()
        save(dest / "result.json", record)
    finally:
        cid, env.container_id = env.container_id, None
        command("docker", "rm", "-f", cid)  # also works on Windows
    print(command(sys.executable, "-I", "bench.py", "check-result", task_id))


if __name__ == "__main__":
    require(sys.flags.isolated and len(sys.argv) == 2, "Use python -I run_baseline.py run-NNN")
    secret = os.environ.pop("DEEPSEEK_API_KEY", None)
    if not secret:
        secret = dotenv_values(Path(user_config_dir("mini-swe-agent")) / ".env",
                               interpolate=False).get("DEEPSEEK_API_KEY")
    require(secret, "DeepSeek credential unavailable")
    for name in list(os.environ):
        if name.startswith(("MSWEA_", "LITELLM_", "DEEPSEEK_", "OPENAI_")):
            del os.environ[name]
    with tempfile.TemporaryDirectory() as isolated:
        os.environ.update(MSWEA_GLOBAL_CONFIG_DIR=isolated, MSWEA_SILENT_STARTUP="1",
                          PYTHON_DOTENV_DISABLED="1", LITELLM_LOCAL_MODEL_COST_MAP="True",
                          MSWEA_MODEL_RETRY_STOP_AFTER_ATTEMPT="2")
        run(sys.argv[1], secret)
