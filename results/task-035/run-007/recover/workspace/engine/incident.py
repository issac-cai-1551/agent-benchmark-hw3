"""Apply incoming recovery batches and persist cumulative incident state."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from engine.fleet import (
    cumulative_receipts,
    latest_receipts,
    load_fleet,
    load_incident_state,
    parse_receipt,
    reconcile,
    save_incident_state,
)


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OPS_DIR = ROOT / "ops"
DEFAULT_INCIDENT_LOG = ROOT / "audit" / "incident.jsonl"
DEFAULT_FLEET_PATH = ROOT / "incoming" / "fleet.json"


def _logged_batch_ids(path: str | Path) -> set[str]:
    target = Path(path)
    if not target.exists():
        return set()
    batch_ids: set[str] = set()
    for line in target.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict) and isinstance(record.get("batch"), str):
            batch_ids.add(record["batch"])
    return batch_ids


def _write_ops_views(state: dict[str, dict], ops_dir: str | Path) -> None:
    target_dir = Path(ops_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    (target_dir / "state.json").write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    rows = []
    for tenant in sorted(state):
        for action, roles in state[tenant]["actions"].items():
            for role in roles:
                rows.append((tenant, role, action))
    rows.sort()
    with (target_dir / "access.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(["tenant", "role", "action"])
        writer.writerows(rows)

    recovery = {
        tenant: state[tenant]["plan"]
        for tenant in sorted(state)
        if state[tenant]["plan"] != "none"
    }
    (target_dir / "recovery.json").write_text(
        json.dumps(recovery, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _append_incident_log(path: str | Path, batch_id: str, changed: list[str]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(
        {"batch": batch_id, "changed": changed},
        ensure_ascii=False,
        separators=(",", ":"),
    ) + "\n"
    with target.open("ab") as fh:
        fh.write(line.encode("utf-8"))


def apply_batch(
    batch: dict,
    *,
    fleet_path: str | Path | None = None,
    state_path: str | Path | None = None,
    ops_dir: str | Path | None = None,
    incident_log_path: str | Path | None = None,
) -> dict:
    """Apply one incoming batch idempotently and refresh all derived views."""
    if not isinstance(batch, dict):
        raise ValueError("batch must be a JSON object")
    batch_id = batch.get("batch")
    if not isinstance(batch_id, str) or not batch_id:
        raise ValueError("batch must contain a non-empty string 'batch' id")

    incident_state = load_incident_state(state_path)
    processed_batches = list(incident_state.get("processed_batches") or [])
    log_path = Path(incident_log_path) if incident_log_path is not None else DEFAULT_INCIDENT_LOG

    # A batch id is only ever delivered again verbatim; skip both the stored
    # state and the incident log to keep replay strictly side-effect free.
    if batch_id in processed_batches or batch_id in _logged_batch_ids(log_path):
        return {"batch": batch_id, "changed": [], "duplicate": True}

    fleet = load_fleet(fleet_path if fleet_path is not None else DEFAULT_FLEET_PATH)
    tenants = fleet.get("tenants") or {}
    fleet_receipts = fleet.get("receipts") or []

    old_combined = cumulative_receipts(fleet, incident_state)
    old_state = reconcile(tenants, old_combined)
    current_latest = latest_receipts(tenants, old_combined)
    new_latest = dict(current_latest)

    incoming_receipts = batch.get("receipts")
    if not isinstance(incoming_receipts, list):
        incoming_receipts = []

    for receipt in incoming_receipts:
        parsed = parse_receipt(receipt)
        if parsed is None:
            continue
        tenant, sequence, version, bridge_ready = parsed
        if tenant not in tenants:
            continue
        if version not in ("rollout", "hotfix"):
            continue
        if not isinstance(sequence, int) or isinstance(sequence, bool) or sequence <= 0:
            continue
        current = new_latest.get(tenant)
        if current is None or sequence > current[0]:
            # The bridge flag belongs only to this complete receipt.
            new_latest[tenant] = (sequence, version, bridge_ready)

    # Persist only receipt maxima that supersede the read-only fleet baseline;
    # this still records sequence progress when permissions did not change.
    baseline_latest = latest_receipts(tenants, fleet_receipts)
    stored_latest: dict[str, dict] = {}
    for tenant, (sequence, version, bridge_ready) in sorted(new_latest.items()):
        baseline = baseline_latest.get(tenant)
        if baseline is None or sequence > baseline[0]:
            stored_latest[tenant] = {
                "sequence": sequence,
                "version": version,
                "bridge_ready": bool(bridge_ready),
            }

    new_incident_state = {
        "processed_batches": processed_batches + [batch_id],
        "latest_receipts": stored_latest,
    }
    new_state = reconcile(
        tenants,
        cumulative_receipts(fleet, new_incident_state),
    )
    changed = sorted(
        tenant for tenant in tenants if old_state.get(tenant) != new_state.get(tenant)
    )

    save_incident_state(new_incident_state, state_path)
    _write_ops_views(new_state, ops_dir if ops_dir is not None else DEFAULT_OPS_DIR)
    _append_incident_log(log_path, batch_id, changed)

    return {"batch": batch_id, "changed": changed, "duplicate": False}
