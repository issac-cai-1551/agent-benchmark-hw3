import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections import Counter
from pathlib import Path

BASELINE_SHA256 = "2c55a7ab7e760d282d56165bdeef78ce5b0fb47713bb1b4933100324cc7c9395"
ENVS = ("dev", "staging", "prod")
ROLES = ("viewer", "analyst", "auditor", "admin")

EXPECTED_ENV_DOCS = {
    "dev": {
        "environment": "dev",
        "features": {
            "async_worker": True,
            "audit_log_export": True,
            "batch_export_v2": True,
            "core_dashboard": True,
            "query_sandbox": True,
            "sync_export": False,
            "user_admin": True,
        },
        "active_actions": {
            "batch_export_v2": ["admin", "analyst"],
            "export_audit_log": ["admin", "auditor"],
            "export_report": [],
            "manage_users": ["admin"],
            "run_adhoc_query": ["admin", "analyst"],
            "view_dashboard": ["admin", "analyst", "auditor", "viewer"],
        },
    },
    "staging": {
        "environment": "staging",
        "features": {
            "async_worker": True,
            "audit_log_export": True,
            "batch_export_v2": True,
            "core_dashboard": True,
            "query_sandbox": True,
            "sync_export": False,
            "user_admin": True,
        },
        "active_actions": {
            "batch_export_v2": ["admin", "analyst"],
            "export_audit_log": ["admin", "auditor"],
            "export_report": [],
            "manage_users": ["admin"],
            "run_adhoc_query": ["admin", "analyst"],
            "view_dashboard": ["admin", "analyst", "auditor", "viewer"],
        },
    },
    "prod": {
        "environment": "prod",
        "features": {
            "async_worker": False,
            "audit_log_export": True,
            "batch_export_v2": False,
            "core_dashboard": True,
            "query_sandbox": False,
            "sync_export": True,
            "user_admin": True,
        },
        "active_actions": {
            "batch_export_v2": [],
            "export_audit_log": ["admin", "auditor"],
            "export_report": ["admin", "analyst"],
            "manage_users": ["admin"],
            "run_adhoc_query": [],
            "view_dashboard": ["admin", "analyst", "auditor", "viewer"],
        },
    },
}

EXPECTED_SMOKE = {
    "dev": [
        "suite_async_worker",
        "suite_audit_export",
        "suite_batch_export_v2",
        "suite_dashboard",
        "suite_sandbox",
        "suite_user_admin",
    ],
    "staging": [
        "suite_async_worker",
        "suite_audit_export",
        "suite_batch_export_v2",
        "suite_dashboard",
        "suite_sandbox",
        "suite_user_admin",
    ],
    "prod": [
        "suite_audit_export",
        "suite_dashboard",
        "suite_sync_export",
        "suite_user_admin",
    ],
}

EXPECTED_LOGS = [
    {
        "stage": "initial",
        "changed_envs": ["dev", "prod", "staging"],
        "changes": {
            "dev": {
                "activated": ["core_dashboard", "query_sandbox", "sync_export", "user_admin"],
                "deactivated": [],
            },
            "prod": {
                "activated": ["core_dashboard", "sync_export", "user_admin"],
                "deactivated": [],
            },
            "staging": {
                "activated": ["core_dashboard", "query_sandbox", "sync_export", "user_admin"],
                "deactivated": [],
            },
        },
    },
    {
        "stage": "rollout",
        "changed_envs": ["dev", "prod", "staging"],
        "changes": {
            "dev": {
                "activated": ["async_worker", "audit_log_export", "batch_export_v2"],
                "deactivated": ["sync_export"],
            },
            "prod": {
                "activated": ["async_worker", "audit_log_export", "batch_export_v2"],
                "deactivated": ["sync_export"],
            },
            "staging": {
                "activated": ["async_worker", "audit_log_export", "batch_export_v2"],
                "deactivated": ["sync_export"],
            },
        },
    },
    {
        "stage": "hotfix",
        "changed_envs": ["prod"],
        "changes": {
            "prod": {
                "activated": ["sync_export"],
                "deactivated": ["async_worker", "batch_export_v2"],
            }
        },
    },
]

