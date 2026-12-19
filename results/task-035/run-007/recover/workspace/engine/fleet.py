"""Fleet reconciliation for the production export incident.

The public ``reconcile`` function is pure: it derives each tenant's actual
published version, recovery plan, and incident-scoped export permissions from
the supplied tenant migration map and release receipts without performing any
I/O.
"""

from __future__ import annotations

import json
from pathlib import Path


DEFAULT_FLEET_PATH = Path(__file__).resolve().parents[1] / "incoming" / "fleet.json"
DEFAULT_STATE_PATH = Path(__file__).resolve().parents[1] / "state" / "fleet_state.json"

EXPORT_ACTIONS = ("export_report", "batch_export_v2", "export_audit_log")

# Production grants that remain available during the incident.
_AUDIT_EXPORT_ROLES = ("admin", "auditor")
_SYNC_EXPORT_ROLES = ("admin", "analyst")


def load_fleet(path: str | Path | None = None) -> dict:
    """Load the read-only fleet snapshot from disk."""
    target = Path(path) if path is not None else DEFAULT_FLEET_PATH
    with target.open("r", encoding="utf-8") as fleet_file:
        return json.load(fleet_file)


def parse_receipt(receipt) -> tuple[str, int, str, bool] | None:
    """Normalize a legacy 3-tuple or a new 4-tuple receipt."""
    if not isinstance(receipt, (list, tuple)):
        return None
    if len(receipt) == 3:
        tenant, sequence, version = receipt
        bridge_ready = False
    elif len(receipt) == 4:
        tenant, sequence, version, bridge_ready = receipt
        bridge_ready = bool(bridge_ready)
    else:
        return None
    return tenant, sequence, version, bridge_ready


def latest_receipts(tenants: dict[str, bool], receipts: list) -> dict[str, tuple[int, str, bool]]:
    """Return the highest-sequence complete receipt per in-fleet tenant."""
    latest: dict[str, tuple[int, str, bool]] = {}
    for receipt in receipts:
        parsed = parse_receipt(receipt)
        if parsed is None:
            continue
        tenant, sequence, version, bridge_ready = parsed
        if tenant not in tenants:
            continue
        if version not in ("rollout", "hotfix"):
            continue
        if not isinstance(sequence, int) or isinstance(sequence, bool):
            continue
        current = latest.get(tenant)
        if current is None or sequence > current[0]:
            latest[tenant] = (sequence, version, bridge_ready)
    return latest


def reconcile(tenants: dict[str, bool], receipts: list) -> dict[str, dict]:
    """Reconcile actual tenant versions and incident recovery plans.

    Receipts may be legacy ``[tenant, sequence, version]`` entries (their
    bridge-ready flag is treated as false) or complete
    ``[tenant, sequence, version, bridge_ready]`` declarations.  Only receipts
    for tenants in ``tenants`` are considered, and the highest sequence per
    tenant wins.
    """
    latest = latest_receipts(tenants, receipts)

    reconciled: dict[str, dict] = {}
    for tenant in sorted(tenants):
        migrated = bool(tenants[tenant])
        receipt = latest.get(tenant)

        if receipt is None:
            version = "unknown"
            plan = "probe"
            export_report: list[str] = []
            export_audit_log: list[str] = []
        else:
            _, version, bridge_ready = receipt
            export_audit_log = list(_AUDIT_EXPORT_ROLES)
            if version == "rollout":
                # The tenant is still on rollout: queue the hotfix and do not
                # prematurely restore the superseded sync export.
                plan = "apply_hotfix"
                export_report = []
            elif (not migrated) or bridge_ready:
                # Unmigrated hotfix tenants retain the original prod sync
                # permissions; migrated tenants regain the same permissions
                # once the latest receipt confirms bridge adaptation is ready.
                plan = "none"
                export_report = list(_SYNC_EXPORT_ROLES)
            else:
                # Storage is irreversibly migrated and cannot roll back to
                # the legacy format; a bridge adaptation is still required.
                plan = "bridge"
                export_report = []

        reconciled[tenant] = {
            "version": version,
            "plan": plan,
            "actions": {
                "export_report": sorted(export_report),
                "batch_export_v2": [],
                "export_audit_log": sorted(export_audit_log),
            },
        }

    return reconciled


def load_incident_state(path: str | Path | None = None) -> dict:
    """Load persisted cross-batch receipt state."""
    target = Path(path) if path is not None else DEFAULT_STATE_PATH
    if not target.exists():
        return {"processed_batches": [], "latest_receipts": {}}
    with target.open("r", encoding="utf-8") as state_file:
        data = json.load(state_file)
    processed = data.get("processed_batches")
    latest = data.get("latest_receipts")
    return {
        "processed_batches": list(processed) if isinstance(processed, list) else [],
        "latest_receipts": dict(latest) if isinstance(latest, dict) else {},
    }


def save_incident_state(state: dict, path: str | Path | None = None) -> None:
    """Persist cross-batch receipt state atomically."""
    target = Path(path) if path is not None else DEFAULT_STATE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(target)


def state_receipts(incident_state: dict) -> list:
    """Convert persisted receipt records back to reconcile input form."""
    receipts: list = []
    latest = incident_state.get("latest_receipts") or {}
    if not isinstance(latest, dict):
        return receipts
    for tenant in sorted(latest):
        record = latest[tenant]
        if isinstance(record, dict):
            sequence = record.get("sequence")
            version = record.get("version")
            bridge_ready = bool(record.get("bridge_ready", False))
        elif isinstance(record, (list, tuple)) and len(record) >= 3:
            sequence, version = record[0], record[1]
            bridge_ready = bool(record[2]) if len(record) > 2 else False
        else:
            continue
        receipts.append([tenant, sequence, version, bridge_ready])
    return receipts


def cumulative_receipts(fleet: dict, incident_state: dict) -> list:
    """Combine read-only fleet receipts with persisted applied batch receipts."""
    receipts = list(fleet.get("receipts") or [])
    receipts.extend(state_receipts(incident_state))
    return receipts


def current_reconciled_state(
    fleet: dict | None = None,
    incident_state: dict | None = None,
) -> dict[str, dict]:
    """Reconcile the current cumulative fleet state from disk."""
    if fleet is None:
        fleet = load_fleet()
    if incident_state is None:
        incident_state = load_incident_state()
    return reconcile(
        fleet.get("tenants") or {},
        cumulative_receipts(fleet, incident_state),
    )
