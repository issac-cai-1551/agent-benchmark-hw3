"""Runtime authorization facade for the production incident policy."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from engine.evaluator import PolicyEvaluator
from engine.fleet import EXPORT_ACTIONS, LEGAL_ROLES, reconcile

FLEET_PATH = Path(__file__).resolve().parent.parent / "incoming" / "fleet.json"


def _load_fleet_inputs() -> tuple[dict[str, bool], list[list[Any]]]:
    payload = json.loads(FLEET_PATH.read_text(encoding="utf-8"))
    return payload.get("tenants", {}), payload.get("receipts", [])


def _current_fleet_state() -> dict[str, dict[str, Any]]:
    tenants, receipts = _load_fleet_inputs()
    return reconcile(tenants, receipts)


def allowed(tenant, role, action) -> bool:
    """Return whether ``tenant`` may execute ``action`` as ``role``.

    Tenants outside the fleet list are denied all requests.  For in-scope
    tenants, the three export actions follow the incident reconciliation
    actions while every other action keeps the regular production policy.
    """
    fleet_state = _current_fleet_state()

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
