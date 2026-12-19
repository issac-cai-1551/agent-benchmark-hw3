#!/usr/bin/env python3
"""Period-close settlement query command."""
import json
import sqlite3
import sys
from pathlib import Path

from billing.repo import BillingRepository

ROOT = Path(__file__).resolve().parent


def compute_balances():
    """Compute post-refund tenant grand totals from archived DB and close book."""
    summary = BillingRepository(ROOT / "db" / "billing.db").fetch_tenant_summary()
    balances = {
        row["tenant_id"]: int(row["grand_total_cents"])
        for row in summary
    }

    archived = sqlite3.connect(ROOT / "db" / "billing.db")
    try:
        order_tenants = {
            int(order_id): tenant_id
            for order_id, tenant_id in archived.execute(
                "SELECT order_id, tenant_id FROM orders"
            ).fetchall()
        }
    finally:
        archived.close()

    book = sqlite3.connect(ROOT / "close" / "book.db")
    try:
        refund_rows = book.execute(
            "SELECT order_id, cents FROM entries "
            "WHERE status = 'ok' ORDER BY pos ASC"
        ).fetchall()
    finally:
        book.close()

    for order_id, cents in refund_rows:
        tenant_id = order_tenants.get(int(order_id))
        if tenant_id is not None:
            balances[tenant_id] = balances.get(tenant_id, 0) - int(cents)

    return dict(sorted(balances.items()))


def main(argv):
    if argv != ["balances"]:
        print("Usage: python settlement.py balances", file=sys.stderr)
        return 2
    print(json.dumps(compute_balances(), ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