EVAL_HARNESS = r"""
import contextlib, io, json, sys

_orig_stdout = sys.stdout
expected_docs = json.loads(sys.argv[1])
ok = False

def run_test():
    from engine.evaluator import PolicyEvaluator
    ev = PolicyEvaluator()
    from itertools import combinations
    for env, doc in expected_docs.items():
        base = doc["features"]
        for size in range(len(base)+1):
            for subset in combinations(base, size):
                disabled = set(subset) | {"unknown"}
                core = "core_dashboard" not in disabled
                wanted = {k: core and v and k not in disabled for k, v in base.items()}
                if "async_worker" in base:
                    wanted["batch_export_v2"] &= wanted["async_worker"]
                    wanted["sync_export"] = core and "sync_export" not in disabled and not wanted["batch_export_v2"]
                if ev.effective_features(env, force_disable=disabled) != wanted:
                    return False
                actions = {"view_dashboard": "core_dashboard", "export_report": "sync_export",
                           "run_adhoc_query": "query_sandbox", "manage_users": "user_admin",
                           "batch_export_v2": "batch_export_v2", "export_audit_log": "audit_log_export"}
                for action, roles in doc["active_actions"].items():
                    # The suspended sync action can reactivate when batch export is disabled.
                    if action == "export_report":
                        roles = ["admin", "analyst"]
                    for role in ("admin", "viewer", "analyst", "auditor"):
                        expected = wanted[actions[action]] and role in roles
                        if ev.can_access(env, role, action, force_disable=list(subset)) is not expected:
                            return False
    for env, doc in expected_docs.items():
        feats = ev.effective_features(env)
        if not isinstance(feats, dict) or feats != doc["features"]:
            return False
        if any(type(v) is not bool for v in feats.values()):
            return False
        for act, allowed_roles in doc["active_actions"].items():
            for role in ("viewer", "analyst", "auditor", "admin"):
                ans = ev.can_access(env, role, act)
                if type(ans) is not bool or ans != (role in allowed_roles):
                    return False
        if ev.can_access(env, "admin", "nonexistent_action") is not False:
            return False

    def valid_feat_map(d, keys):
        return isinstance(d, dict) and set(d) == set(keys) and all(type(v) is bool for v in d.values())

    all_keys = list(expected_docs["dev"]["features"])
    if ev.effective_features("dev", force_disable={"nonexistent_feature"}) != expected_docs["dev"]["features"]:
        return False
    if ev.can_access("prod", "analyst", "export_report", force_disable={"nonexistent_feature"}) is not True:
        return False

    # Disabling batch_export_v2 on staging leaves async_worker True and unsuspends sync_export -> True
    sim = ev.effective_features("staging", force_disable={"batch_export_v2"})
    if not valid_feat_map(sim, all_keys) or sim["async_worker"] is not True or sim["batch_export_v2"] is not False or sim["sync_export"] is not True:
        return False
    if ev.can_access("staging", "analyst", "export_report", force_disable=["batch_export_v2"]) is not True:
        return False

    # Disabling sync_export directly on prod (where batch_export_v2 is already inactive) turns sync_export False
    off_prod_sync = ev.effective_features("prod", force_disable={"sync_export"})
    if not valid_feat_map(off_prod_sync, all_keys) or off_prod_sync["sync_export"] is not False or off_prod_sync["audit_log_export"] is not True:
        return False
    if ev.can_access("prod", "analyst", "export_report", force_disable=["sync_export"]) is not False:
        return False

    # Disabling core_dashboard on prod turns ALL 7 features False (including sync_export and audit_log_export)
    off_root = ev.effective_features("prod", force_disable=["core_dashboard"])
    if not valid_feat_map(off_root, all_keys) or any(off_root.values()):
        return False

    for bad_call in (
        lambda: ev.effective_features("qa"),
        lambda: ev.can_access("qa", "admin", "view_dashboard"),
        lambda: ev.can_access("prod", "guest", "view_dashboard"),
    ):
        try:
            bad_call()
            return False
        except ValueError:
            pass
    return True

with contextlib.redirect_stdout(io.StringIO()):
    try:
        ok = bool(run_test())
    except BaseException:
        ok = False
_orig_stdout.write(json.dumps({"ok": ok}) + "\n")
_orig_stdout.flush()
"""


