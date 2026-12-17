"""D7 fresh sessions: python -I -X utf8 scripts/run_d7_fresh.py 043 run-003 [--current-only]."""
import importlib.util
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

ROOT = Path(__file__).resolve().parents[1]


def compose(previous, current):
    """Put unmodified instructions into a single, newly templated user turn."""
    if not previous:
        return current
    parts = [f"【此前已发布的题面 {i}】\n{text}" for i, text in enumerate(previous, 1)]
    return "\n".join([*parts, "【本阶段题面】\n" + current])


def stage_run(b, dest, stage, cfg, template, env, model, previous, key):
    from minisweagent.agents.default import DefaultAgent

    name = stage["name"]
    budget = cfg["budgets"][name]
    current = (b.TASK / "steps" / name / "instruction.md").read_text("utf-8")
    if not cfg["resend_prior_instructions"]:
        b.require(not previous, "Unexpected prior instructions")
    prompt = compose(previous, current)
    agent = DefaultAgent(model, env, **(template["agent"] | dict(step_limit=budget["max_steps"],
                         cost_limit=0, wall_time_limit_seconds=budget["timeout_sec"])))
    stage.update(replay_messages=0, replay_sha256=b.history_hash([]),
                 resent_instructions=len(previous), prompt_sha256=b.sha(prompt.encode()),
                 instruction_sha256=b.sha(current.encode()), input_tokens=0, output_tokens=0)
    print(name, "fresh, earlier instructions:", len(previous), flush=True)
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
        b.record_trace(dest, stage, agent, [], exit_status is None)

    stage["status"] = "ENV_ERROR"
    b.require([x["role"] for x in agent.messages[:2]] == ["system", "user"]
              and sum(x["role"] == "user" for x in agent.messages) == 1
              and prompt in agent.messages[1]["content"], "Unexpected conversation")
    work = b.snapshot(env, dest / name, key)
    stage["status"] = "VERIFIER_ERROR"
    status = b.grade(dest, name, work)
    if exit_status in ("LimitsExceeded", "TimeExceeded"):
        status = "TIMEOUT"
    elif exit_status != "Submitted":
        status = "FAIL"
    stage.update(status=status, reward=int(status == "PASS"))
    print(name, status, "calls:", agent.n_calls, "seconds:", stage["duration_sec"], flush=True)
    if cfg["resend_prior_instructions"]:
        previous.append(current)


def restore_revision_048(b, dest, env):
    """Restore the interrupted run from verified files and reviewed local edits, with no API calls."""
    trace = (dest / "trace.jsonl").read_bytes()
    b.require(b.sha(trace) == "448b22709283270a1ce7699019df144323e9860d213545cc0da43b5efc8c6a71",
              "Unexpected trace or already resumed")
    events = [json.loads(line) for line in trace.splitlines()]
    for name in ("initial", "revision"):
        folder = dest / name
        saved = b.read(folder / "snapshot.json")["files"]
        actual = {p.name: b.sha(p.read_bytes()) for p in (folder / "workspace").iterdir()}
        b.require(actual == saved and set(saved) == {"timeline.csv", "chapters.json", "clips.csv", "markers.csv"},
                  "Checkpoint mismatch")
    cid = env.container_id
    for file in ("timeline.csv", "chapters.json"):
        b.command("docker", "cp", str(dest / "initial/workspace" / file), cid + ":/work/" + file)
    # These three commands previously generated both /work and /tmp/republish.{py,out}.
    # Only execute this pinned trace inside the clean, offline container.
    for line in (21, 25, 27):
        call = events[line - 1]["message"]["tool_calls"][0]
        cmd = json.loads(call["function"]["arguments"])["command"]
        proc = subprocess.run(["docker", "exec", "-i", cid, "bash", "-s"], input=cmd.encode(),
                              capture_output=True, check=True, timeout=30)
        expected = json.loads(events[line]["message"]["content"])["output"]
        b.require(proc.stdout.decode().replace("\r\n", "\n").strip() == expected.replace("\r\n", "\n").strip()
                  and not proc.stderr, "Reconstructed tool output mismatch")
    b.require(sorted(b.command("docker", "exec", cid, "ls", "-A", "/work").splitlines()) == sorted(saved),
              "Unexpected files")
    for file, digest in saved.items():
        b.require(b.command("docker", "exec", cid, "sha256sum", file).split()[0] == digest,
                  "Restored revision mismatch")
    print("Revision workspace matches all four hashes", flush=True)


