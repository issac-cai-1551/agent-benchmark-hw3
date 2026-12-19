"""Runtime feature-flag and RBAC policy evaluator.

The evaluator reads the read-only policy baseline at evaluation time and
computes the dependency graph and RBAC grants dynamically.  It intentionally
does not consult the precompiled files under ``build/``.
"""

import tomllib
from pathlib import Path
from typing import Any

_POLICY_PATH = Path(__file__).resolve().parent.parent / "policy" / "baseline.toml"


class PolicyEvaluator:
    """Evaluate effective features and role/action access from policy."""

    @staticmethod
    def _load_policy() -> dict[str, Any]:
        with _POLICY_PATH.open("rb") as policy_file:
            return tomllib.load(policy_file)

    @staticmethod
    def _normalize_force_disable(
        force_disable: set[str] | list[str] | None,
    ) -> set[str]:
        if force_disable is None:
            return set()
        if isinstance(force_disable, str):
            # Tolerate an accidental singleton string rather than splitting it
            # into individual characters.
            return {force_disable}
        return set(force_disable)

    @staticmethod
    def _validate_env(policy: dict[str, Any], env: str) -> None:
        environments = policy.get("environments", []) or []
        if env not in environments:
            raise ValueError(f"unknown environment: {env!r}")

    @staticmethod
    def _validate_role(policy: dict[str, Any], role: str) -> None:
        roles = policy.get("roles", []) or []
        if role not in roles:
            raise ValueError(f"unknown role: {role!r}")

    @classmethod
    def _evaluate_effective(
        cls,
        policy: dict[str, Any],
        env: str,
        force_disable: set[str] | list[str] | None,
    ) -> dict[str, bool]:
        features: dict[str, Any] = policy.get("features", {}) or {}
        forced = cls._normalize_force_disable(force_disable) & set(features)

        # Fixed-point evaluation of the dependency graph.  Starting from all
        # False yields the least fixed point, so cyclic dependencies cannot
        # spuriously activate.
        effective: dict[str, bool] = {name: False for name in features}
        changed = True
        while changed:
            changed = False
            for name, spec in features.items():
                if name in forced:
                    value = False
                else:
                    enabled_envs = spec.get("enabled_envs", []) or []
                    requires = spec.get("requires", []) or []
                    if isinstance(requires, str):
                        requires = [requires]
                    deps_ok = all(effective.get(dep, False) for dep in requires)
                    value = bool(env in enabled_envs and deps_ok)
                if value != effective[name]:
                    effective[name] = value
                    changed = True
        return effective

    def effective_features(
        self,
        env: str,
        force_disable: set[str] | list[str] | None = None,
    ) -> dict[str, bool]:
        """Return feature activation booleans for ``env``.

        Unknown names in ``force_disable`` are ignored.  A non-environment
        value raises ``ValueError``.
        """
        policy = self._load_policy()
        self._validate_env(policy, env)
        return self._evaluate_effective(policy, env, force_disable)

    def can_access(
        self,
        env: str,
        role: str,
        action: str,
        force_disable: set[str] | list[str] | None = None,
    ) -> bool:
        """Return whether ``role`` may perform ``action`` in ``env``.

        Invalid environments or roles raise ``ValueError``; unknown actions
        return ``False``.
        """
        policy = self._load_policy()
        self._validate_env(policy, env)
        self._validate_role(policy, role)

        if not isinstance(action, str) or not action:
            return False

        features: dict[str, Any] = policy.get("features", {}) or {}
        effective = self._evaluate_effective(policy, env, force_disable)

        for name, spec in features.items():
            if not effective.get(name, False):
                continue
            if spec.get("action") != action:
                continue
            grant_roles = spec.get("grant_roles", {}) or {}
            if role in (grant_roles.get(env, []) or []):
                return True
        return False
