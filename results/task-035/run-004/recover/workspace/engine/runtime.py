"""Runtime authorization entry points.

Tenant access is evaluated from the live reconciled incident state, which
merges the read-only baseline fleet facts with all applied recovery batches.
The incident policy overrides only the three export actions; all other actions
keep using the prod RBAC policy.  Tenants outside the roster are denied
everything.
"""

from __future__ import annotations

from engine.evaluator import ROLES, PolicyEvaluator
from engine.incident import current_state


def allowed(tenant, role, action):
    """Return whether ``tenant`` may perform ``action`` as ``role``."""
    # Role names and validation semantics remain unchanged.
    if role not in ROLES:
        raise ValueError(f"Unknown role: {role!r}")

    # Unknown/empty actions are always denied.
    if not isinstance(action, str) or action == "":
        return False

    state = current_state()
    if not isinstance(tenant, str) or tenant not in state:
        # Tenants outside the roster are denied every request.
        return False

    overridden_actions = state[tenant]["actions"]
    if action in overridden_actions:
        return bool(role in overridden_actions[action])

    # Only the three export actions are covered by the incident policy.  All
    # other actions continue to follow prod RBAC, including for unknown
    # (no-receipt) tenants.
    return bool(PolicyEvaluator().can_access("prod", role, action))
