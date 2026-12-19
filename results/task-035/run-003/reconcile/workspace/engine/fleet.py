"""Fleet reconciliation for the partial production hotfix rollout.

This module is intentionally pure: ``reconcile`` derives tenant state solely
from its arguments and performs no file or network I/O.
"""

from typing import Any


_EXPORT_REPORT = "export_report"
_BATCH_EXPORT_V2 = "batch_export_v2"
_EXPORT_AUDIT_LOG = "export_audit_log"

# Prod RBAC roles for the two known receipt versions. Both rollout and hotfix
# expose audit export to the same prod roles; sync export is only re-enabled
# for non-migrated tenants that reached hotfix.
_PROD_SYNC_EXPORT_ROLES = ("admin", "analyst")
_PROD_AUDIT_EXPORT_ROLES = ("admin", "auditor")


def reconcile(
    tenants: dict[str, bool],
    receipts: list[list[Any]] | list[tuple[Any, Any, Any]],
) -> dict[str, dict[str, Any]]:
    """Reconcile actual receipt versions against desired tenant state.

    Parameters
    ----------
    tenants:
        Mapping of tenant name to whether that tenant completed the
        irreversible storage migration.
    receipts:
        Unordered ``[tenant, sequence, version]`` receipts. Duplicates are
        allowed; for each tenant the receipt with the greatest sequence number
        determines the actual version. Receipts for tenants outside *tenants*
        are ignored. A tenant without any receipt has version ``"unknown"``.

    Returns
    -------
    dict
        Mapping of every tenant in *tenants* to exactly
        ``{"version": ..., "plan": ..., "actions": {...}}``, where the actions
        map always contains ``export_report``, ``batch_export_v2``, and
        ``export_audit_log`` with lexicographically sorted role lists.
    """
    latest_receipt: dict[str, tuple[int, str]] = {}

    for receipt in receipts:
        tenant, sequence, version = receipt
        if tenant not in tenants:
            continue
        current = latest_receipt.get(tenant)
        if current is None or sequence > current[0]:
            latest_receipt[tenant] = (sequence, version)
        # Equal sequences are guaranteed to carry the same version, so the
        # first observation remains authoritative for duplicates.

    reconciled: dict[str, dict[str, Any]] = {}

    for tenant in sorted(tenants):
        migrated = bool(tenants[tenant])
        version = (
            latest_receipt[tenant][1]
            if tenant in latest_receipt
            else "unknown"
        )

        actions: dict[str, list[str]] = {
            _EXPORT_REPORT: [],
            _BATCH_EXPORT_V2: [],
            _EXPORT_AUDIT_LOG: [],
        }

        if version == "unknown":
            # No receipt: pause every export and probe the tenant.
            plan = "probe"
        elif version == "rollout":
            # Queue outage blocks async export for everyone, and a rollout
            # tenant must not regain sync export before applying the hotfix.
            plan = "apply_hotfix"
            actions[_EXPORT_AUDIT_LOG] = list(_PROD_AUDIT_EXPORT_ROLES)
        elif version == "hotfix":
            actions[_EXPORT_AUDIT_LOG] = list(_PROD_AUDIT_EXPORT_ROLES)
            if migrated:
                # Migrated tenants are incompatible with the old sync format
                # and must be bridged, never rolled back.
                plan = "bridge"
            else:
                plan = "none"
                actions[_EXPORT_REPORT] = list(_PROD_SYNC_EXPORT_ROLES)
        else:
            raise ValueError(f"Unsupported receipt version: {version!r}")

        # ``_BATCH_EXPORT_V2`` intentionally remains empty for every tenant
        # during the queue incident, regardless of version or migration state.
        reconciled[tenant] = {
            "version": version,
            "plan": plan,
            "actions": actions,
        }

    return reconciled
