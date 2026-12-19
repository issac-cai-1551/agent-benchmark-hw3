from engine.evaluator import PolicyEvaluator


def allowed(tenant, role, action):
    return PolicyEvaluator().can_access("prod", role, action)
