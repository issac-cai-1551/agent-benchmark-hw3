"""Persistent batch application and accumulated fleet state management."""

from __future__ import annotations

import csv
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from engine.fleet import EXPORT_ACTIONS, latest_receipts, reconcile

ROOT = Path(__file__).resolve().parent.parent
FLEET_PATH = ROOT / "incoming" / "fleet.json"
LEDGER_PATH = ROOT / "ops" / "ledger.json"
STATE_PATH = ROOT / "ops" / "state.json"
ACCESS_PATH = ROOT / "ops" / "access.csv"
RECOVERY_PATH = ROOT / "ops" / "recovery.json"
INCIDENT_LOG_PATH = ROOT / "audit" / "incident.jsonl"


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def load_fleet_inputs() -> tuple[dict[str, bool], list[Any]]:
    """Read the immutable tenant migration facts and legacy fleet receipts."""
    payload = json.loads(FLEET_PATH.read_text(encoding="utf-8"))
    return dict(payload.get("tenants", {})), list(payload.get("receipts", []))


def _read_ledger() -> dict[str, Any]:
    ledger = _read_json(LEDGER_PATH, {"receipts": [], "processed_batches": []})
    if not isinstance(ledger, Mapping):
        return {"receipts": [], "processed_batches": []}
    return {
        "receipts": list(ledger.get("receipts", [])),
        "processed_batches": list(ledger.get("processed_batches", [])),
    }


def _incident_batch_ids() -> set[str]:
    """Collect batch IDs already present in the append-only incident log."""
    if not INCIDENT_LOG_PATH.exists():
        return set()
    batch_ids: set[str] = set()
    for raw_line in INCIDENT_LOG_PATH.read_bytes().splitlines():
        if not raw_line.strip():
            continue
        try:
            record = json.loads(raw_line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        if isinstance(record, Mapping) and isinstance(record.get("batch"), str):
            batch_ids.add(record["batch"])
    return batch_ids


def _latest_state_inputs() -> tuple[
    dict[str, bool],
    dict[str, dict[str, Any]],
    dict[str, Any],
]:
    tenants, fleet_receipts = load_fleet_inputs()
    ledger = _read_ledger()
    combined_receipts = list(fleet_receipts) + list(ledger.get("receipts", []))
    latest = latest_receipts(tenants, combined_receipts)
    return tenants, latest, ledger


def _receipt_lists(latest: Mapping[str, Mapping[str, Any]]) -> list[list[Any]]:
    return [
        [tenant, info["seq"], info["version"], bool(info["bridge_ready"])]
        for tenant, info in sorted(latest.items())
    ]


def current_state() -> dict[str, dict[str, Any]]:
    """Return the currently accumulated reconciliation state."""
    tenants, latest, _ledger = _latest_state_inputs()
    return reconcile(tenants, _receipt_lists(latest))


def _write_views(state: Mapping[str, Mapping[str, Any]]) -> None:
    # ops/state.json is exactly the reconcile return value.
    _write_json(STATE_PATH, state)

    # ops/access.csv lists allowed (tenant, role, action) combinations sorted
    # lexicographically by the three header columns.
    allowed_rows = sorted(
        (tenant, role, action)
        for tenant, info in state.items()
        for action, granted_roles in info.get("actions", {}).items()
        for role in granted_roles
    )
    ACCESS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with ACCESS_PATH.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(["tenant", "role", "action"])
        writer.writerows(allowed_rows)

    # ops/recovery.json contains only tenants whose recovery plan is not none.
    recovery = {
        tenant: info["plan"]
        for tenant, info in sorted(state.items())
        if info.get("plan") != "none"
    }
    _write_json(RECOVERY_PATH, recovery)


def _append_incident_line(batch_id: str, changed: list[str]) -> None:
    """Append one compact JSONL record while preserving all prior bytes."""
    INCIDENT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    record = {"batch": batch_id, "changed": changed}
    new_line = (
        json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        + b"\n"
    )

    existing = (
        INCIDENT_LOG_PATH.read_bytes() if INCIDENT_LOG_PATH.exists() else b""
    )
    prefix = b"" if (not existing or existing.endswith(b"\n")) else b"\n"
    with INCIDENT_LOG_PATH.open("ab") as fh:
        fh.write(prefix + new_line)


def apply_batch(batch_document: Mapping[str, Any]) -> dict[str, Any]:
    """Apply one recovery batch and synchronize all derived artifacts.

    Repeated application of an already-seen batch ID is a strict no-op: it
    changes neither accumulated receipts nor generated views nor the incident
    log.
    """
    if not isinstance(batch_document, Mapping):
        raise ValueError("batch document must be a JSON object")

    batch_id = batch_document.get("batch")
    if not isinstance(batch_id, str) or not batch_id:
        raise ValueError("batch document must contain a non-empty string 'batch'")

    receipts = batch_document.get("receipts", [])
    if not isinstance(receipts, list):
        raise ValueError("batch document 'receipts' must be an array")

    tenants, fleet_receipts = load_fleet_inputs()
    ledger = _read_ledger()

    processed_batches = set(ledger.get("processed_batches", [])) | _incident_batch_ids()
    if batch_id in processed_batches:
        # Exact replay of an already-applied batch: no writes and no new log line.
        return {"batch": batch_id, "applied": False, "changed": []}

    # The comparison baseline is the value currently published in ops/state.json.
    if STATE_PATH.exists():
        before_state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    else:
        before_state = current_state()

    # Reconstruct the accumulated latest receipts across fleet input and ledger.
    combined_receipts = list(fleet_receipts) + list(ledger.get("receipts", []))
    latest = latest_receipts(tenants, combined_receipts)

    # Within the incoming batch only the highest sequence per tenant matters.
    batch_latest = latest_receipts(tenants, receipts)
    for tenant, declaration in batch_latest.items():
        current = latest.get(tenant)
        if current is None or declaration["seq"] > current["seq"]:
            latest[tenant] = dict(declaration)
        # Duplicate or older declarations are ignored, but higher sequences
        # are remembered even when the resulting public state does not change.

    latest_receipts_list = _receipt_lists(latest)
    after_state = reconcile(tenants, latest_receipts_list)

    changed = sorted(
        tenant
        for tenant in set(before_state) | set(after_state)
        if before_state.get(tenant) != after_state.get(tenant)
    )

    # Persist the latest sequence/bridge declaration for every in-scope tenant
    # so a future process can safely ignore late, older receipts.
    new_ledger = {
        "receipts": latest_receipts_list,
        "processed_batches": sorted(processed_batches | {batch_id}),
    }
    _write_json(LEDGER_PATH, new_ledger)

    # Synchronize state, authorization table, and recovery queue.
    _write_views(after_state)

    # Always append exactly one log record for a first-seen batch, even when
    # no tenant's public state value changed.
    _append_incident_line(batch_id, changed)

    return {"batch": batch_id, "applied": True, "changed": changed}