def run(number, run_id, key, *, current_only=False, resume_048=False):
    import minisweagent
    from minisweagent.environments.docker import DockerEnvironment
    from minisweagent.models.litellm_model import LitellmModel

    task_id = "task-" + number
    # Reuse the original task's snapshot, grading, trace and Docker helpers unchanged.
    path = ROOT / "tasks" / task_id / "validation/run_baseline.py"
    spec = importlib.util.spec_from_file_location("baseline", path)
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    ref = ROOT / "results" / task_id / "run-001"
    dest = ref.parent / run_id
    require, command = b.require, b.command
    if resume_048:
        require((number, run_id, current_only) == ("048", "run-003", True), "Unsupported checkpoint")
        partial = b.read(dest / "result.json")
        require([s["status"] for s in partial["stages"]] == ["PASS", "PASS", None]
                and not any((dest / "rollback").iterdir()), "Not at the revision checkpoint")
    else:
        require(not dest.exists(), "Attempt already exists")
    baseline = b.read(ref / "config.json")
    original = b.read(ref / "result.json")
    require(original["primary"] and baseline["context_mode"] == "replay", "Missing paired baseline")
    tracked = ["tasks/" + task_id, "configs/baseline.json", "results/" + task_id + "/run-001",
               "scripts/run_d7_fresh.py"]
    require(not command("git", "status", "--porcelain", "--", *tracked), "Uncommitted inputs")
    command("git", "diff", "--exit-code", "--quiet", original["task_commit"], "HEAD", "--", *tracked[:2])
    base = b.read(ROOT / "configs/baseline.json")
    raw = (Path(minisweagent.__file__).parent / "config/mini.yaml").read_bytes()
    template = yaml.safe_load(raw)
    template["agent"].pop("mode", None)
    require(base["agent_version"] == minisweagent.__version__ == "2.4.6" and
            base["template_sha256"] == b.sha(raw) and base["agent_class"] == "DefaultAgent" and
            base["system_prompt_sha256"] == b.sha(template["agent"]["system_template"].encode()),
            "Agent or template mismatch")
    body = {"thinking": {"type": "enabled"}, "reasoning_effort": base["reasoning"]}
    template["model"]["model_kwargs"] = dict(api_base=b.API, extra_body=body, timeout=90, num_retries=0)
    model = LitellmModel(model_name="deepseek/" + b.ALIAS, cost_tracking="ignore_errors", **template["model"])
    image_id = command("docker", "image", "inspect", b.IMAGE, "--format", "{{.Id}}")
    require(image_id == baseline["environment_digest"], "Image mismatch")
    env = DockerEnvironment(image=image_id, cwd="/work", container_timeout="40m",
                            run_args=["--rm", "--network=none", "--pull=never"], **template["environment"])
    try:
        require(command("docker", "inspect", env.container_id, "--format",
                        "{{.HostConfig.NetworkMode}}") == "none", "Network enabled")
        files = {p.name: b.sha(p.read_bytes()) for p in (b.TASK / "environment/workspace").iterdir()}
        observed = command("docker", "exec", env.container_id, "sh", "-c", "ls -A /work").splitlines()
        require(sorted(files) == sorted(observed), "Wrong initial workspace")
        for name, digest in files.items():
            require(command("docker", "exec", env.container_id, "sha256sum", name).split()[0] == digest,
                    "Wrong input data")
        if not resume_048:
            command(sys.executable, "-I", "-X", "utf8", "bench.py", "init-result", task_id, run_id)
        cfg = baseline.copy() if resume_048 else b.read(dest / "config.json")
        record = b.read(dest / "result.json")
        cfg.update(provider="DeepSeek", endpoint=b.API, request_model=b.ALIAS, request_extra_body=body,
                   model_mapping="https://api-docs.deepseek.com/updates/ (2026-12-14)",
                   network=False, token_limit="provider default", image=b.IMAGE, environment_digest=image_id,
                   litellm=version("litellm"), python=sys.version.split()[0], status="frozen",
                   agent_commit="a83fcae82d2a08f0ee0c688f9d137b3566c097f8",
                   container_python=command("docker", "exec", env.container_id, "python", "-V"),
                   command_timeout_sec=30, api_timeout_sec=90, max_query_attempts=2,
                   cpu_memory_limits="Docker Desktop defaults", cost_limit=0, inputs=files)
        require(cfg == baseline and record["task_version"] == original["task_version"], "Baseline drift")
        cfg.update(context_mode="fresh", resend_prior_instructions=not current_only, replay_assistant_and_tools=False)
        if current_only:
            cfg["context_variant"] = "current_only"
        if resume_048:
            require(cfg == b.read(dest / "config.json") and record["task_commit"] == original["task_commit"],
                    "Checkpoint settings changed")
            restore_revision_048(b, dest, env)
            record["resume"] = dict(stage="rollback", reason="user pause", checkpoint="revision/snapshot.json",
                                    resumed_at=datetime.now(timezone.utc).isoformat(),
                                    runner_commit=command("git", "rev-parse", "HEAD"),
                                    discarded_partial_stage_usage="unavailable; excluded from totals")
        else:
            b.save(dest / "config.json", cfg)
            record.update(task_commit=original["task_commit"], runner_commit=command("git", "rev-parse", "HEAD"),
                          runner="mini-docker-deepseek-current-only" if current_only else "mini-docker-deepseek-fresh",
                          primary=False, paired_run="run-001",
                          started_at=datetime.now(timezone.utc).isoformat())
        b.save(dest / "result.json", record)
        previous, completed = [], record["stages"][:2] if resume_048 else []
        for stage in record["stages"][len(completed):]:
            completed.append(stage)
            try:
                stage_run(b, dest, stage, cfg, template, env, model, previous, key)
            except Exception as exc:
                detail = dict(stage=stage["name"], error=type(exc).__name__, status=stage["status"])
                b.append(dest / "trace.jsonl", detail)
                b.append(dest / "verifier.txt", detail)
                raise
            finally:
                for field in ("input_tokens", "output_tokens", "duration_sec"):
                    values = [p.get(field) for p in completed]
                    record[field] = None if None in values else round(sum(values), 3)
                record.update(status=stage["status"], reward=stage["reward"])
                b.save(dest / "result.json", record)
        record["finished_at"] = datetime.now(timezone.utc).isoformat()
        b.save(dest / "result.json", record)
    finally:
        cid, env.container_id = env.container_id, None
        command("docker", "rm", "-f", cid)
    print(command(sys.executable, "-I", "bench.py", "check-result", task_id))


