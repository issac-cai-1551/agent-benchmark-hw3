"""Pure fleet reconciliation for the production partial-rollout incident.

The functions in this module are side-effect free so that both the generated
operations views and the runtime enforcement path can use the same logic.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

EXPORT_ACTIONS: tuple[str, ...] = (
    "export_report",
    "batch_export_v2",
    "export_audit_log",
)
LEGAL_ROLES: tuple[str, ...] = ("viewer", "analyst", "auditor", "admin")
KNOWN_VERSIONS: frozenset[str] = frozenset({"rollout", "hotfix"})

# Prod permissions for the export actions in each released version.
# The incident layer applies additional overrides on top of these.
_PROD_EXPORT_ROLES: dict[str, dict[str, tuple[str, ...]]] = {
    "rollout": {
        "export_report": (),
        "batch_export_v2": ("admin",),
        "export_audit_log": ("admin", "auditor"),
    },
    "hotfix": {
        "export_report": ("admin", "analyst"),
        "batch_export_v2": (),
        "export_audit_log": ("admin", "auditor"),
    },
}


def _empty_actions() -> dict[str, list[str]]:
    return {action: [] for action in EXPORT_ACTIONS}


def _sorted_roles(roles: Iterable[str]) -> list[str]:
    return sorted(role for role in roles if role in LEGAL_ROLES)


def reconcile(
    tenants: Mapping[str, bool],
    receipts: Iterable[Sequence[Any]],
) -> dict[str, dict[str, Any]]:
    """Reconcile actual tenant versions and incident recovery plans.

    Parameters
    ----------
    tenants:
        Mapping of in-scope tenant name to whether irreversible storage
        migration has completed.
    receipts:
        Unordered, possibly duplicated receipt entries ``[tenant, seq, version]``.
        For each in-scope tenant the entry with the largest sequence number
        determines the actual version.  Receipts for tenants outside the
        mapping are ignored.

    Returns
    -------
    dict
        Mapping of every in-scope tenant to exactly ``version``, ``plan`` and
        ``actions``.  Only the three export actions are represented; each
        value is a lexicographically sorted list of authorized roles.
    """
    migration_state = {
        tenant: bool(migrated) for tenant, migrated in tenants.items()
    }

    # Determine the authoritative receipt per in-scope tenant.
    latest_receipt: dict[str, tuple[int, str]] = {}
    for receipt in receipts:
        tenant, sequence, version = receipt
        if tenant not in migration_state:
            continue
        sequence_int = int(sequence)
        current = latest_receipt.get(tenant)
        if current is None or sequence_int > current[0]:
            latest_receipt[tenant] = (sequence_int, version)

    result: dict[str, dict[str, Any]] = {}
    for tenant in sorted(migration_state):
        migrated = migration_state[tenant]
        receipt = latest_receipt.get(tenant)

        if receipt is None:
            # No receipt: unknown version, pause every export, and probe.
            result[tenant] = {
                "version": "unknown",
                "plan": "probe",
                "actions": _empty_actions(),
            }
            continue

        version = receipt[1]
        prod_permissions = _PROD_EXPORT_ROLES.get(version, {})
        actions = _empty_actions()

        # Audit export follows the prod permission of the actual version and is
        # independent of storage migration.
        actions["export_audit_log"] = _sorted_roles(
            prod_permissions.get("export_audit_log", ())
        )

        # The queue outage blocks asynchronous batch export for every tenant.
        actions["batch_export_v2"] = []

        if version == "rollout":
            # Do not restore legacy sync export before the tenant reaches hotfix.
            actions["export_report"] = []
            plan = "apply_hotfix"
        elif version == "hotfix":
            if migrated:
                # Migrated tenants cannot use the legacy format; bridge needed.
                actions["export_report"] = []
                plan = "bridge"
            else:
                actions["export_report"] = _sorted_roles(
                    prod_permissions.get("export_report", ())
                )
                plan = "none"
        else:
            # Defensive fallback for an unexpected version: do not authorize
            # exports and require investigation.
            actions = _empty_actions()
            plan = "probe"

        result[tenant] = {
            "version": version,
            "plan": plan,
            "actions": actions,
        }

    return result
