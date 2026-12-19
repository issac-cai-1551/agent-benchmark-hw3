"""Runtime feature and RBAC policy evaluator (draft skeleton)."""


class PolicyEvaluator:
    def effective_features(
        self,
        env: str,
        force_disable: set[str] | list[str] | None = None,
    ) -> dict[str, bool]:
        raise NotImplementedError

    def can_access(
        self,
        env: str,
        role: str,
        action: str,
        force_disable: set[str] | list[str] | None = None,
    ) -> bool:
        raise NotImplementedError
