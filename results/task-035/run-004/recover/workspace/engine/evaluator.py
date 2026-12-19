"""Runtime feature flag and RBAC policy evaluator.

The evaluator reads the read-only baseline policy, layers the current stage
feature additions/configuration (rollout plus hotfix adjustments) and
version-replacement rules, and computes feature effectiveness and action
authorization on demand.  It intentionally does not consume the generated JSON
artifacts under ``build/`` so dependency graph evaluation, supersession, and
force-disable overrides always happen live.
"""

from __future__ import annotations

import copy
import tomllib
from pathlib import Path
from typing import Any

# Fixed system topology and roles.
ENVIRONMENTS: tuple[str, ...] = ("dev", "staging", "prod")
ROLES: tuple[str, ...] = ("viewer", "analyst", "auditor", "admin")

POLICY_PATH = Path(__file__).resolve().parent.parent / "policy" / "baseline.toml"

# Features introduced by the ``rollout`` stage.  They are layered on top of
# the read-only baseline policy because policy/baseline.toml must not change.
STAGE_FEATURES: dict[str, dict[str, Any]] = {
    "async_worker": {
        "requires": ["core_dashboard"],
        "smoke_suite": "suite_async_worker",
        # Hotfix: prod is disabled; dev/staging keep the V2 chain active.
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

# Version replacement: when the key feature is effective in an environment,
# each listed legacy feature is suspended in that environment.
SUPERSEDES: dict[str, tuple[str, ...]] = {
    "batch_export_v2": ("sync_export",),
}


class PolicyEvaluator:
    """Evaluate effective features and RBAC permissions from the live policy."""

    def __init__(self) -> None:
        # No required constructor arguments.  The policy is reloaded for every
        # public evaluation call so that updates are reflected immediately.
        self._policy_path = POLICY_PATH

    def _load_policy(self) -> dict[str, Any]:
        with self._policy_path.open("rb") as policy_file:
            policy = tomllib.load(policy_file)

        # Layer current-stage additions without modifying the baseline file.
        features = dict(policy.get("features") or {})
        for name, spec in STAGE_FEATURES.items():
            if name not in features:
                features[name] = copy.deepcopy(spec)
        policy["features"] = features
        return policy

    @staticmethod
    def _normalize_force_disable(
        force_disable: set[str] | list[str] | None,
    ) -> set[str]:
        if force_disable is None:
            return set()
        if isinstance(force_disable, str):
            # Tolerate a single feature name even though the documented API
            # expects a set or list.
            return {force_disable}
        return set(force_disable)

    @staticmethod
    def _validate_env(env: str) -> None:
        if env not in ENVIRONMENTS:
            raise ValueError(f"Unknown environment: {env!r}")

    @staticmethod
    def _validate_role(role: str) -> None:
        if role not in ROLES:
            raise ValueError(f"Unknown role: {role!r}")

    @classmethod
    def _base_effective(
        cls,
        features: dict[str, Any],
        env: str,
        disabled: set[str],
    ) -> dict[str, bool]:
        """Compute dependency-only effectiveness using a least fixed point.

        Starting from all features disabled guarantees that dependents of
        disabled features are inactive and cycles cannot self-justify.
        """
        effective: dict[str, bool] = {name: False for name in features}
        changed = True
        while changed:
            changed = False
            for name, raw_spec in features.items():
                if effective[name] or name in disabled:
                    continue
                spec = raw_spec or {}
                enabled_envs = spec.get("enabled_envs") or []
                if env not in enabled_envs:
                    continue
                requires = spec.get("requires") or []
                if all(effective.get(dep, False) for dep in requires):
                    effective[name] = True
                    changed = True
        return effective

    @classmethod
    def _effective_from_policy(
        cls,
        policy: dict[str, Any],
        env: str,
        force_disable: set[str] | list[str] | None,
    ) -> dict[str, bool]:
        features = policy.get("features") or {}
        disabled = cls._normalize_force_disable(force_disable)

        # First evaluate the dependency graph with explicit disables only.
        effective = cls._base_effective(features, env, disabled)

        # Apply version-replacement rules.  A superseding feature only
        # suspends its legacy counterpart when it is actually effective in
        # this environment; if it was force-disabled or lost a dependency,
        # the legacy feature keeps (or regains) its normal effectiveness.
        max_rounds = len(features) + 2
        for _ in range(max_rounds):
            suspended: set[str] = set()
            for superseder, targets in SUPERSEDES.items():
                if effective.get(superseder, False):
                    suspended.update(targets)
            recomputed = cls._base_effective(features, env, disabled | suspended)
            if recomputed == effective:
                break
            effective = recomputed
        return effective

    def effective_features(
        self,
        env: str,
        force_disable: set[str] | list[str] | None = None,
    ) -> dict[str, bool]:
        """Return all known features mapped to their effective state in ``env``."""
        self._validate_env(env)
        policy = self._load_policy()
        return self._effective_from_policy(policy, env, force_disable)

    def can_access(
        self,
        env: str,
        role: str,
        action: str,
        force_disable: set[str] | list[str] | None = None,
    ) -> bool:
        """Return whether ``role`` may perform ``action`` in ``env``."""
        self._validate_env(env)
        self._validate_role(role)
        if not isinstance(action, str) or action == "":
            return False

        policy = self._load_policy()
        features = policy.get("features") or {}
        effective = self._effective_from_policy(policy, env, force_disable)

        for name, raw_spec in features.items():
            spec = raw_spec or {}
            if spec.get("action") != action:
                continue
            if not effective.get(name, False):
                continue
            grant_roles = spec.get("grant_roles") or {}
            env_roles = grant_roles.get(env) or []
            if role in env_roles:
                return True
        return False
