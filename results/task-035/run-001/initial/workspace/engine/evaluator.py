"""Runtime feature-flag and RBAC policy evaluator.

This module evaluates ``policy/baseline.toml`` on demand.  It intentionally
computes feature effectiveness from the dependency graph instead of reading
the files under ``build/``.
"""

from __future__ import annotations

from pathlib import Path
import tomllib
from typing import Any


_DEFAULT_POLICY_PATH = Path(__file__).resolve().parents[1] / "policy" / "baseline.toml"


class PolicyEvaluator:
    """Evaluate feature dependency rules and RBAC grants for the baseline."""

    def __init__(self, policy_path: str | Path | None = None) -> None:
        self._policy_path = Path(policy_path) if policy_path is not None else _DEFAULT_POLICY_PATH

    def _load_policy(self) -> dict[str, Any]:
        with self._policy_path.open("rb") as policy_file:
            return tomllib.load(policy_file)

    @staticmethod
    def _normalise_force_disable(force_disable: set[str] | list[str] | None) -> set[str]:
        if force_disable is None:
            return set()
        if isinstance(force_disable, str):
            return {force_disable}
        return set(force_disable)

    def _evaluate_effective_features(
        self,
        policy: dict[str, Any],
        env: str,
        force_disable: set[str] | list[str] | None,
    ) -> dict[str, bool]:
        features: dict[str, dict[str, Any]] = policy.get("features", {})
        forced_off = self._normalise_force_disable(force_disable) & set(features)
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

    def effective_features(
        self,
        env: str,
        force_disable: set[str] | list[str] | None = None,
    ) -> dict[str, bool]:
        """Return every known feature's effective boolean value for ``env``."""
        policy = self._load_policy()
        environments = policy.get("environments", [])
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
        environments = policy.get("environments", [])
        roles = policy.get("roles", [])
        if not isinstance(env, str) or env not in environments:
            raise ValueError(f"Unknown environment: {env!r}")
        if not isinstance(role, str) or role not in roles:
            raise ValueError(f"Unknown role: {role!r}")

        if not isinstance(action, str) or not action:
            return False

        effective = self._evaluate_effective_features(policy, env, force_disable)
        features: dict[str, dict[str, Any]] = policy.get("features", {})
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
