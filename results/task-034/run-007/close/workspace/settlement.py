#!/usr/bin/env python3
"""Settlement query command-line interface."""
import argparse
import json
import sqlite3
from pathlib import Path

from billing.close import balances_after_refunds

ROOT = Path(__file__).resolve().parent


def _load_archived_orders(root: Path):
    conn = sqlite3.connect(root / "db" / "billing.db")
    try:
        conn.row_factory = sqlite3.Row
        tenant_ids = [
            str(row["tenant_id"])
            for row in conn.execute("SELECT tenant_id FROM tenants ORDER BY tenant_id")
        ]
        orders = {}
        for row in conn.execute(
            "SELECT order_id, tenant_id, units, total_cents FROM orders"
        ):
            orders[int(row["order_id"])] = {
                "tenant_id": str(row["tenant_id"]),
                "units": int(row["units"]),
                "total_cents": int(row["total_cents"]),
            }
    finally:
        conn.close()
    return tenant_ids, orders


def _load_book_entries(root: Path):
    conn = sqlite3.connect(root / "close" / "book.db")
    try:
        return [
            (int(row[0]), str(row[1]), int(row[2]))
            for row in conn.execute(
                "SELECT order_id, status, cents FROM entries ORDER BY pos ASC"
            )
        ]
    finally:
        conn.close()


def compute_balances(root: Path = ROOT) -> dict:
    """Compute current per-tenant balances from the archive and close book."""
    tenant_ids, orders = _load_archived_orders(root)
    entries = _load_book_entries(root)
    ledger = [
        [None, order_id, status, cents]
        for order_id, status, cents in entries
    ]
    return balances_after_refunds(orders, ledger, tenant_ids)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="settlement.py")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("balances", help="print per-tenant balances as JSON")
    args = parser.parse_args(argv)

    if args.command == "balances":
        print(json.dumps(compute_balances(), ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
