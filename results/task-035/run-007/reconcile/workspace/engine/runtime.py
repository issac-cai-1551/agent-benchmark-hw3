from engine.evaluator import PolicyEvaluator
from engine.fleet import EXPORT_ACTIONS, load_fleet, reconcile


def allowed(tenant, role, action):
    fleet = load_fleet()
    tenants = fleet.get("tenants") or {}
    if tenant not in tenants:
        return False

    evaluator = PolicyEvaluator()
    policy = evaluator._load_policy()
    if role not in (policy.get("roles") or []):
        raise ValueError(f"unknown role: {role!r}")
    if not isinstance(action, str) or not action:
        return False

    if action in EXPORT_ACTIONS:
        state = reconcile(tenants, fleet.get("receipts") or [])
        return bool(role in state[tenant]["actions"].get(action, []))

    # Only the three export actions are overridden by the incident; every
    # other known action continues to follow the prod (hotfix) policy.
    return bool(evaluator.can_access("prod", role, action))
