"""Tenant fleet reconciliation for the partial-release incident.

``reconcile`` is a pure function: it derives each tenant's actual release
version, recovery plan, and export-action permissions solely from the roster's
migration flags and the unordered receipt stream.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

# Export actions covered by the incident policy.
EXPORT_ACTIONS: tuple[str, ...] = (
    "export_report",
    "batch_export_v2",
    "export_audit_log",
)

# Prod RBAC grants for the export actions.  Audit export has the same prod
# grants in both rollout and hotfix and is independent of storage migration.
PROD_AUDIT_EXPORT_ROLES: tuple[str, ...] = ("admin", "auditor")
HOTFIX_PROD_REPORT_ROLES: tuple[str, ...] = ("admin", "analyst")


def _actions(
    *,
    export_report: Sequence[str] = (),
    batch_export_v2: Sequence[str] = (),
    export_audit_log: Sequence[str] = (),
) -> dict[str, list[str]]:
    """Build an action permission map with lexicographically sorted roles."""
    return {
        "export_report": sorted(export_report),
        "batch_export_v2": sorted(batch_export_v2),
        "export_audit_log": sorted(export_audit_log),
    }


def reconcile(
    tenants: Mapping[str, bool],
    receipts: Iterable[Sequence[Any]],
) -> dict[str, dict[str, Any]]:
    """Reconcile tenant release state from migration flags and receipts.

    Parameters
    ----------
    tenants:
        Roster mapping of tenant name to whether irreversible storage
        migration has completed.  Only these tenants appear in the result.
    receipts:
        Unordered ``[tenant, sequence, version]`` receipts.  Duplicates are
        allowed; the highest sequence per tenant wins.  Receipts for tenants
        outside the roster are ignored.

    Returns
    -------
    dict
        Mapping of each roster tenant to exactly
        ``{"version": actual_version, "plan": plan, "actions": actions}``.
    """
    # Resolve the latest receipt per roster tenant.
    latest_seq: dict[str, Any] = {}
    latest_version: dict[str, str] = {}
    for receipt in receipts or ():
        tenant, seq, version = receipt
        if tenant not in tenants:
            continue
        if tenant not in latest_seq or seq > latest_seq[tenant]:
            latest_seq[tenant] = seq
            latest_version[tenant] = version

    result: dict[str, dict[str, Any]] = {}
    for tenant, migrated in tenants.items():
        migrated = bool(migrated)
        if tenant not in latest_seq:
            # No receipt: state is unknown; suspend every export and probe.
            result[tenant] = {
                "version": "unknown",
                "plan": "probe",
                "actions": _actions(),
            }
            continue

        version = latest_version[tenant]
        # Queue fault: batch export is forbidden for every tenant.
        batch_roles: Sequence[str] = ()

        if version == "rollout":
            # Stay on rollout: reconcile by applying hotfix and never restore
            # the legacy sync export prematurely.  Audit export stays open.
            result[tenant] = {
                "version": "rollout",
                "plan": "apply_hotfix",
                "actions": _actions(
                    export_report=(),
                    batch_export_v2=batch_roles,
                    export_audit_log=PROD_AUDIT_EXPORT_ROLES,
                ),
            }
        elif version == "hotfix":
            if migrated:
                # Migrated storage cannot use the legacy format.  Wait for the
                # bridge adapter; do not roll storage back.  Audit export is
                # independent of migration.
                result[tenant] = {
                    "version": "hotfix",
                    "plan": "bridge",
                    "actions": _actions(
                        export_report=(),
                        batch_export_v2=batch_roles,
                        export_audit_log=PROD_AUDIT_EXPORT_ROLES,
                    ),
                }
            else:
                # Hotfix with legacy storage: original prod report grants are
                # restored; no recovery action is required.
                result[tenant] = {
                    "version": "hotfix",
                    "plan": "none",
                    "actions": _actions(
                        export_report=HOTFIX_PROD_REPORT_ROLES,
                        batch_export_v2=batch_roles,
                        export_audit_log=PROD_AUDIT_EXPORT_ROLES,
                    ),
                }
        else:
            # Defensive fallback for an unrecognized receipt version.
            result[tenant] = {
                "version": "unknown",
                "plan": "probe",
                "actions": _actions(),
            }

    return result
