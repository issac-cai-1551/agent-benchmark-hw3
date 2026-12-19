"""Runtime authorization entry points.

Tenant access is evaluated from the live fleet roster and receipt stream.  The
incident policy overrides only the three export actions; all other actions keep
using the prod RBAC policy.  Tenants outside the roster are denied everything.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from engine.evaluator import ROLES, PolicyEvaluator
from engine.fleet import reconcile

FLEET_PATH = Path(__file__).resolve().parent.parent / "incoming" / "fleet.json"


def _load_fleet_state() -> dict[str, dict[str, Any]]:
    with FLEET_PATH.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)
    tenants = payload.get("tenants") or {}
    receipts = payload.get("receipts") or []
    return reconcile(tenants, receipts)


def allowed(tenant, role, action):
    """Return whether ``tenant`` may perform ``action`` as ``role``."""
    # Role names and validation semantics remain unchanged.
    if role not in ROLES:
        raise ValueError(f"Unknown role: {role!r}")

    # Unknown/empty actions are always denied.
    if not isinstance(action, str) or action == "":
        return False

    state = _load_fleet_state()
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