if __name__ == "__main__":
    if (not sys.flags.isolated or len(sys.argv) < 3
            or sys.argv[3:] not in ([], ["--current-only"], ["--current-only", "--resume-048"])
            or not re.fullmatch(r"04[3-9]", sys.argv[1])
            or not re.fullmatch(r"run-[0-9]{3}", sys.argv[2])):
        raise SystemExit(__doc__)
    secret = os.environ.pop("DEEPSEEK_API_KEY", None)
    if not secret:
        secret = dotenv_values(Path(user_config_dir("mini-swe-agent")) / ".env",
                               interpolate=False).get("DEEPSEEK_API_KEY")
    if not secret:
        raise SystemExit("DeepSeek credential unavailable")
    for name in list(os.environ):
        if name.startswith(("MSWEA_", "LITELLM_", "DEEPSEEK_", "OPENAI_")):
            del os.environ[name]
    with tempfile.TemporaryDirectory() as isolated:
        os.environ.update(MSWEA_GLOBAL_CONFIG_DIR=isolated, MSWEA_SILENT_STARTUP="1",
                          PYTHON_DOTENV_DISABLED="1", LITELLM_LOCAL_MODEL_COST_MAP="True",
                          MSWEA_MODEL_RETRY_STOP_AFTER_ATTEMPT="2")
        run(sys.argv[1], sys.argv[2], secret, current_only=bool(sys.argv[3:]), resume_048="--resume-048" in sys.argv)
