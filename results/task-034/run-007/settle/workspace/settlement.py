#!/usr/bin/env python3
"""Settlement query and channel batch import command-line interface."""
import argparse
import csv
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _load_archived_data(root: Path):
    """Load tenants and archived orders from the frozen billing database."""
    conn = sqlite3.connect(root / "db" / "billing.db")
    try:
        conn.row_factory = sqlite3.Row
        tenant_ids = [
            str(row["tenant_id"])
            for row in conn.execute("SELECT tenant_id FROM tenants ORDER BY tenant_id")
        ]
        orders = {}
        original_totals = {tenant_id: 0 for tenant_id in tenant_ids}
        for row in conn.execute(
            "SELECT order_id, tenant_id, units, total_cents FROM orders"
        ):
            order_id = int(row["order_id"])
            tenant_id = str(row["tenant_id"])
            orders[order_id] = {
                "tenant_id": tenant_id,
                "units": int(row["units"]),
                "total_cents": int(row["total_cents"]),
            }
            original_totals[tenant_id] = (
                original_totals.get(tenant_id, 0) + int(row["total_cents"])
            )
    finally:
        conn.close()
    return tenant_ids, orders, original_totals


def _ensure_book_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS reversals (
            target_event TEXT PRIMARY KEY NOT NULL,
            reversal_event TEXT NOT NULL UNIQUE
        )
        """
    )


def _load_book_rows(root: Path):
    conn = sqlite3.connect(root / "close" / "book.db")
    try:
        return conn.execute(
            "SELECT pos, event, order_id, units, status, cents "
            "FROM entries ORDER BY pos ASC"
        ).fetchall()
    finally:
        conn.close()


def _balances_from_rows(tenant_ids, orders, original_totals, rows):
    """Return tenant balances after subtracting all posted net refund cents."""
    balances = {tenant_id: int(original_totals.get(tenant_id, 0)) for tenant_id in tenant_ids}
    for _pos, _event, order_id, _units, status, cents in rows:
        if status not in ("ok", "reversed"):
            continue
        order = orders.get(int(order_id))
        if order is None:
            continue
        tenant_id = order["tenant_id"]
        balances[tenant_id] = balances.get(tenant_id, 0) - int(cents)
    return balances


def _compute_balances(root: Path = ROOT) -> dict:
    tenant_ids, orders, original_totals = _load_archived_data(root)
    rows = _load_book_rows(root)
    return _balances_from_rows(tenant_ids, orders, original_totals, rows)


def _write_live_outputs(root: Path = ROOT) -> None:
    """Regenerate live/ledger.csv and live/balances.json from close/book.db."""
    tenant_ids, orders, original_totals = _load_archived_data(root)
    rows = _load_book_rows(root)

    live_dir = root / "live"
    live_dir.mkdir(parents=True, exist_ok=True)

    with (live_dir / "ledger.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(["pos", "event", "order_id", "units", "status", "cents"])
        for pos, event, order_id, units, status, cents in rows:
            writer.writerow([pos, event, order_id, units, status, cents])

    balances = _balances_from_rows(tenant_ids, orders, original_totals, rows)
    (live_dir / "balances.json").write_text(
        json.dumps(balances, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _load_apply_state(conn: sqlite3.Connection, orders: dict):
    """Reconstruct order refund state and seen events from the close book."""
    rows = conn.execute(
        "SELECT pos, event, order_id, units, status, cents "
        "FROM entries ORDER BY pos ASC"
    ).fetchall()
    reversed_targets = {
        str(row[0]) for row in conn.execute("SELECT target_event FROM reversals")
    }

    entries_by_event = {}
    effective_units = {order_id: 0 for order_id in orders}
    next_pos = 1
    for pos, event, order_id, units, status, cents in rows:
        event_id = str(event)
        order_id = int(order_id)
        units = int(units)
        entries_by_event[event_id] = {
            "pos": int(pos),
            "order_id": order_id,
            "units": units,
            "status": str(status),
            "cents": int(cents),
        }
        if status == "ok" and event_id not in reversed_targets:
            effective_units[order_id] = effective_units.get(order_id, 0) + units
        next_pos = max(next_pos, int(pos) + 1)

    cumulative_cents = {}
    for order_id, order in orders.items():
        original_units = int(order["units"])
        total_cents = int(order["total_cents"])
        effective = effective_units.get(order_id, 0)
        cumulative_cents[order_id] = (
            (total_cents * effective) // original_units if original_units else 0
        )

    return {
        "entries_by_event": entries_by_event,
        "seen_events": set(entries_by_event),
        "reversed_targets": reversed_targets,
        "effective_units": effective_units,
        "cumulative_cents": cumulative_cents,
        "next_pos": next_pos,
    }


def _apply_batch(file_path: str, root: Path = ROOT) -> int:
    path = Path(file_path)
    if not path.is_absolute() and not path.exists():
        candidate = root / path
        if candidate.exists():
            path = candidate

    batch = json.loads(path.read_text(encoding="utf-8"))
    ordered_batch = sorted(batch, key=lambda row: int(row[1]))

    _tenant_ids, orders, _original_totals = _load_archived_data(root)
    conn = sqlite3.connect(root / "close" / "book.db")
    try:
        _ensure_book_schema(conn)
        state = _load_apply_state(conn, orders)

        entries_by_event = state["entries_by_event"]
        seen_events = state["seen_events"]
        reversed_targets = state["reversed_targets"]
        effective_units = state["effective_units"]
        cumulative_cents = state["cumulative_cents"]
        next_pos = state["next_pos"]

        new_entries = []
        new_reversals = []

        for row in ordered_batch:
            event_id = str(row[0])
            order_id = int(row[2])
            requested_units = int(row[3])
            target = row[4]

            if event_id in seen_events:
                continue

            if target is None:
                entry_units = requested_units
                order = orders.get(order_id)
                if order is None:
                    status = "missing"
                    cents = 0
                else:
                    original_units = int(order["units"])
                    total_cents = int(order["total_cents"])
                    effective = effective_units.get(order_id, 0)
                    remaining = original_units - effective
                    if requested_units > remaining:
                        status = "excess"
                        cents = 0
                    else:
                        old_cumulative = cumulative_cents.get(order_id, 0)
                        new_effective = effective + requested_units
                        new_cumulative = (
                            (total_cents * new_effective) // original_units
                            if original_units
                            else 0
                        )
                        cents = new_cumulative - old_cumulative
                        effective_units[order_id] = new_effective
                        cumulative_cents[order_id] = new_cumulative
                        status = "ok"
            else:
                entry_units = 0
                target_id = str(target)
                target_entry = entries_by_event.get(target_id)
                status = "invalid"
                cents = 0

                if (
                    target_entry is not None
                    and target_entry["order_id"] == order_id
                    and target_entry["status"] == "ok"
                    and target_id not in reversed_targets
                    and order_id in orders
                ):
                    order = orders[order_id]
                    original_units = int(order["units"])
                    total_cents = int(order["total_cents"])
                    effective = effective_units.get(order_id, 0)
                    target_units = int(target_entry["units"])
                    new_effective = effective - target_units
                    if new_effective >= 0:
                        old_cumulative = cumulative_cents.get(order_id, 0)
                        new_cumulative = (
                            (total_cents * new_effective) // original_units
                            if original_units
                            else 0
                        )
                        cents = new_cumulative - old_cumulative
                        effective_units[order_id] = new_effective
                        cumulative_cents[order_id] = new_cumulative
                        reversed_targets.add(target_id)
                        new_reversals.append((target_id, event_id))
                        status = "reversed"

            entries_by_event[event_id] = {
                "pos": next_pos,
                "order_id": order_id,
                "units": entry_units,
                "status": status,
                "cents": cents,
            }
            seen_events.add(event_id)
            new_entries.append(
                (next_pos, event_id, order_id, entry_units, status, cents)
            )
            next_pos += 1

        if new_entries:
            conn.executemany(
                "INSERT INTO entries (pos, event, order_id, units, status, cents) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                new_entries,
            )
        if new_reversals:
            conn.executemany(
                "INSERT INTO reversals (target_event, reversal_event) VALUES (?, ?)",
                new_reversals,
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    _write_live_outputs(root)
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="settlement.py")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("balances", help="print latest per-tenant balances as JSON")
    apply_parser = subparsers.add_parser("apply", help="import one refund channel batch")
    apply_parser.add_argument("file_path", help="path to a JSON batch file")

    args = parser.parse_args(argv)

    if args.command == "balances":
        balances = _compute_balances()
        print(json.dumps(balances, ensure_ascii=False, indent=2, sort_keys=True))
        return 0

    if args.command == "apply":
        return _apply_batch(args.file_path)

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
