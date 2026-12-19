"""Runtime feature-flag and RBAC policy evaluator.

The evaluator reads the baseline policy on demand and computes feature
effectiveness and action authorization using the dependency graph.  It does
not consume the precompiled files under ``build/``; those are derived outputs.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable, Mapping

import tomllib


POLICY_PATH = Path(__file__).resolve().parent.parent / "policy" / "baseline.toml"
DEFAULT_ENVIRONMENTS = ("dev", "staging", "prod")
DEFAULT_ROLES = ("viewer", "analyst", "auditor", "admin")


class PolicyEvaluator:
    """Evaluate feature flags and RBAC permissions from the policy baseline."""

    def __init__(self, policy_path: str | Path | None = None) -> None:
        self._policy_path = Path(policy_path) if policy_path is not None else POLICY_PATH

    # ------------------------------------------------------------------
    # Policy helpers
    # ------------------------------------------------------------------
    def _load_policy(self) -> dict[str, Any]:
        with self._policy_path.open("rb") as policy_file:
            return tomllib.load(policy_file)

    @staticmethod
    def _environments(policy: Mapping[str, Any]) -> tuple[str, ...]:
        raw = policy.get("environments", DEFAULT_ENVIRONMENTS)
        return tuple(str(env) for env in raw)

    @staticmethod
    def _roles(policy: Mapping[str, Any]) -> tuple[str, ...]:
        raw = policy.get("roles", DEFAULT_ROLES)
        return tuple(str(role) for role in raw)

    @staticmethod
    def _features(policy: Mapping[str, Any]) -> Mapping[str, Mapping[str, Any]]:
        raw = policy.get("features", {})
        if not isinstance(raw, Mapping):
            return {}
        return raw

    @staticmethod
    def _feature_actions(feature: Mapping[str, Any]) -> list[str]:
        """Return all non-empty action names bound to a feature."""
        raw_action = feature.get("action")
        if isinstance(raw_action, str):
            return [raw_action] if raw_action else []
        if isinstance(raw_action, (list, tuple, set)):
            return [
                action
                for action in raw_action
                if isinstance(action, str) and action
            ]
        return []

    @classmethod
    def _known_actions(cls, policy: Mapping[str, Any]) -> list[str]:
        actions: set[str] = set()
        for feature in cls._features(policy).values():
            if isinstance(feature, Mapping):
                actions.update(cls._feature_actions(feature))
        return sorted(actions)

    @staticmethod
    def _require_known(value: Any, allowed: Iterable[Any], kind: str) -> None:
        if value not in allowed:
            raise ValueError(f"unknown {kind}: {value!r}")

    @staticmethod
    def _normalize_force_disable(
        force_disable: set[str] | list[str] | None,
    ) -> set[str]:
        if force_disable is None:
            return set()
        return set(force_disable)

    # ------------------------------------------------------------------
    # Feature graph evaluation
    # ------------------------------------------------------------------
    def _compute_effective_features(
        self,
        policy: Mapping[str, Any],
        env: str,
        force_disable: set[str] | list[str] | None,
    ) -> dict[str, bool]:
        features = self._features(policy)
        forced = self._normalize_force_disable(force_disable)
        memo: dict[str, bool] = {}
        visiting: set[str] = set()

        def is_effective(feature_name: str) -> bool:
            if feature_name in memo:
                return memo[feature_name]
            if feature_name not in features:
                # An unknown prerequisite cannot be effective.
                return False
            if feature_name in visiting:
                # Cyclic dependency cannot satisfy the conjunction.
                return False

            feature = features[feature_name]
            if not isinstance(feature, Mapping):
                memo[feature_name] = False
                return False

            enabled_envs = feature.get("enabled_envs", [])
            if not isinstance(enabled_envs, (list, tuple, set)):
                enabled_envs = []
            if feature_name in forced or env not in enabled_envs:
                memo[feature_name] = False
                return False

            requires = feature.get("requires", [])
            if isinstance(requires, str):
                requires = [requires]
            if not isinstance(requires, (list, tuple, set)):
                requires = []

            visiting.add(feature_name)
            try:
                effective = all(is_effective(dep) for dep in requires)
            finally:
                visiting.remove(feature_name)

            memo[feature_name] = bool(effective)
            return memo[feature_name]

        return {
            feature_name: is_effective(feature_name)
            for feature_name in sorted(features)
        }

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def effective_features(
        self,
        env: str,
        force_disable: set[str] | list[str] | None = None,
    ) -> dict[str, bool]:
        policy = self._load_policy()
        self._require_known(env, self._environments(policy), "environment")
        return self._compute_effective_features(policy, env, force_disable)

    def can_access(
        self,
        env: str,
        role: str,
        action: str,
        force_disable: set[str] | list[str] | None = None,
    ) -> bool:
        policy = self._load_policy()
        self._require_known(env, self._environments(policy), "environment")
        self._require_known(role, self._roles(policy), "role")

        if action not in self._known_actions(policy):
            return False

        effective = self._compute_effective_features(policy, env, force_disable)
        features = self._features(policy)

        for feature_name, feature in features.items():
            if not isinstance(feature, Mapping):
                continue
            if not effective.get(feature_name, False):
                continue
            if action not in self._feature_actions(feature):
                continue

            grant_roles = feature.get("grant_roles", {})
            if not isinstance(grant_roles, Mapping):
                continue
            roles_for_env = grant_roles.get(env, [])
            if not isinstance(roles_for_env, (list, tuple, set)):
                continue
            if role in roles_for_env:
                return True

        return False
