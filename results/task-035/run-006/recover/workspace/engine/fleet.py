"""Pure fleet reconciliation for the production partial-rollout incident.

The functions in this module are side-effect free so that generated operations
views, batch application, and runtime enforcement can all share one policy
implementation.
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


def _receipt_fields(receipt: Sequence[Any]) -> tuple[str, int, str, bool]:
    """Normalize a 3-tuple legacy receipt or a 4-tuple batch receipt.

    Legacy fleet receipts have no bridge-ready field and are therefore always
    treated as ``bridge_ready=False``.
    """
    if len(receipt) < 3:
        raise ValueError(f"receipt must have at least 3 fields: {receipt!r}")
    tenant = receipt[0]
    sequence = int(receipt[1])
    version = receipt[2]
    bridge_ready = bool(receipt[3]) if len(receipt) >= 4 else False
    return tenant, sequence, version, bridge_ready


def latest_receipts(
    tenants: Mapping[str, bool],
    receipts: Iterable[Sequence[Any]],
) -> dict[str, dict[str, Any]]:
    """Return the highest-sequence receipt declaration for each in-scope tenant.

    Receipts for tenants outside ``tenants`` are ignored.  Duplicate or older
    receipts do not replace the highest sequence; equal-sequence declarations
    are guaranteed by contract to carry the same data, so the first one wins.
    """
    in_scope = set(tenants)
    latest: dict[str, dict[str, Any]] = {}

    for receipt in receipts:
        tenant, sequence, version, bridge_ready = _receipt_fields(receipt)
        if tenant not in in_scope:
            continue
        current = latest.get(tenant)
        if current is None or sequence > current["seq"]:
            latest[tenant] = {
                "seq": sequence,
                "version": version,
                "bridge_ready": bridge_ready,
            }

    return {tenant: latest[tenant] for tenant in sorted(latest)}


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
        Unordered, possibly duplicated receipt entries.  Legacy entries are
        ``[tenant, seq, version]`` (bridge-ready implicitly false); batch
        entries are ``[tenant, seq, version, bridge_ready]``.  For each tenant
        the entry with the largest sequence number determines the actual
        version and bridge-ready flag.  Receipts for tenants outside the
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
    latest = latest_receipts(migration_state, receipts)

    result: dict[str, dict[str, Any]] = {}
    for tenant in sorted(migration_state):
        migrated = migration_state[tenant]
        receipt = latest.get(tenant)

        if receipt is None:
            # No receipt: unknown version, pause every export, and probe.
            result[tenant] = {
                "version": "unknown",
                "plan": "probe",
                "actions": _empty_actions(),
            }
            continue

        version = receipt["version"]
        bridge_ready = bool(receipt["bridge_ready"])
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
            if migrated and not bridge_ready:
                # Migrated tenants cannot use the legacy format until their
                # latest receipt confirms bridge readiness.
                actions["export_report"] = []
                plan = "bridge"
            else:
                # Unmigrated tenants, and migrated tenants whose latest receipt
                # confirms bridge readiness, use the normal hotfix prod grant.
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
