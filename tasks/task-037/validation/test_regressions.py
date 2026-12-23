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
READONLY_FILES = ["products.csv", "promos.csv", "pricing_policy.json"]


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
        spec = importlib.util.spec_from_file_location(f"verify_037_{stage}", verify_py)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        assert not mod.strict_equal(0, False)
        assert not mod.strict_equal(1, True)
        assert not mod.strict_equal(800, 800.0)

        with tempfile.TemporaryDirectory() as tmp:
            # Valid baseline
            wd = make_workdir(tmp, stage)
            rc, out = run_verifier(stage, wd)
            assert rc == 0 and all(out.values()), f"{stage} baseline failed: {rc} {out}"

            # Equivalent compact key-reordered JSON
            wd = make_workdir(tmp, stage)
            p = wd / "promo_audit.json"
            data = json.loads(p.read_text(encoding="utf-8-sig"))
            p.write_text(json.dumps(reorder_json(data), separators=(",", ":")), encoding="utf-8")
            rc, out = run_verifier(stage, wd)
            assert rc == 0 and all(out.values()), f"{stage} equivalent failed: {rc} {out}"

            # Type confusion (float vs int, bool vs int)
            for bad_val in (float(data["SKU-001"]["final_price"]), True):
                wd = make_workdir(tmp, stage)
                p = wd / "promo_audit.json"
                bad = json.loads(p.read_text(encoding="utf-8-sig"))
                bad["SKU-001"]["final_price"] = bad_val
                p.write_text(json.dumps(bad), encoding="utf-8")
                rc, out = run_verifier(stage, wd)
                assert rc == 1 and out["promo_audit.json"] is False, f"{stage} type swap {bad_val!r} passed: {rc} {out}"

            # Specific policy deletion (D5 P1-037-1)
            wd = make_workdir(tmp, stage)
            pol_p = wd / "pricing_policy.json"
            pol = json.loads(pol_p.read_text(encoding="utf-8-sig"))
            del pol["rules"]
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

    print("task-037 regressions: PASS")


if __name__ == "__main__":
    main()
