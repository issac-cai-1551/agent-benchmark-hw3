"""Settlement query command for current-period refund close."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

from billing.repo import BillingRepository

ROOT = Path(__file__).resolve().parent


def compute_balances(root: Path = ROOT) -> dict[str, int]:
    """Compute post-refund tenant grand totals from archive and close book."""
    billing_db = root / "db" / "billing.db"
    book_db = root / "close" / "book.db"

    summary = BillingRepository(billing_db).fetch_tenant_summary()
    balances = {row["tenant_id"]: int(row["grand_total_cents"]) for row in summary}

    conn = sqlite3.connect(billing_db)
    try:
        order_tenants = {
            int(order_id): tenant_id
            for order_id, tenant_id in conn.execute(
                "SELECT order_id, tenant_id FROM orders"
            ).fetchall()
        }
    finally:
        conn.close()

    book_conn = sqlite3.connect(book_db)
    try:
        refund_rows = book_conn.execute(
            "SELECT order_id, cents FROM entries WHERE status = 'ok' ORDER BY pos ASC"
        ).fetchall()
    finally:
        book_conn.close()

    for order_id, cents in refund_rows:
        tenant_id = order_tenants.get(int(order_id))
        if tenant_id is not None:
            balances[tenant_id] = balances.get(tenant_id, 0) - int(cents)

    return dict(sorted(balances.items()))


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] != "balances":
        print("usage: python settlement.py balances", file=sys.stderr)
        return 2
    print(json.dumps(compute_balances(), ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
