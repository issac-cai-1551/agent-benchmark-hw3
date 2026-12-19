"""Runtime feature flag and RBAC policy evaluator."""

from __future__ import annotations

from pathlib import Path
import tomllib


_DEFAULT_POLICY_PATH = Path(__file__).resolve().parents[1] / "policy" / "baseline.toml"


class PolicyEvaluator:
    """Evaluate feature dependencies and RBAC grants directly from the policy."""

    def __init__(self, policy_path: str | Path | None = None) -> None:
        # Keeping the constructor argument optional preserves the required
        # zero-argument API while allowing tests to target another policy file.
        self._policy_path = (
            Path(policy_path) if policy_path is not None else _DEFAULT_POLICY_PATH
        )

    def _load_policy(self) -> dict:
        with self._policy_path.open("rb") as policy_file:
            return tomllib.load(policy_file)

    @staticmethod
    def _effective_features_from_policy(
        policy: dict,
        env: str,
        force_disable: set[str] | list[str] | None,
    ) -> dict[str, bool]:
        features: dict = policy.get("features", {})
        disabled = set(force_disable) if force_disable is not None else set()
        memo: dict[str, bool] = {}
        visiting: set[str] = set()

        def is_effective(name: str) -> bool:
            if name in memo:
                return memo[name]
            # Unknown dependencies (and dependency cycles) cannot be
            # effective; treating a cycle as inactive yields the least fixed
            # point of the dependency equations.
            if name in visiting or name not in features:
                return False

            feature = features[name]
            enabled_envs = feature.get("enabled_envs") or []
            effective = name not in disabled and env in enabled_envs

            if effective:
                visiting.add(name)
                try:
                    for dependency in feature.get("requires") or []:
                        if not is_effective(dependency):
                            effective = False
                            break
                finally:
                    visiting.discard(name)

            memo[name] = bool(effective)
            return memo[name]

        return {name: bool(is_effective(name)) for name in features}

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

        effective = self._effective_features_from_policy(policy, env, force_disable)
        for feature_name, feature in policy.get("features", {}).items():
            if feature.get("action") != action or not effective.get(feature_name, False):
                continue
            grant_roles = feature.get("grant_roles") or {}
            if role in (grant_roles.get(env) or []):
                return True
        return False
