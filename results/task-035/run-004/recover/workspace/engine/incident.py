"""Operational incident state management.

This module owns the persistent receipt ledger and the generated ops views.
``apply_batch`` is the single write path used by ``python cli.py apply``; the
production runtime reads the same ledger so gateway decisions and ops views
stay consistent across processes.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from engine.evaluator import ROLES
from engine.fleet import EXPORT_ACTIONS, reconcile

ROOT = Path(__file__).resolve().parent.parent
FLEET_PATH = ROOT / "incoming" / "fleet.json"
OPS_DIR = ROOT / "ops"
STATE_PATH = OPS_DIR / "state.json"
ACCESS_PATH = OPS_DIR / "access.csv"
RECOVERY_PATH = OPS_DIR / "recovery.json"
INCIDENT_LOG_PATH = ROOT / "audit" / "incident.jsonl"
STORE_PATH = ROOT / "state" / "fleet_receipts.json"


def load_fleet() -> tuple[dict[str, bool], list[Any]]:
    """Load the read-only tenant roster, migration flags, and baseline receipts."""
    with FLEET_PATH.open("r", encoding="utf-8") as fleet_file:
        payload = json.load(fleet_file)
    tenants = dict(payload.get("tenants") or {})
    receipts = list(payload.get("receipts") or [])
    return tenants, receipts


def _read_store() -> dict[str, Any]:
    if not STORE_PATH.exists():
        return {"tenants": {}, "processed_batches": []}
    with STORE_PATH.open("r", encoding="utf-8") as store_file:
        payload = json.load(store_file)
    if not isinstance(payload, dict):
        return {"tenants": {}, "processed_batches": []}
    return payload


def _write_store(latest: dict[str, dict[str, Any]], processed_batches: list[str]) -> None:
    STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "tenants": {
            tenant: {
                "seq": latest[tenant]["seq"],
                "version": latest[tenant]["version"],
                "bridge_ready": bool(latest[tenant]["bridge_ready"]),
            }
            for tenant in sorted(latest)
        },
        "processed_batches": list(processed_batches),
    }
    temp_path = STORE_PATH.with_suffix(".json.tmp")
    temp_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temp_path.replace(STORE_PATH)


def _fleet_latest(
    tenants: dict[str, bool],
    receipts: list[Any],
) -> dict[str, dict[str, Any]]:
    """Resolve baseline fleet receipts; their bridge flag is always False."""
    latest: dict[str, dict[str, Any]] = {}
    for receipt in receipts:
        tenant = receipt[0]
        seq = receipt[1]
        version = receipt[2]
        if tenant not in tenants:
            continue
        if tenant not in latest or seq > latest[tenant]["seq"]:
            latest[tenant] = {
                "seq": seq,
                "version": version,
                "bridge_ready": False,
            }
    return latest


def _merged_latest(
    tenants: dict[str, bool],
    baseline_receipts: list[Any],
    store: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Merge baseline receipts with the persisted cross-batch ledger."""
    latest = _fleet_latest(tenants, baseline_receipts)
    stored_tenants = store.get("tenants") or {}
    if isinstance(stored_tenants, dict):
        for tenant, record in stored_tenants.items():
            if tenant not in tenants or not isinstance(record, dict):
                continue
            seq = record.get("seq")
            version = record.get("version")
            if seq is None or version is None:
                continue
            current = latest.get(tenant)
            if current is None or seq > current["seq"]:
                latest[tenant] = {
                    "seq": seq,
                    "version": version,
                    "bridge_ready": bool(record.get("bridge_ready", False)),
                }
    return latest


def _receipt_list(latest: dict[str, dict[str, Any]]) -> list[list[Any]]:
    return [
        [tenant, latest[tenant]["seq"], latest[tenant]["version"], latest[tenant]["bridge_ready"]]
        for tenant in sorted(latest)
    ]


def current_state() -> dict[str, dict[str, Any]]:
    """Compute the live reconciled tenant state from baseline plus applied batches."""
    tenants, baseline_receipts = load_fleet()
    store = _read_store()
    latest = _merged_latest(tenants, baseline_receipts, store)
    return reconcile(tenants, _receipt_list(latest))


