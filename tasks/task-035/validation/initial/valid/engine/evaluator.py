ENVS = ("dev", "staging", "prod")
ROLES = ("viewer", "analyst", "auditor", "admin")

RULES = {
    "core_dashboard": ([], None, {"dev", "staging", "prod"}, "view_dashboard", {e: set(ROLES) for e in ENVS}),
    "sync_export": (["core_dashboard"], None, {"dev", "staging", "prod"}, "export_report", {e: {"analyst", "admin"} for e in ENVS}),
    "query_sandbox": (["core_dashboard"], None, {"dev", "staging"}, "run_adhoc_query", {e: {"analyst", "admin"} for e in ENVS}),
    "user_admin": (["core_dashboard"], None, {"dev", "staging", "prod"}, "manage_users", {e: {"admin"} for e in ENVS}),
}


class PolicyEvaluator:
    def effective_features(self, env: str, force_disable=None) -> dict[str, bool]:
        if env not in ENVS:
            raise ValueError(env)
        blocked = set(force_disable or ())
        state = {k: False for k in RULES}
        for _ in range(len(RULES) + 1):
            for name, (reqs, sup, envs, _, _) in RULES.items():
                on = (name not in blocked) and (env in envs) and all(state[r] for r in reqs)
                if sup and state[sup]:
                    on = False
                state[name] = on
        return dict(sorted(state.items()))

    def can_access(self, env: str, role: str, action: str, force_disable=None) -> bool:
        if env not in ENVS or role not in ROLES:
            raise ValueError((env, role))
        eff = self.effective_features(env, force_disable=force_disable)
        return any(
            eff[name] and act == action and role in grants.get(env, set())
            for name, (_, _, _, act, grants) in RULES.items()
        )