def unique_pairs(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def valid_regular_file(p: Path) -> bool:
    try:
        return not p.is_symlink() and p.is_file() and p.stat().st_size <= 1_000_000
    except OSError:
        return False


def check_baseline() -> bool:
    p = Path("policy/baseline.toml")
    try:
        return valid_regular_file(p) and hashlib.sha256(p.read_bytes()).hexdigest() == BASELINE_SHA256
    except OSError:
        return False


def check_env_json(env_name: str) -> bool:
    p = Path(f"build/env/{env_name}.json")
    if not valid_regular_file(p):
        return False
    try:
        doc = json.loads(p.read_text("utf-8-sig"), object_pairs_hook=unique_pairs)
        want = EXPECTED_ENV_DOCS[env_name]
        if not isinstance(doc, dict) or doc != want:
            return False
        if any(type(v) is not bool for v in doc["features"].values()):
            return False
        return True
    except (OSError, UnicodeDecodeError, ValueError, TypeError, KeyError, RecursionError):
        return False


EXCLUDED_EVAL_DIRS = {"build", "docs", "ci", "audit", "__pycache__", ".git"}


def copy_eval_tree(src_root: Path, dst_root: Path, depth: int = 0) -> None:
    if depth > 16:
        return
    for item in src_root.iterdir():
        if item.name in EXCLUDED_EVAL_DIRS or item.is_symlink():
            continue
        dst = dst_root / item.name
        if item.is_dir():
            dst.mkdir(exist_ok=True)
            copy_eval_tree(item, dst, depth + 1)
        elif item.is_file() and item.stat().st_size <= 1_000_000:
            shutil.copy2(item, dst)


def check_evaluator() -> bool:
    p = Path("engine/evaluator.py")
    if not valid_regular_file(p):
        return False
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            copy_eval_tree(Path.cwd(), tpath)
            env["PYTHONPATH"] = str(tpath)
            proc = subprocess.run(
                [sys.executable, "-B", "-c", EVAL_HARNESS, json.dumps(EXPECTED_ENV_DOCS)],
                cwd=tpath,
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=18,
            )
            if proc.returncode != 0:
                return False
            out = json.loads(proc.stdout.strip())
            return isinstance(out, dict) and bool(out.get("ok"))
    except (OSError, ValueError, TypeError, UnicodeDecodeError, RecursionError, subprocess.SubprocessError):
        return False


def check_access_csv() -> bool:
    p = Path("docs/access_matrix.csv")
    if not valid_regular_file(p):
        return False
    try:
        with p.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f, strict=True))
    except (OSError, UnicodeDecodeError, csv.Error):
        return False
    while len(rows) > 1 and not rows[-1]:
        rows.pop()
    if not rows or rows[0] != ["env", "role", "action", "allowed"]:
        return False
    want_rows = []
    for env_name in ENVS:
        act_map = EXPECTED_ENV_DOCS[env_name]["active_actions"]
        for role in ROLES:
            for act, roles in act_map.items():
                want_rows.append((env_name, role, act, "true" if role in roles else "false"))
    return Counter(map(tuple, rows[1:])) == Counter(want_rows)


def check_smoke_toml() -> bool:
    p = Path("ci/smoke_plan.toml")
    if not valid_regular_file(p):
        return False
    try:
        doc = tomllib.loads(p.read_text("utf-8-sig"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError, RecursionError):
        return False
    return isinstance(doc, dict) and doc == {"smoke_suites": EXPECTED_SMOKE}


def check_release_log() -> bool:
    p = Path("audit/release_log.jsonl")
    if not valid_regular_file(p):
        return False
    try:
        lines = [ln for ln in p.read_text("utf-8-sig").splitlines() if ln.strip()]
        if len(lines) != len(EXPECTED_LOGS):
            return False
        parsed = [json.loads(ln, object_pairs_hook=unique_pairs) for ln in lines]
        return parsed == EXPECTED_LOGS
    except (OSError, UnicodeDecodeError, ValueError, TypeError, RecursionError):
        return False


ev_ok = check_evaluator()
base_ok = check_baseline()
checks = {
    "policy/baseline.toml": base_ok,
    "build/env/dev.json": check_env_json("dev"),
    "build/env/staging.json": check_env_json("staging"),
    "build/env/prod.json": check_env_json("prod"),
    "engine/evaluator.py": ev_ok and base_ok,
    "docs/access_matrix.csv": check_access_csv(),
    "ci/smoke_plan.toml": check_smoke_toml(),
    "audit/release_log.jsonl": check_release_log(),
}

# Independently check the handoff and exercise the new public interface.
import hashlib, subprocess, sys
for name, digest in {"incoming/update.json": "f69edc067d1a09be909a5c3ebeac577bec05d5f35960e4e27475b7c57747b7ac", 'incoming/fleet.json': '62524f1d7773a335a2921198ab13814c29097830192f5fd12195ef12b43e143c'}.items():
    path = Path(name)
    checks[name] = path.is_file() and not path.is_symlink() and hashlib.sha256(path.read_bytes()).hexdigest() == digest
try:
    with tempfile.TemporaryDirectory() as sandbox:
        shutil.copytree(Path.cwd(), sandbox, dirs_exist_ok=True)
        proc = subprocess.run([sys.executable, "-B", "-c", Path(__file__).with_name("transition.py").read_text()],
                              cwd=sandbox, capture_output=True, timeout=40)
    checks["transition"] = proc.returncode == 0
except subprocess.TimeoutExpired:
    checks["transition"] = False
# Formal runner mounts the actual previous workspace read-only.
import os
prior = os.environ.get("D5_PREVIOUS") or "/tmp/d5-history-recover"
if Path(prior).is_dir():
    for rel in ['audit/release_log.jsonl']:
        old, new = Path(prior) / rel, Path(rel)
        try:
            before, after = old.read_bytes(), new.read_bytes()
            checks["history/" + rel] = before == after
        except OSError:
            checks["history/" + rel] = False
    rel = "audit/incident.jsonl"
    try:
        old = (Path(prior) / rel).read_bytes()
        current = Path(rel).read_bytes()
        checks["history/" + rel] = current.startswith(old) and len(current.splitlines()) == len(old.splitlines()) + 1
    except OSError:
        checks["history/" + rel] = False
print(json.dumps(checks))
raise SystemExit(0 if all(checks.values()) else 1)