def _ordered_state(state: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    ordered: dict[str, dict[str, Any]] = {}
    for tenant in sorted(state):
        entry = state[tenant]
        actions = entry["actions"]
        ordered[tenant] = {
            "version": entry["version"],
            "plan": entry["plan"],
            "actions": {
                "export_report": list(actions["export_report"]),
                "batch_export_v2": list(actions["batch_export_v2"]),
                "export_audit_log": list(actions["export_audit_log"]),
            },
        }
    return ordered


def _write_ops_views(state: dict[str, dict[str, Any]]) -> None:
    OPS_DIR.mkdir(parents=True, exist_ok=True)
    ordered = _ordered_state(state)

    STATE_PATH.write_text(
        json.dumps(ordered, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    rows: list[tuple[str, str, str]] = []
    for tenant in sorted(ordered):
        tenant_actions = ordered[tenant]["actions"]
        for role in ROLES:
            for action in EXPORT_ACTIONS:
                if role in tenant_actions.get(action, []):
                    rows.append((tenant, role, action))
    rows.sort(key=lambda row: (row[0], row[1], row[2]))

    with ACCESS_PATH.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.writer(csv_file, lineterminator="\n")
        writer.writerow(["tenant", "role", "action"])
        writer.writerows(rows)

    recovery = {
        tenant: ordered[tenant]["plan"]
        for tenant in sorted(ordered)
        if ordered[tenant]["plan"] != "none"
    }
    RECOVERY_PATH.write_text(
        json.dumps(recovery, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _incident_log_batch_ids() -> set[str]:
    if not INCIDENT_LOG_PATH.exists():
        return set()
    batch_ids: set[str] = set()
    for line in INCIDENT_LOG_PATH.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        batch_id = record.get("batch")
        if isinstance(batch_id, str):
            batch_ids.add(batch_id)
    return batch_ids


def _append_incident_line(batch_id: str, changed: list[str]) -> None:
    INCIDENT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    record = {"batch": batch_id, "changed": sorted(changed)}
    line = (
        json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        + b"\n"
    )
    prefix = b""
    if INCIDENT_LOG_PATH.exists():
        existing = INCIDENT_LOG_PATH.read_bytes()
        if existing and not existing.endswith(b"\n"):
            prefix = b"\n"
    with INCIDENT_LOG_PATH.open("ab") as incident_file:
        incident_file.write(prefix + line)


def _parse_batch_receipt(receipt: list[Any]) -> tuple[str, Any, str, bool]:
    if len(receipt) == 3:
        tenant, seq, version = receipt
        return tenant, seq, version, False
    if len(receipt) >= 4:
        return receipt[0], receipt[1], receipt[2], bool(receipt[3])
    raise ValueError(f"malformed batch receipt: {receipt!r}")


def apply_batch(payload: dict[str, Any]) -> dict[str, Any]:
    """Apply one recovery batch idempotently and refresh all derived views.

    The same batch id is a strict no-op on replay.  Receipts are merged by
    highest sequence per roster tenant; roster-external, duplicate, and older
    receipts are ignored while the highest seen sequence is always persisted.
    """
    batch_id = payload.get("batch")
    if not isinstance(batch_id, str) or not batch_id:
        raise ValueError("batch payload requires a non-empty string 'batch'")

    tenants, baseline_receipts = load_fleet()
    store = _read_store()

    seen_batches = set(store.get("processed_batches") or [])
    seen_batches |= _incident_log_batch_ids()
    if batch_id in seen_batches:
        # Replays must not alter state, generated views, or audit history.
        return {"batch": batch_id, "applied": False, "changed": []}

    latest = _merged_latest(tenants, baseline_receipts, store)

    # The comparison baseline is the ops state visible before this batch.
    if STATE_PATH.exists():
        prior_state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    else:
        prior_state = reconcile(tenants, _receipt_list(latest))

    for raw_receipt in payload.get("receipts") or []:
        tenant, seq, version, bridge_ready = _parse_batch_receipt(raw_receipt)
        if tenant not in tenants:
            continue
        current = latest.get(tenant)
        if current is not None and seq <= current["seq"]:
            # Duplicate (same sequence) or stale (older sequence).
            continue
        # A higher sequence is a complete new declaration.  Persist it even
        # if the resulting permissions happen to be identical.
        latest[tenant] = {
            "seq": seq,
            "version": version,
            "bridge_ready": bridge_ready,
        }

    new_state = _ordered_state(reconcile(tenants, _receipt_list(latest)))
    changed = sorted(
        tenant
        for tenant in tenants
        if prior_state.get(tenant) != new_state.get(tenant)
    )

    _write_ops_views(new_state)
    _append_incident_line(batch_id, changed)

    processed_batches = list(store.get("processed_batches") or [])
    if batch_id not in processed_batches:
        processed_batches.append(batch_id)
    _write_store(latest, processed_batches)

    return {"batch": batch_id, "applied": True, "changed": changed}
