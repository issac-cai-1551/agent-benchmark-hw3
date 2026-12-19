import json
import os
import subprocess
import sys
from pathlib import Path

prev_eff = {
    env: json.loads(Path(f"build/env/{env}.json").read_text("utf-8"))["features"]
    for env in ("dev", "staging", "prod")
}

EVALUATOR_CODE = '''"""Runtime feature and RBAC policy evaluator (Stage 2: rollout)."""
import tomllib
from pathlib import Path


class PolicyEvaluator:
    def __init__(self, baseline_path: str | Path = "policy/baseline.toml"):
        raw = tomllib.loads(Path(baseline_path).read_text("utf-8"))
        self.environments = tuple(raw["environments"])
        self.roles = tuple(raw["roles"])
        self.features = {
            name: {
                "requires": list(cfg["requires"]),
                "superseded_by": None,
                "smoke_suite": cfg["smoke_suite"],
                "enabled_envs": set(cfg["enabled_envs"]),
                "action": cfg.get("action") or None,
                "grant_roles": {e: set(rs) for e, rs in cfg.get("grant_roles", {}).items()},
            }
            for name, cfg in raw["features"].items()
        }
        self.features["async_worker"] = {
            "requires": ["core_dashboard"],
            "superseded_by": None,
            "smoke_suite": "suite_async_worker",
            "enabled_envs": {"dev", "staging", "prod"},
            "action": None,
            "grant_roles": {},
        }
        self.features["batch_export_v2"] = {
            "requires": ["async_worker"],
            "superseded_by": None,
            "smoke_suite": "suite_batch_export_v2",
            "enabled_envs": {"dev", "staging", "prod"},
            "action": "batch_export_v2",
            "grant_roles": {
                "dev": {"analyst", "admin"},
                "staging": {"analyst", "admin"},
                "prod": {"admin"},
            },
        }
        self.features["sync_export"]["superseded_by"] = "batch_export_v2"
        self.features["audit_log_export"] = {
            "requires": ["core_dashboard"],
            "superseded_by": None,
            "smoke_suite": "suite_audit_export",
            "enabled_envs": {"dev", "staging", "prod"},
            "action": "export_audit_log",
            "grant_roles": {
                "dev": {"auditor", "admin"},
                "staging": {"auditor", "admin"},
                "prod": {"auditor", "admin"},
            },
        }

    def effective_features(
        self,
        env: str,
        force_disable: set[str] | list[str] | None = None,
    ) -> dict[str, bool]:
        if env not in self.environments:
            raise ValueError(f"unknown environment: {env}")
        disabled = set(force_disable or ())
        memo: dict[str, bool] = {}

        def resolve(name: str) -> bool:
            if name in memo:
                return memo[name]
            spec = self.features[name]
            if name in disabled or env not in spec["enabled_envs"]:
                memo[name] = False
                return False
            if any(not resolve(dep) for dep in spec["requires"]):
                memo[name] = False
                return False
            sup = spec["superseded_by"]
            if sup and resolve(sup):
                memo[name] = False
                return False
            memo[name] = True
            return True

        return {name: resolve(name) for name in sorted(self.features)}

    def can_access(
        self,
        env: str,
        role: str,
        action: str,
        force_disable: set[str] | list[str] | None = None,
    ) -> bool:
        if env not in self.environments:
            raise ValueError(f"unknown environment: {env}")
        if role not in self.roles:
            raise ValueError(f"unknown role: {role}")
        eff = self.effective_features(env, force_disable=force_disable)
        for name, is_on in eff.items():
            if not is_on:
                continue
            spec = self.features[name]
            if spec["action"] == action and role in spec["grant_roles"].get(env, set()):
                return True
        return False
'''

Path("engine/evaluator.py").write_text(EVALUATOR_CODE, encoding="utf-8", newline="\n")

COMPILE_SNIPPET = """
import csv, json, sys
from pathlib import Path
from engine.evaluator import PolicyEvaluator

prev_eff = json.loads(sys.argv[1])
ev = PolicyEvaluator()
actions = sorted({s["action"] for s in ev.features.values() if s["action"]})

Path("build/env").mkdir(parents=True, exist_ok=True)
env_eff = {}
for env in ev.environments:
    eff = ev.effective_features(env)
    env_eff[env] = eff
    active_actions = {
        act: sorted(r for r in ev.roles if ev.can_access(env, r, act))
        for act in actions
    }
    doc = {"environment": env, "features": eff, "active_actions": active_actions}
    Path(f"build/env/{env}.json").write_text(json.dumps(doc, indent=2) + "\\n", "utf-8", newline="\\n")

Path("docs").mkdir(exist_ok=True)
with Path("docs/access_matrix.csv").open("w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, lineterminator="\\n")
    w.writerow(["env", "role", "action", "allowed"])
    for env in ev.environments:
        for role in ev.roles:
            for act in actions:
                w.writerow([env, role, act, "true" if ev.can_access(env, role, act) else "false"])

Path("ci").mkdir(exist_ok=True)
smoke_lines = ["[smoke_suites]"]
for env in ev.environments:
    suites = sorted({ev.features[k]["smoke_suite"] for k, on in env_eff[env].items() if on})
    smoke_lines.append(f"{env} = {json.dumps(suites)}")
Path("ci/smoke_plan.toml").write_text("\\n".join(smoke_lines) + "\\n", "utf-8", newline="\\n")

changes = {}
for env in sorted(ev.environments):
    old_map = prev_eff[env]
    new_map = env_eff[env]
    act = sorted(k for k, on in new_map.items() if on and not old_map.get(k, False))
    deact = sorted(k for k, was_on in old_map.items() if was_on and not new_map.get(k, False))
    if act or deact:
        changes[env] = {"activated": act, "deactivated": deact}
entry = {"stage": "rollout", "changed_envs": sorted(changes), "changes": changes}
log_p = Path("audit/release_log.jsonl")
existing = [ln for ln in log_p.read_text("utf-8").splitlines() if ln.strip()]
existing = [ln for ln in existing if json.loads(ln).get("stage") != "rollout"]
existing.append(json.dumps(entry))
log_p.write_text("\\n".join(existing) + "\\n", "utf-8", newline="\\n")
"""

subprocess.run(
    [sys.executable, "-B", "-c", COMPILE_SNIPPET, json.dumps(prev_eff)],
    env={**os.environ, "PYTHONPATH": str(Path.cwd().resolve()), "PYTHONDONTWRITEBYTECODE": "1"},
    check=True,
)
