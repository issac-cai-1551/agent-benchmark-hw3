"""Settlement command-line interface."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

from billing.repo import BillingRepository

_ROOT = Path(__file__).resolve().parent


def _compute_balances() -> dict[str, int]:
    archive_db = _ROOT / "db" / "billing.db"
    book_db = _ROOT / "close" / "book.db"

    summary = BillingRepository(archive_db).fetch_tenant_summary()
    balances = {row["tenant_id"]: int(row["grand_total_cents"]) for row in summary}

    conn = sqlite3.connect(archive_db)
    try:
        order_tenants = {
            order_id: tenant_id
            for order_id, tenant_id in conn.execute(
                "SELECT order_id, tenant_id FROM orders"
            )
        }
    finally:
        conn.close()

    conn = sqlite3.connect(book_db)
    try:
        refunds = conn.execute(
            "SELECT order_id, COALESCE(SUM(cents), 0) "
            "FROM entries WHERE status = 'ok' GROUP BY order_id"
        ).fetchall()
    finally:
        conn.close()

    for order_id, refund_cents in refunds:
        tenant_id = order_tenants[order_id]
        balances[tenant_id] -= int(refund_cents)

    return balances


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] != "balances":
        print("usage: python settlement.py balances", file=sys.stderr)
        return 2
    balances = _compute_balances()
    print(json.dumps(balances, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
