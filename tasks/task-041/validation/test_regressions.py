import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TASK_DIR = Path(__file__).resolve().parent.parent
ENV_DIR = TASK_DIR / "environment" / "workspace"
STAGES = ["initial", "revision"]
# gateway_engine.py is intentionally editable by the agent
READONLY_FILES = ["gateway_policy.json", "routes.json", "sample_requests.json"]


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
        verify_py = TASK_DIR / "steps" / stage / "tests" / "verify.py"
        spec = importlib.util.spec_from_file_location(f"verify_041_{stage}", verify_py)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        assert not mod.strict_equal(0, False)
        assert not mod.strict_equal(1, True)
        assert not mod.strict_equal(200, 200.0)

        with tempfile.TemporaryDirectory() as tmp:
            # Valid baseline
            wd = make_workdir(tmp, stage)
            rc, out = run_verifier(stage, wd)
            assert rc == 0 and all(out.values()), f"{stage} baseline failed: {rc} {out}"

            # Equivalent compact key-reordered JSON
            wd = make_workdir(tmp, stage)
            p = wd / "conflict_report.json"
            data = json.loads(p.read_text(encoding="utf-8-sig"))
            p.write_text(json.dumps(reorder_json(data), separators=(",", ":")), encoding="utf-8")
            rc, out = run_verifier(stage, wd)
            assert rc == 0 and all(out.values()), f"{stage} equivalent failed: {rc} {out}"

            # Engine returning bool False instead of int 0 must fail
            wd = make_workdir(tmp, stage)
            eng_p = wd / "gateway_engine.py"
            eng_code = eng_p.read_text(encoding="utf-8")
            wrapper = eng_code + """
_orig_eval = evaluate_request
def evaluate_request(req, routes, policy):
    res = _orig_eval(req, routes, policy)
    if res.get("effective_rate_limit") == 0:
        res = dict(res)
        res["effective_rate_limit"] = False
    return res
"""
            eng_p.write_text(wrapper, encoding="utf-8")
            rc, out = run_verifier(stage, wd)
            assert rc == 1 and out["gateway_engine.py"] is False, f"{stage} engine bool/int swap passed: {rc} {out}"

            if stage == "revision":
                # Float/bool confusion in effective_policy.json
                wd = make_workdir(tmp, stage)
                ep = wd / "effective_policy.json"
                pol = json.loads(ep.read_text(encoding="utf-8-sig"))
                pol["global_max_rpm"] = 200.0
                ep.write_text(json.dumps(pol), encoding="utf-8")
                rc, out = run_verifier(stage, wd)
                assert rc == 1 and out["effective_configs"] is False, f"{stage} policy float swap passed: {rc} {out}"

                # Bool/int confusion in effective_routes.json (R02.rate_limit = False)
                wd = make_workdir(tmp, stage)
                er = wd / "effective_routes.json"
                routes = json.loads(er.read_text(encoding="utf-8-sig"))
                for r in routes:
                    if r["rule_id"] == "R02":
                        r["rate_limit"] = False
                er.write_text(json.dumps(routes), encoding="utf-8")
                rc, out = run_verifier(stage, wd)
                assert rc == 1 and out["effective_configs"] is False, f"{stage} route bool swap passed: {rc} {out}"

            # Specific policy deletion (D5 P1-041-1)
            wd = make_workdir(tmp, stage)
            pol_p = wd / "gateway_policy.json"
            pol = json.loads(pol_p.read_text(encoding="utf-8-sig"))
            del pol["region_caps"]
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

    print("task-041 regressions: PASS")


if __name__ == "__main__":
    main()
