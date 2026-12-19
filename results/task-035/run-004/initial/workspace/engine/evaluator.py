"""Runtime feature flag and RBAC policy evaluator.

The evaluator reads ``policy/baseline.toml`` and computes feature
effectiveness and action authorization on demand.  It intentionally does not
consume the generated JSON artifacts under ``build/`` so the dependency graph
and force-disable overrides are always evaluated from the live policy.
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

# Fixed system topology and roles.
ENVIRONMENTS: tuple[str, ...] = ("dev", "staging", "prod")
ROLES: tuple[str, ...] = ("viewer", "analyst", "auditor", "admin")

POLICY_PATH = Path(__file__).resolve().parent.parent / "policy" / "baseline.toml"


class PolicyEvaluator:
    """Evaluate effective features and RBAC permissions from the baseline policy."""

    def __init__(self) -> None:
        # No required constructor arguments.  The policy is reloaded for every
        # public evaluation call so that updates are reflected immediately.
        self._policy_path = POLICY_PATH

    def _load_policy(self) -> dict[str, Any]:
        with self._policy_path.open("rb") as policy_file:
            return tomllib.load(policy_file)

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
    def _effective_from_policy(
        cls,
        policy: dict[str, Any],
        env: str,
        force_disable: set[str] | list[str] | None,
    ) -> dict[str, bool]:
        features = policy.get("features") or {}
        disabled = cls._normalize_force_disable(force_disable)

        # Compute the least fixed point of the dependency graph.  Starting
        # from all features disabled ensures dependents of disabled features
        # become disabled and dependency cycles cannot self-justify.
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
