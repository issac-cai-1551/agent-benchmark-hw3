import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TASK_DIR = Path(__file__).resolve().parent.parent
ENV_DIR = TASK_DIR / "environment" / "workspace"
STAGES = ["initial", "revision"]
READONLY_FILES = [
    "precedence_policy.json",
    "global_defaults.json",
    "services.json",
    "env_constraints.json",
]


def run_verifier(stage, workdir):
    verify_py = TASK_DIR / "steps" / stage / "tests" / "verify.py"
    proc = subprocess.run(
        [sys.executable, "-I", str(verify_py)],
        cwd=workdir,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert proc.stderr == "", f"{stage}: unexpected stderr: {proc.stderr!r}"
    return proc.returncode, json.loads(proc.stdout)


def make_workdir(tmp, stage):
    wd = Path(tmp) / stage
    if wd.exists():
        shutil.rmtree(wd)
    shutil.copytree(ENV_DIR, wd)
    valid_dir = TASK_DIR / "validation" / stage / "valid"
    for f in valid_dir.iterdir():
        if f.is_file():
            shutil.copy2(f, wd / f.name)
    return wd


def reorder_json(obj):
    if isinstance(obj, dict):
        return {k: reorder_json(obj[k]) for k in reversed(list(obj.keys()))}
    if isinstance(obj, list):
        return [reorder_json(x) for x in obj]
    return obj


def main():
    for stage in STAGES:
        with tempfile.TemporaryDirectory() as tmp:
            # Valid baseline
            wd = make_workdir(tmp, stage)
            rc, out = run_verifier(stage, wd)
            assert rc == 0 and all(out.values()), f"{stage} baseline failed: {rc} {out}"

            # Equivalent compact key-reordered JSON
            wd = make_workdir(tmp, stage)
            p = wd / "effective_deployments.json"
            data = json.loads(p.read_text(encoding="utf-8-sig"))
            p.write_text(json.dumps(reorder_json(data), separators=(",", ":")), encoding="utf-8")
            rc, out = run_verifier(stage, wd)
            assert rc == 0 and all(out.values()), f"{stage} equivalent failed: {rc} {out}"

            # D5 P1-038-2: bool/int confusion (dev.checkout.frozen = 0)
            wd = make_workdir(tmp, stage)
            p = wd / "effective_deployments.json"
            bad = json.loads(p.read_text(encoding="utf-8-sig"))
            bad["dev"]["checkout"]["frozen"] = 0
            p.write_text(json.dumps(bad), encoding="utf-8")
            rc, out = run_verifier(stage, wd)
            assert rc == 1 and out["effective_deployments.json"] is False, f"{stage} bool/int swap passed: {rc} {out}"

            # Also check prod.checkout.frozen = 1
            wd = make_workdir(tmp, stage)
            p = wd / "effective_deployments.json"
            bad = json.loads(p.read_text(encoding="utf-8-sig"))
            bad["prod"]["checkout"]["frozen"] = 1
            p.write_text(json.dumps(bad), encoding="utf-8")
            rc, out = run_verifier(stage, wd)
            assert rc == 1 and out["effective_deployments.json"] is False, f"{stage} prod bool/int swap passed: {rc} {out}"

            # Specific policy deletion (D5 P1-038-1)
            wd = make_workdir(tmp, stage)
            pol_p = wd / "precedence_policy.json"
            pol = json.loads(pol_p.read_text(encoding="utf-8-sig"))
            del pol["security_hotfix_exception"]
            pol_p.write_text(json.dumps(pol, indent=2), encoding="utf-8")
            rc, out = run_verifier(stage, wd)
            assert rc == 1 and out["sources_intact"] is False, f"{stage} deleted key passed: {rc} {out}"

            # Every read-only input tampered (append byte)
            for name in READONLY_FILES:
                wd = make_workdir(tmp, stage)
                fp = wd / name
                fp.write_bytes(fp.read_bytes() + b"\n")
                rc, out = run_verifier(stage, wd)
                assert rc == 1 and out["sources_intact"] is False, f"{stage} tamper {name} passed: {rc} {out}"

    print("task-038 regressions: PASS")


if __name__ == "__main__":
    main()
