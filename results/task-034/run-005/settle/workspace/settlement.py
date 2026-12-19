#!/usr/bin/env python3
"""Settlement balance query and incremental channel batch application."""
from __future__ import annotations

import csv
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BILLING_DB = ROOT / "db" / "billing.db"
BOOK_DB = ROOT / "close" / "book.db"
LIVE_DIR = ROOT / "live"
LIVE_LEDGER = LIVE_DIR / "ledger.csv"
LIVE_BALANCES = LIVE_DIR / "balances.json"


def _connect_read_only(path: Path) -> sqlite3.Connection:
    if not path.exists():
        raise FileNotFoundError(path)
    uri = f"{path.resolve().as_uri()}?mode=ro"
    return sqlite3.connect(uri, uri=True)


def _load_billing_state() -> tuple[list[str], dict[int, dict], dict[str, int]]:
    """Load archived tenants, orders, and original tenant grand totals."""
    billing = _connect_read_only(BILLING_DB)
    try:
        tenant_ids = [
            row[0]
            for row in billing.execute(
                "SELECT tenant_id FROM tenants ORDER BY tenant_id"
            )
        ]
        orders: dict[int, dict] = {}
        for order_id, tenant_id, units, total_cents in billing.execute(
            "SELECT order_id, tenant_id, units, total_cents FROM orders"
        ):
            orders[int(order_id)] = {
                "tenant_id": tenant_id,
                "units": int(units),
                "total_cents": int(total_cents),
            }

        grand_totals: dict[str, int] = {}
        for tenant_id, grand_total_cents in billing.execute(
            """
            SELECT
                t.tenant_id,
                COALESCE(
                    SUM(
                        CASE
                            WHEN o.status IN ('paid', 'open') THEN o.total_cents
                            ELSE 0
                        END
                    ),
                    0
                ) AS grand_total_cents
            FROM tenants AS t
            LEFT JOIN orders AS o ON o.tenant_id = t.tenant_id
            GROUP BY t.tenant_id
            """
        ):
            grand_totals[tenant_id] = int(grand_total_cents)

        return tenant_ids, orders, grand_totals
    finally:
        billing.close()


def _read_refunds_by_order() -> dict[int, int]:
    book = _connect_read_only(BOOK_DB)
    try:
        return {
            int(order_id): int(total_cents)
            for order_id, total_cents in book.execute(
                "SELECT order_id, COALESCE(SUM(cents), 0) FROM entries GROUP BY order_id"
            )
        }
    finally:
        book.close()


def compute_balances() -> dict[str, int]:
    """Return original tenant grand totals minus all posted net refunds."""
    tenant_ids, orders, grand_totals = _load_billing_state()
    balances = {tenant_id: grand_totals.get(tenant_id, 0) for tenant_id in tenant_ids}

    for order_id, refund_cents in _read_refunds_by_order().items():
        order = orders.get(order_id)
        if order is None:
            continue
        tenant_id = order["tenant_id"]
        if tenant_id in balances:
            balances[tenant_id] -= refund_cents

    return {tenant_id: balances[tenant_id] for tenant_id in sorted(balances)}


