"""Runtime authorization facade for the production incident policy."""

from __future__ import annotations

from typing import Any

from engine.evaluator import PolicyEvaluator
from engine.fleet import EXPORT_ACTIONS, LEGAL_ROLES
from engine.incident import current_state


def allowed(tenant, role, action) -> bool:
    """Return whether ``tenant`` may execute ``action`` as ``role``.

    Tenants outside the fleet list are denied all requests.  For in-scope
    tenants, the three export actions follow the accumulated incident
    reconciliation state while every other action keeps the regular production
    policy.
    """
    fleet_state: dict[str, dict[str, Any]] = current_state()

    if tenant not in fleet_state:
        return False
    if role not in LEGAL_ROLES:
        return False

    if action in EXPORT_ACTIONS:
        granted_roles = fleet_state[tenant]["actions"].get(action, [])
        return bool(role in granted_roles)

    # Non-export actions are unaffected by the incident override, including
    # for tenants whose version is still unknown.
    return bool(PolicyEvaluator().can_access("prod", role, action))
