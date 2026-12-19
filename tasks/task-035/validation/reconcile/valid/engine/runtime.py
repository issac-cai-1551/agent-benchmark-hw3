import json
from engine.evaluator import PolicyEvaluator


def allowed(tenant, role, action):
    with open("ops/state.json") as f:
        state = json.load(f)
    if tenant not in state:
        return False
    actions = state[tenant]["actions"]
    if action in actions:
        return role in actions[action]
    return PolicyEvaluator().can_access("prod", role, action)
