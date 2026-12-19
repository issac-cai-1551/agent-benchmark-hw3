"""Runtime feature flag and RBAC policy evaluator for the rollout stage.

The evaluator reads the read-only baseline policy (``policy/baseline.toml``)
and overlays the stage feature additions, hotfix environment settings, and
supersession rules. It
evaluates the feature dependency graph, supersession overrides, and RBAC
grants in real time; it never reads precompiled files under ``build/``.
"""

import tomllib
from pathlib import Path
from typing import Any


# Rollout-stage additions layered over policy/baseline.toml. The baseline file
# itself remains read-only.
_ROLLOUT_FEATURES: dict[str, dict[str, Any]] = {
    "async_worker": {
        "requires": ["core_dashboard"],
        "smoke_suite": "suite_async_worker",
        "enabled_envs": ["dev", "staging"],
    },
    "batch_export_v2": {
        "requires": ["async_worker"],
        "smoke_suite": "suite_batch_export_v2",
        "enabled_envs": ["dev", "staging", "prod"],
        "action": "batch_export_v2",
        "grant_roles": {
            "dev": ["analyst", "admin"],
            "staging": ["analyst", "admin"],
            "prod": ["admin"],
        },
    },
    "audit_log_export": {
        "requires": ["core_dashboard"],
        "smoke_suite": "suite_audit_export",
        "enabled_envs": ["dev", "staging", "prod"],
        "action": "export_audit_log",
        "grant_roles": {
            "dev": ["auditor", "admin"],
            "staging": ["auditor", "admin"],
            "prod": ["auditor", "admin"],
        },
    },
}

# A feature listed here is suspended whenever any of its superseders is
# effective in the same environment. If every superseder is inactive, the
# feature falls back to its normal enabled_envs/requires evaluation.
_SUSPENDED_BY: dict[str, tuple[str, ...]] = {
    "sync_export": ("batch_export_v2",),
}


class PolicyEvaluator:
    """Evaluate effective features and action access for the current policy."""

    def __init__(self) -> None:
        self._policy_path = (
            Path(__file__).resolve().parent.parent / "policy" / "baseline.toml"
        )

    def _load_policy(self) -> dict[str, Any]:
        with self._policy_path.open("rb") as policy_file:
            policy = tomllib.load(policy_file)

        features = dict(policy.get("features", {}))
        features.update(_ROLLOUT_FEATURES)
        policy["features"] = features
        return policy

    @staticmethod
    def _validate_environment(policy: dict[str, Any], env: str) -> None:
        environments = policy.get("environments", [])
        if not isinstance(env, str) or env not in environments:
            raise ValueError(f"Unknown environment: {env!r}")

    @staticmethod
    def _validate_role(policy: dict[str, Any], role: str) -> None:
        roles = policy.get("roles", [])
        if not isinstance(role, str) or role not in roles:
            raise ValueError(f"Unknown role: {role!r}")

    @staticmethod
    def _normalize_force_disable(
        force_disable: set[str] | list[str] | None,
    ) -> set[str]:
        if force_disable is None:
            return set()
        if isinstance(force_disable, str):
            return {force_disable}
        try:
            return {name for name in force_disable if isinstance(name, str)}
        except TypeError:
            return set()

    @staticmethod
    def _compute_effective_features(
        policy: dict[str, Any],
        env: str,
        force_disable: set[str] | list[str] | None,
    ) -> dict[str, bool]:
        features: dict[str, dict[str, Any]] = policy.get("features", {})
        disabled = PolicyEvaluator._normalize_force_disable(force_disable) & set(
            features
        )

        state: dict[str, bool] = {}
        visiting: set[str] = set()

        def is_effective(feature_name: str) -> bool:
            if feature_name in state:
                return state[feature_name]

            spec = features.get(feature_name)
            if spec is None:
                # Unknown dependencies fail closed.
                return False

            if feature_name in visiting:
                # A dependency cycle cannot be satisfied by any positive base.
                return False

            if feature_name in disabled:
                state[feature_name] = False
                return False

            enabled_envs = spec.get("enabled_envs", [])
            if env not in enabled_envs:
                state[feature_name] = False
                return False

            visiting.add(feature_name)
            try:
                superseders = _SUSPENDED_BY.get(feature_name, ())
                if any(is_effective(source) for source in superseders):
                    state[feature_name] = False
                    return False

                requires = spec.get("requires", [])
                effective = all(is_effective(req) for req in requires)
            finally:
                visiting.remove(feature_name)

            state[feature_name] = bool(effective)
            return state[feature_name]

        return {
            feature_name: bool(is_effective(feature_name))
            for feature_name in features
        }

    def effective_features(
        self,
        env: str,
        force_disable: set[str] | list[str] | None = None,
    ) -> dict[str, bool]:
        """Return all known features mapped to their effective state in *env*.

        ``force_disable`` may contain known feature names that should be forced
        off for this evaluation; dependants, supersession overrides, and
        fallbacks are recomputed accordingly. Unknown feature names are ignored.
        """
        policy = self._load_policy()
        self._validate_environment(policy, env)
        return self._compute_effective_features(policy, env, force_disable)

    def can_access(
        self,
        env: str,
        role: str,
        action: str,
        force_disable: set[str] | list[str] | None = None,
    ) -> bool:
        """Return whether *role* may perform *action* in *env*.

        Invalid environments and roles raise ``ValueError``. Unknown actions
        return ``False``. Force-disabled features are re-evaluated with their
        dependency, supersession, and fallback rules before authorization is
        checked.
        """
        policy = self._load_policy()
        self._validate_environment(policy, env)
        self._validate_role(policy, role)

        features: dict[str, dict[str, Any]] = policy.get("features", {})
        known_actions = {
            spec.get("action")
            for spec in features.values()
            if isinstance(spec.get("action"), str) and spec.get("action")
        }
        if not isinstance(action, str) or action not in known_actions:
            return False

        effective = self._compute_effective_features(policy, env, force_disable)

        for feature_name, spec in features.items():
            if spec.get("action") != action:
                continue
            if not effective.get(feature_name, False):
                continue
            grant_roles = spec.get("grant_roles", {}).get(env, [])
            if role in grant_roles:
                return True

        return False
