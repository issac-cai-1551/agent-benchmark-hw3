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

EXPORT_ACTIONS = ("export_report", "batch_export_v2", "export_audit_log")

# Production grants that remain available during the incident.
_AUDIT_EXPORT_ROLES = ("admin", "auditor")
_SYNC_EXPORT_ROLES = ("admin", "analyst")


def load_fleet(path: str | Path | None = None) -> dict:
    """Load the read-only fleet snapshot from disk."""
    target = Path(path) if path is not None else DEFAULT_FLEET_PATH
    with target.open("r", encoding="utf-8") as fleet_file:
        return json.load(fleet_file)


def reconcile(tenants: dict[str, bool], receipts: list) -> dict[str, dict]:
    """Reconcile actual tenant versions and incident recovery plans.

    Receipts are ``[tenant, sequence, version]`` entries.  Only receipts for
    tenants in ``tenants`` are considered, and the highest sequence per tenant
    wins (equal sequences are guaranteed to carry the same version).
    """
    latest: dict[str, tuple[int, str]] = {}
    for receipt in receipts:
        tenant, sequence, version = receipt
        if tenant not in tenants:
            continue
        if version not in ("rollout", "hotfix"):
            continue
        current = latest.get(tenant)
        if current is None or sequence > current[0]:
            latest[tenant] = (sequence, version)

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
            version = receipt[1]
            export_audit_log = list(_AUDIT_EXPORT_ROLES)
            if version == "rollout":
                # The tenant is still on rollout: queue the hotfix and do not
                # prematurely restore the superseded sync export.
                plan = "apply_hotfix"
                export_report = []
            elif migrated:
                # Storage is irreversibly migrated and cannot roll back to
                # the legacy format; a bridge adaptation is required.
                plan = "bridge"
                export_report = []
            else:
                # Hotfix is active on an unmigrated tenant: original prod sync
                # export permissions are available again.
                plan = "none"
                export_report = list(_SYNC_EXPORT_ROLES)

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
