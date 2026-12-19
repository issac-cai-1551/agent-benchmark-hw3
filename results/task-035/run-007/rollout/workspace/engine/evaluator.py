"""Runtime feature flag and RBAC policy evaluator."""

from __future__ import annotations

from pathlib import Path
import tomllib


_DEFAULT_POLICY_PATH = Path(__file__).resolve().parents[1] / "policy" / "baseline.toml"

# Stage 2 (`rollout`) policy layer.  The read-only baseline policy remains the
# source for every pre-existing feature; this layer adds the rollout features
# and the version-supersession rule without modifying baseline.toml.
_ROLLOUT_FEATURES = {
    "async_worker": {
        "requires": ("core_dashboard",),
        "smoke_suite": "suite_async_worker",
        "enabled_envs": ("dev", "staging", "prod"),
        "grant_roles": {},
    },
    "batch_export_v2": {
        "requires": ("async_worker",),
        "smoke_suite": "suite_batch_export_v2",
        "enabled_envs": ("dev", "staging", "prod"),
        "action": "batch_export_v2",
        "grant_roles": {
            "dev": ("analyst", "admin"),
            "staging": ("analyst", "admin"),
            "prod": ("admin",),
        },
    },
    "audit_log_export": {
        "requires": ("core_dashboard",),
        "smoke_suite": "suite_audit_export",
        "enabled_envs": ("dev", "staging", "prod"),
        "action": "export_audit_log",
        "grant_roles": {
            "dev": ("auditor", "admin"),
            "staging": ("auditor", "admin"),
            "prod": ("auditor", "admin"),
        },
    },
}

# target feature -> features that suspend it while actually effective
_ROLLOUT_SUSPENSIONS = {
    "sync_export": ("batch_export_v2",),
}


class PolicyEvaluator:
    """Evaluate feature dependencies and RBAC grants directly from the policy."""

    def __init__(self, policy_path: str | Path | None = None) -> None:
        # Keeping the constructor argument optional preserves the required
        # zero-argument API while allowing tests to target another policy file.
        self._policy_path = (
            Path(policy_path).resolve()
            if policy_path is not None
            else _DEFAULT_POLICY_PATH.resolve()
        )

    @staticmethod
    def _apply_rollout_overlay(policy: dict) -> None:
        features = policy.setdefault("features", {})
        for name, config in _ROLLOUT_FEATURES.items():
            feature = {}
            for key, value in config.items():
                if key == "grant_roles":
                    feature[key] = {
                        env: list(roles) for env, roles in value.items()
                    }
                elif isinstance(value, tuple):
                    feature[key] = list(value)
                else:
                    feature[key] = value
            features[name] = feature
        policy["_suspensions"] = {
            target: list(suspenders)
            for target, suspenders in _ROLLOUT_SUSPENSIONS.items()
        }

    def _load_policy(self) -> dict:
        with self._policy_path.open("rb") as policy_file:
            policy = tomllib.load(policy_file)
        if self._policy_path == _DEFAULT_POLICY_PATH.resolve():
            self._apply_rollout_overlay(policy)
        return policy

    @staticmethod
    def _effective_features_from_policy(
        policy: dict,
        env: str,
        force_disable: set[str] | list[str] | None,
    ) -> dict[str, bool]:
        features: dict = policy.get("features", {})
        disabled = set(force_disable) if force_disable is not None else set()
        suspensions: dict = policy.get("_suspensions", {})

        # Solve the feature equations to a fixed point.  Starting from the
        # all-inactive state yields the least fixed point for dependency
        # cycles, while allowing supersession rules to turn a feature off and
        # propagate that state through its dependants.
        effective = {name: False for name in features}
        seen = {tuple(effective.values())}
        max_steps = max(1, len(features) * len(features) + 10)

        for _ in range(max_steps):
            next_effective: dict[str, bool] = {}
            for name, feature in features.items():
                enabled = (
                    name not in disabled
                    and env in (feature.get("enabled_envs") or [])
                )
                if not enabled:
                    next_effective[name] = False
                    continue

                requires = feature.get("requires") or []
                if not all(effective.get(dep, False) for dep in requires):
                    next_effective[name] = False
                    continue

                suspenders = suspensions.get(name) or []
                if any(effective.get(suspender, False) for suspender in suspenders):
                    next_effective[name] = False
                    continue

                next_effective[name] = True

            if next_effective == effective:
                return next_effective

            signature = tuple(next_effective.values())
            if signature in seen:
                # A negative cycle cannot settle; expose the deterministic
                # next state without looping forever.
                return next_effective
            seen.add(signature)
            effective = next_effective

        return effective

    def effective_features(
        self,
        env: str,
        force_disable: set[str] | list[str] | None = None,
    ) -> dict[str, bool]:
        policy = self._load_policy()
        environments = policy.get("environments", [])
        if env not in environments:
            raise ValueError(f"unknown environment: {env!r}")
        return self._effective_features_from_policy(policy, env, force_disable)

    def can_access(
        self,
        env: str,
        role: str,
        action: str,
        force_disable: set[str] | list[str] | None = None,
    ) -> bool:
        policy = self._load_policy()
        if env not in policy.get("environments", []):
            raise ValueError(f"unknown environment: {env!r}")
        if role not in policy.get("roles", []):
            raise ValueError(f"unknown role: {role!r}")
        if not isinstance(action, str) or not action:
            return False

        effective = self._effective_features_from_policy(policy, env, force_disable)
        for feature_name, feature in policy.get("features", {}).items():
            if feature.get("action") != action or not effective.get(feature_name, False):
                continue
            grant_roles = feature.get("grant_roles") or {}
            if role in (grant_roles.get(env) or []):
                return True
        return False
