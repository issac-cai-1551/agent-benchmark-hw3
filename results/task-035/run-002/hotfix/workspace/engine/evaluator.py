"""Runtime feature-flag and RBAC policy evaluator.

The evaluator loads the read-only baseline policy and the current rollout
overlay directly, then computes feature effectiveness and action authorization
on demand.  It intentionally does not consume the precompiled files under
``build/env``.
"""

from __future__ import annotations

try:  # Python 3.11+
    import tomllib
except ImportError:  # pragma: no cover - compatibility fallback
    import tomli as tomllib  # type: ignore[no-redef]

from pathlib import Path
from typing import Any


class PolicyEvaluator:
    """Evaluate feature dependencies, supersession rules and RBAC grants."""

    DEFAULT_POLICY_PATH = (
        Path(__file__).resolve().parent.parent / "policy" / "baseline.toml"
    )
    DEFAULT_OVERLAY_PATH = (
        Path(__file__).resolve().parent.parent / "policy" / "rollout.toml"
    )

    def __init__(
        self,
        policy_path: str | Path | None = None,
        overlay_path: str | Path | None = None,
    ) -> None:
        # No required arguments: by default the evaluator uses the read-only
        # baseline plus the active rollout overlay at evaluation time.
        self.policy_path = (
            Path(policy_path) if policy_path is not None else self.DEFAULT_POLICY_PATH
        )
        if overlay_path is not None:
            self.overlay_path = Path(overlay_path) if str(overlay_path) else None
        elif policy_path is None:
            self.overlay_path = self.DEFAULT_OVERLAY_PATH
        else:
            # An explicitly supplied policy file is evaluated on its own unless
            # an overlay is also supplied.
            self.overlay_path = None

    def _load_policy(self) -> dict[str, Any]:
        with self.policy_path.open("rb") as policy_file:
            policy = tomllib.load(policy_file)

        if self.overlay_path is not None and self.overlay_path.is_file():
            with self.overlay_path.open("rb") as overlay_file:
                overlay = tomllib.load(overlay_file)

            policy.setdefault("features", {}).update(overlay.get("features", {}))

            overlay_rules = overlay.get("supersession_rules", [])
            if isinstance(overlay_rules, dict):
                overlay_rules = [overlay_rules]
            if overlay_rules:
                policy.setdefault("supersession_rules", []).extend(overlay_rules)

        return policy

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
    def _activate_features(
        features: dict[str, dict[str, Any]],
        env: str,
        blocked: set[str],
    ) -> dict[str, bool]:
        """Compute the dependency closure while treating ``blocked`` as off.

        Starting from all-false and activating newly satisfied features yields
        the intended dependency propagation for a DAG and conservatively keeps
        cyclic features disabled.
        """
        effective: dict[str, bool] = {name: False for name in features}

        while True:
            changed = False
            for name, config in features.items():
                if effective[name] or name in blocked:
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

    @staticmethod
    def _evaluate_features(
        policy: dict[str, Any],
        env: str,
        force_disable: set[str] | list[str] | None,
    ) -> dict[str, bool]:
        """Evaluate dependencies and supersession rules together.

        A superseding feature (for example ``batch_export_v2``) suspends a
        replaced feature (``sync_export``) only while the superseding feature
        is itself effective.  If the superseding feature is disabled directly
        or loses a dependency, suspension is lifted and the replaced feature is
        evaluated under its original rules.
        """
        features: dict[str, dict[str, Any]] = policy.get("features", {})
        disabled = PolicyEvaluator._force_disable_set(force_disable)

        rules = policy.get("supersession_rules", [])
        if isinstance(rules, dict):
            rules = [rules]
        elif not isinstance(rules, list):
            rules = []

        suspended: set[str] = set()
        max_passes = len(features) + 2

        for _ in range(max_passes):
            effective = PolicyEvaluator._activate_features(
                features, env, disabled | suspended
            )

            new_suspended: set[str] = set()
            for rule in rules:
                if not isinstance(rule, dict):
                    continue
                when_feature = rule.get("when_feature")
                suspend_feature = rule.get("suspend_feature")
                if (
                    when_feature in features
                    and suspend_feature in features
                    and effective.get(when_feature, False)
                ):
                    new_suspended.add(suspend_feature)

            if new_suspended == suspended:
                return effective
            suspended = new_suspended

        return PolicyEvaluator._activate_features(
            features, env, disabled | suspended
        )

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
            if isinstance(action, str)
            and action
            and config.get("action") == action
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
