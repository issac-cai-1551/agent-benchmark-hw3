#!/usr/bin/env python3
"""Query settled tenant balances for the current close period."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BILLING_DB = ROOT / "db" / "billing.db"
BOOK_DB = ROOT / "close" / "book.db"


def _connect_read_only(path: Path) -> sqlite3.Connection:
    uri = f"{path.resolve().as_uri()}?mode=ro"
    return sqlite3.connect(uri, uri=True)


def compute_balances() -> dict[str, int]:
    """Compute tenant grand totals after all refund entries in book.db."""
    billing = _connect_read_only(BILLING_DB)
    try:
        tenant_ids = [
            row[0]
            for row in billing.execute(
                "SELECT tenant_id FROM tenants ORDER BY tenant_id"
            )
        ]
        balances = {tenant_id: 0 for tenant_id in tenant_ids}

        # The archived grand_total_cents is paid_total + open_total.
        rows = billing.execute(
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
        ).fetchall()
        for tenant_id, grand_total_cents in rows:
            balances[tenant_id] = int(grand_total_cents)

        order_tenants = {
            int(order_id): tenant_id
            for order_id, tenant_id in billing.execute(
                "SELECT order_id, tenant_id FROM orders"
            )
        }
    finally:
        billing.close()

    book = _connect_read_only(BOOK_DB)
    try:
        refunds = book.execute(
            "SELECT order_id, SUM(cents) FROM entries GROUP BY order_id"
        ).fetchall()
    finally:
        book.close()

    for order_id, refund_cents in refunds:
        tenant_id = order_tenants.get(int(order_id))
        if tenant_id is not None:
            balances[tenant_id] -= int(refund_cents)

    return {tenant_id: balances[tenant_id] for tenant_id in sorted(balances)}


def main(argv: list[str]) -> int:
    if argv != ["balances"]:
        print("usage: python settlement.py balances", file=sys.stderr)
        return 2
    print(json.dumps(compute_balances(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
