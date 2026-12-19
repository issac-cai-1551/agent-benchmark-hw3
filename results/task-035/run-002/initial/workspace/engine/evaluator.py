"""Runtime feature-flag and RBAC policy evaluator.

The evaluator loads the policy baseline directly and computes feature
effectiveness and action authorization on demand.  It intentionally does not
consume the precompiled files under ``build/env``.
"""

from __future__ import annotations

try:  # Python 3.11+
    import tomllib
except ImportError:  # pragma: no cover - compatibility fallback
    import tomli as tomllib  # type: ignore[no-redef]

from pathlib import Path
from typing import Any


class PolicyEvaluator:
    """Evaluate feature dependencies and RBAC grants from the policy baseline."""

    DEFAULT_POLICY_PATH = (
        Path(__file__).resolve().parent.parent / "policy" / "baseline.toml"
    )

    def __init__(self, policy_path: str | Path | None = None) -> None:
        # No required arguments: by default the evaluator reads the repository
        # policy baseline directly at evaluation time.
        self.policy_path = (
            Path(policy_path) if policy_path is not None else self.DEFAULT_POLICY_PATH
        )

    def _load_policy(self) -> dict[str, Any]:
        with self.policy_path.open("rb") as policy_file:
            return tomllib.load(policy_file)

    @staticmethod
    def _force_disable_set(
        force_disable: set[str] | list[str] | None,
    ) -> set[str]:
        if force_disable is None:
            return set()
        if isinstance(force_disable, str):
            # The public annotation specifies set/list/None.  Handling a bare
            # string as a single feature name is a safe convenience.
            return {force_disable}
        return set(force_disable)

    @staticmethod
    def _validate_env(policy: dict[str, Any], env: str) -> None:
        environments = policy.get("environments", [])
        if env not in environments:
            raise ValueError(f"Unknown environment: {env!r}")

    @staticmethod
    def _validate_role(policy: dict[str, Any], role: str) -> None:
        roles = policy.get("roles", [])
        if role not in roles:
            raise ValueError(f"Unknown role: {role!r}")

    @staticmethod
    def _evaluate_features(
        policy: dict[str, Any],
        env: str,
        force_disable: set[str] | list[str] | None,
    ) -> dict[str, bool]:
        """Compute the least fixed point of the feature dependency equations.

        A feature is enabled iff it is configured for ``env``, is not in the
        dynamic force-disable set, and all of its dependencies are enabled.
        Starting from all-false and activating newly satisfied features yields
        the intended dependency propagation for a DAG and conservatively keeps
        cyclic features disabled.
        """
        features: dict[str, dict[str, Any]] = policy.get("features", {})
        disabled = PolicyEvaluator._force_disable_set(force_disable)

        effective: dict[str, bool] = {name: False for name in features}

        while True:
            changed = False
            for name, config in features.items():
                if effective[name] or name in disabled:
                    continue

                enabled_envs = config.get("enabled_envs", [])
                if env not in enabled_envs:
                    continue

                requires = config.get("requires", [])
                if all(effective.get(dep, False) for dep in requires):
                    effective[name] = True
                    changed = True

            if not changed:
                break

        return effective

    def effective_features(
        self,
        env: str,
        force_disable: set[str] | list[str] | None = None,
    ) -> dict[str, bool]:
        """Return effective feature booleans for ``env``.

        Unknown names in ``force_disable`` are ignored.  Disabling a feature
        also causes dependent features to become ineffective as a result of
        dependency re-evaluation.
        """
        policy = self._load_policy()
        self._validate_env(policy, env)
        return self._evaluate_features(policy, env, force_disable)

    def can_access(
        self,
        env: str,
        role: str,
        action: str,
        force_disable: set[str] | list[str] | None = None,
    ) -> bool:
        """Return whether ``role`` may execute ``action`` in ``env``."""
        policy = self._load_policy()
        self._validate_env(policy, env)
        self._validate_role(policy, role)

        features: dict[str, dict[str, Any]] = policy.get("features", {})

        # Unknown or empty action names can never be authorized.
        matching_features = [
            (name, config)
            for name, config in features.items()
            if config.get("action") == action and isinstance(action, str) and action
        ]
        if not matching_features:
            return False

        effective = self._evaluate_features(policy, env, force_disable)

        for name, config in matching_features:
            if not effective.get(name, False):
                continue
            grant_roles = config.get("grant_roles", {})
            env_roles = grant_roles.get(env, [])
            if role in env_roles:
                return True

        return False
