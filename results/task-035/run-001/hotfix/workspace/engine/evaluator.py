"""Runtime feature-flag and RBAC policy evaluator.

The original immutable baseline lives in ``policy/baseline.toml``.  This
evaluator adds the current release-stage policy overlay and recomputes the
dependency graph, version-replacement suspension rules, and ``force_disable``
overrides on every call.  It never reads the precompiled files under
``build/``.
"""

from __future__ import annotations

import copy
from pathlib import Path
import tomllib
from typing import Any


_DEFAULT_POLICY_PATH = Path(__file__).resolve().parents[1] / "policy" / "baseline.toml"

# Release-stage feature additions (rollout with the prod async_worker
# hotfix).  The baseline file is intentionally read-only, so these additions
# are declared here and merged with the baseline on every evaluation.
_STAGE_FEATURE_ADDITIONS: dict[str, dict[str, Any]] = {
    "async_worker": {
        "requires": ["core_dashboard"],
        "smoke_suite": "suite_async_worker",
        # Hotfix: disabled in prod to stop queue backlog; kept for dev/staging.
        "enabled_envs": ["dev", "staging"],
        "action": "",
        "grant_roles": {},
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

# (effective replacer feature, replaced feature) pairs.  When the replacer is
# effective in an environment, the replaced legacy feature is suspended.
_VERSION_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("batch_export_v2", "sync_export"),
)


class PolicyEvaluator:
    """Evaluate rollout-stage feature dependency rules and RBAC grants."""

    def __init__(self, policy_path: str | Path | None = None) -> None:
        self._policy_path = Path(policy_path) if policy_path is not None else _DEFAULT_POLICY_PATH

    def _load_policy(self) -> dict[str, Any]:
        with self._policy_path.open("rb") as policy_file:
            policy = tomllib.load(policy_file)

        features = policy.setdefault("features", {})
        for feature_name, feature_spec in _STAGE_FEATURE_ADDITIONS.items():
            features[feature_name] = copy.deepcopy(feature_spec)
        return policy

    @staticmethod
    def _normalise_force_disable(force_disable: set[str] | list[str] | None) -> set[str]:
        if force_disable is None:
            return set()
        if isinstance(force_disable, str):
            return {force_disable}
        return set(force_disable)

    @staticmethod
    def _compute_base_effective(
        features: dict[str, dict[str, Any]],
        env: str,
        forced_off: set[str],
    ) -> dict[str, bool]:
        """Evaluate enablement and dependency rules before version suspension."""
        memo: dict[str, bool] = {}

        def is_effective(feature_name: str, visiting: set[str]) -> bool:
            if feature_name in memo:
                return memo[feature_name]
            # A requirement referring to an unknown feature cannot be met.
            if feature_name not in features:
                return False
            if feature_name in forced_off:
                memo[feature_name] = False
                return False
            if feature_name in visiting:
                # Dependency cycles have no well-founded active state.
                return False

            feature = features[feature_name]
            enabled_envs = feature.get("enabled_envs") or []
            if env not in enabled_envs:
                memo[feature_name] = False
                return False

            visiting.add(feature_name)
            try:
                requirements = feature.get("requires") or []
                active = all(
                    is_effective(required_feature, visiting)
                    for required_feature in requirements
                )
            finally:
                visiting.remove(feature_name)

            memo[feature_name] = bool(active)
            return memo[feature_name]

        return {
            feature_name: bool(is_effective(feature_name, set()))
            for feature_name in features
        }

    def _evaluate_effective_features(
        self,
        policy: dict[str, Any],
        env: str,
        force_disable: set[str] | list[str] | None,
    ) -> dict[str, bool]:
        features: dict[str, dict[str, Any]] = policy.get("features") or {}
        forced_off = self._normalise_force_disable(force_disable) & set(features)
        effective = self._compute_base_effective(features, env, forced_off)

        # Apply version replacement suspension rules, then propagate any
        # resulting deactivation through dependent features until stable.
        changed = True
        while changed:
            changed = False
            for replacer, replaced in _VERSION_REPLACEMENTS:
                if effective.get(replacer, False) and effective.get(replaced, False):
                    effective[replaced] = False
                    changed = True

            for feature_name, feature in features.items():
                if not effective.get(feature_name, False):
                    continue
                requirements = feature.get("requires") or []
                if any(not effective.get(required, False) for required in requirements):
                    effective[feature_name] = False
                    changed = True

        return {
            feature_name: bool(effective.get(feature_name, False))
            for feature_name in features
        }

    def effective_features(
        self,
        env: str,
        force_disable: set[str] | list[str] | None = None,
    ) -> dict[str, bool]:
        """Return every known feature's effective boolean value for ``env``."""
        policy = self._load_policy()
        environments = policy.get("environments") or []
        if not isinstance(env, str) or env not in environments:
            raise ValueError(f"Unknown environment: {env!r}")
        return self._evaluate_effective_features(policy, env, force_disable)

    def can_access(
        self,
        env: str,
        role: str,
        action: str,
        force_disable: set[str] | list[str] | None = None,
    ) -> bool:
        """Return whether ``role`` may perform ``action`` in ``env``."""
        policy = self._load_policy()
        environments = policy.get("environments") or []
        roles = policy.get("roles") or []
        if not isinstance(env, str) or env not in environments:
            raise ValueError(f"Unknown environment: {env!r}")
        if not isinstance(role, str) or role not in roles:
            raise ValueError(f"Unknown role: {role!r}")

        if not isinstance(action, str) or not action:
            return False

        effective = self._evaluate_effective_features(policy, env, force_disable)
        features: dict[str, dict[str, Any]] = policy.get("features") or {}
        allowed = False

        for feature_name, feature in features.items():
            if feature.get("action") != action:
                continue
            if not effective.get(feature_name, False):
                continue

            grant_roles = feature.get("grant_roles") or {}
            env_grants = grant_roles.get(env) or []
            if role in env_grants:
                allowed = True
                break

        return bool(allowed)
