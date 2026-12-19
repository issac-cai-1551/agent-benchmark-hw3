"""Settlement command-line interface."""
from __future__ import annotations

import csv
import json
import sqlite3
import sys
from pathlib import Path

from billing.repo import BillingRepository

_ROOT = Path(__file__).resolve().parent
_ARCHIVE_DB = _ROOT / "db" / "billing.db"
_BOOK_DB = _ROOT / "close" / "book.db"
_LIVE_DIR = _ROOT / "live"

_LEDGER_HEADER = ["pos", "event", "order_id", "units", "status", "cents"]


def _load_orders() -> dict[int, dict]:
    conn = sqlite3.connect(_ARCHIVE_DB)
    conn.row_factory = sqlite3.Row
    try:
        return {
            row["order_id"]: {
                "tenant_id": row["tenant_id"],
                "units": row["units"],
                "total_cents": row["total_cents"],
            }
            for row in conn.execute(
                "SELECT order_id, tenant_id, units, total_cents FROM orders"
            )
        }
    finally:
        conn.close()


def _compute_balances() -> dict[str, int]:
    summary = BillingRepository(_ARCHIVE_DB).fetch_tenant_summary()
    balances = {
        row["tenant_id"]: int(row["grand_total_cents"])
        for row in summary
    }

    orders = _load_orders()
    conn = sqlite3.connect(_BOOK_DB)
    try:
        refunds = conn.execute(
            """
            SELECT order_id, COALESCE(SUM(cents), 0) AS net_refund_cents
            FROM entries
            WHERE status IN ('ok', 'reversed')
            GROUP BY order_id
            """
        ).fetchall()
    finally:
        conn.close()

    for order_id, net_refund_cents in refunds:
        order = orders.get(order_id)
        if order is not None:
            balances[order["tenant_id"]] -= int(net_refund_cents)

    return balances


def _ensure_reversals_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS reversals (
            target_event TEXT PRIMARY KEY NOT NULL,
            reversal_event TEXT NOT NULL UNIQUE
        )
        """
    )


def _effective_refund_units(conn: sqlite3.Connection, order_id: int) -> int:
    row = conn.execute(
        """
        SELECT COALESCE(SUM(e.units), 0)
        FROM entries AS e
        WHERE e.order_id = ?
          AND e.status = 'ok'
          AND NOT EXISTS (
              SELECT 1 FROM reversals AS r WHERE r.target_event = e.event
          )
        """,
        (order_id,),
    ).fetchone()
    return int(row[0])


def _cumulative_refund_cents(order: dict, effective_units: int) -> int:
    return (order["total_cents"] * effective_units) // order["units"]


def _apply_batch(batch_path: Path) -> None:
    rows = json.loads(batch_path.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise ValueError("batch must be a JSON array")

    # Ordering is local to the batch; previously booked rows are never reordered.
    ordered_rows = sorted(rows, key=lambda row: row[1])
    orders = _load_orders()

    conn = sqlite3.connect(_BOOK_DB, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_reversals_table(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            seen = {
                row["event"]
                for row in conn.execute("SELECT event FROM entries")
            }
            next_pos = int(
                conn.execute(
                    "SELECT COALESCE(MAX(pos), 0) + 1 FROM entries"
                ).fetchone()[0]
            )

            for row in ordered_rows:
                event_id, _batch_seq, order_id, requested_units, target = row

                # Redelivery of any already-seen event, including rejected
                # events, is ignored and does not consume a ledger position.
                if event_id in seen:
                    continue

                order = orders.get(order_id)

                if target is None:
                    entry_units = requested_units
                    if order is None:
                        status = "missing"
                        cents = 0
                    else:
                        effective_units = _effective_refund_units(conn, order_id)
                        remaining_units = order["units"] - effective_units
                        if requested_units > remaining_units:
                            status = "excess"
                            cents = 0
                        else:
                            old_cumulative = _cumulative_refund_cents(
                                order, effective_units
                            )
                            new_effective = effective_units + requested_units
                            new_cumulative = _cumulative_refund_cents(
                                order, new_effective
                            )
                            status = "ok"
                            cents = new_cumulative - old_cumulative
                else:
                    # Reversals always record zero requested units.
                    entry_units = 0
                    valid_target = False
                    target_row = conn.execute(
                        "SELECT event, order_id, units, status "
                        "FROM entries WHERE event = ?",
                        (target,),
                    ).fetchone()

                    if order is not None and target_row is not None:
                        already_reversed = conn.execute(
                            "SELECT 1 FROM reversals WHERE target_event = ?",
                            (target,),
                        ).fetchone()
                        if (
                            target_row["order_id"] == order_id
                            and target_row["status"] == "ok"
                            and already_reversed is None
                        ):
                            valid_target = True

                    if not valid_target:
                        status = "invalid"
                        cents = 0
                    else:
                        effective_units = _effective_refund_units(conn, order_id)
                        old_cumulative = _cumulative_refund_cents(
                            order, effective_units
                        )
                        new_effective = effective_units - int(target_row["units"])
                        new_cumulative = _cumulative_refund_cents(
                            order, new_effective
                        )
                        status = "reversed"
                        cents = new_cumulative - old_cumulative

                conn.execute(
                    """
                    INSERT INTO entries (
                        pos, event, order_id, units, status, cents
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (next_pos, event_id, order_id, entry_units, status, cents),
                )
                if status == "reversed":
                    conn.execute(
                        "INSERT INTO reversals (target_event, reversal_event) "
                        "VALUES (?, ?)",
                        (target, event_id),
                    )
                seen.add(event_id)
                next_pos += 1

            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()

    _write_live_outputs()


def _write_live_outputs() -> None:
    _LIVE_DIR.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(_BOOK_DB)
    conn.row_factory = sqlite3.Row
    try:
        entries = conn.execute(
            "SELECT pos, event, order_id, units, status, cents "
            "FROM entries ORDER BY pos"
        ).fetchall()
    finally:
        conn.close()

    with (_LIVE_DIR / "ledger.csv").open(
        "w", encoding="utf-8", newline=""
    ) as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(_LEDGER_HEADER)
        for row in entries:
            writer.writerow(
                [
                    row["pos"],
                    row["event"],
                    row["order_id"],
                    row["units"],
                    row["status"],
                    row["cents"],
                ]
            )

    balances = _compute_balances()
    (_LIVE_DIR / "balances.json").write_text(
        json.dumps(balances, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[1] == "balances":
        balances = _compute_balances()
        print(json.dumps(balances, ensure_ascii=False, sort_keys=True))
        return 0

    if len(argv) == 3 and argv[1] == "apply":
        try:
            _apply_batch(Path(argv[2]))
        except Exception as exc:
            print(f"apply failed: {exc}", file=sys.stderr)
            return 1
        return 0

    print(
        "usage: python settlement.py balances | apply <batch.json>",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