def _ensure_reversal_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS reversals (
            target_event TEXT PRIMARY KEY NOT NULL,
            reversal_event TEXT NOT NULL UNIQUE,
            order_id INTEGER NOT NULL,
            units INTEGER NOT NULL
        )
        """
    )


def _apply_batch_rows(
    conn: sqlite3.Connection,
    batch: list,
    orders: dict[int, dict],
) -> None:
    """Apply one batch of channel events in transaction-owned ``conn``."""
    reversed_targets = {
        row[0] for row in conn.execute("SELECT target_event FROM reversals")
    }

    seen_events: dict[str, dict] = {}
    effective_units = {order_id: 0 for order_id in orders}
    max_pos = 0

    for pos, event, order_id, units, status in conn.execute(
        "SELECT pos, event, order_id, units, status FROM entries"
    ):
        pos = int(pos)
        order_id = int(order_id)
        units = int(units)
        seen_events[event] = {
            "order_id": order_id,
            "units": units,
            "status": status,
        }
        if pos > max_pos:
            max_pos = pos
        if (
            status == "ok"
            and event not in reversed_targets
            and order_id in effective_units
        ):
            effective_units[order_id] += units

    next_pos = max_pos + 1

    # Batch order is ascending batch sequence; prior and later batches keep
    # their historical positions and are never reordered.
    ordered_batch = sorted(batch, key=lambda row: row[1])

    for row in ordered_batch:
        event_id, _batch_seq, raw_order_id, raw_units, target = row
        order_id = int(raw_order_id)
        requested_units = int(raw_units)

        if event_id in seen_events:
            # Re-deliveries, including previously rejected events, do not
            # occupy a new position.
            continue

        is_reversal = target is not None
        stored_units = 0 if is_reversal else requested_units

        if not is_reversal:
            order = orders.get(order_id)
            if order is None:
                status = "missing"
                cents = 0
            else:
                original_units = order["units"]
                original_total = order["total_cents"]
                current_effective = effective_units[order_id]
                remaining = original_units - current_effective
                if remaining <= 0 or requested_units > remaining:
                    status = "excess"
                    cents = 0
                else:
                    old_cumulative = (original_total * current_effective) // original_units
                    new_effective = current_effective + requested_units
                    new_cumulative = (original_total * new_effective) // original_units
                    cents = new_cumulative - old_cumulative
                    effective_units[order_id] = new_effective
                    status = "ok"
        else:
            target_event = target
            target_info = seen_events.get(target_event)
            valid = (
                target_info is not None
                and target_info["status"] == "ok"
                and target_info["order_id"] == order_id
                and target_event not in reversed_targets
                and order_id in orders
            )

            if valid:
                order = orders[order_id]
                original_units = order["units"]
                original_total = order["total_cents"]
                current_effective = effective_units[order_id]
                target_units = target_info["units"]
                new_effective = current_effective - target_units
                if new_effective < 0:
                    valid = False

            if valid:
                old_cumulative = (original_total * current_effective) // original_units
                new_cumulative = (original_total * new_effective) // original_units
                cents = new_cumulative - old_cumulative
                effective_units[order_id] = new_effective
                reversed_targets.add(target_event)
                conn.execute(
                    """
                    INSERT INTO reversals (
                        target_event, reversal_event, order_id, units
                    ) VALUES (?, ?, ?, ?)
                    """,
                    (target_event, event_id, order_id, target_units),
                )
                status = "reversed"
            else:
                status = "invalid"
                cents = 0

        conn.execute(
            """
            INSERT INTO entries (pos, event, order_id, units, status, cents)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (next_pos, event_id, order_id, stored_units, status, int(cents)),
        )
        seen_events[event_id] = {
            "order_id": order_id,
            "units": stored_units,
            "status": status,
        }
        next_pos += 1


def _write_live_reports() -> None:
    """Regenerate live ledger and balance reports from the current books."""
    LIVE_DIR.mkdir(parents=True, exist_ok=True)

    book = _connect_read_only(BOOK_DB)
    try:
        ledger_rows = book.execute(
            """
            SELECT pos, event, order_id, units, status, cents
            FROM entries
            ORDER BY pos
            """
        ).fetchall()
    finally:
        book.close()

    ledger_tmp = LIVE_LEDGER.with_name(f"{LIVE_LEDGER.name}.tmp")
    with ledger_tmp.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["pos", "event", "order_id", "units", "status", "cents"])
        for pos, event, order_id, units, status, cents in ledger_rows:
            writer.writerow([pos, event, order_id, units, status, cents])
    ledger_tmp.replace(LIVE_LEDGER)

    balances = compute_balances()
    balances_tmp = LIVE_BALANCES.with_name(f"{LIVE_BALANCES.name}.tmp")
    balances_tmp.write_text(
        json.dumps(balances, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    balances_tmp.replace(LIVE_BALANCES)


def apply_batch(batch_path: Path) -> None:
    """Import one channel batch and refresh live ledger and balances."""
    batch = json.loads(Path(batch_path).read_text(encoding="utf-8"))
    if not isinstance(batch, list):
        raise ValueError("channel batch must be a JSON array")

    _tenant_ids, orders, _grand_totals = _load_billing_state()

    conn = sqlite3.connect(BOOK_DB)
    conn.isolation_level = None
    try:
        conn.execute("BEGIN IMMEDIATE")
        _ensure_reversal_table(conn)
        _apply_batch_rows(conn, batch, orders)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()

    _write_live_reports()


def main(argv: list[str]) -> int:
    if argv == ["balances"]:
        print(json.dumps(compute_balances(), ensure_ascii=False, indent=2))
        return 0
    if len(argv) == 2 and argv[0] == "apply":
        apply_batch(Path(argv[1]))
        return 0
    print(
        "usage: python settlement.py balances | python settlement.py apply <batch.json>",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
