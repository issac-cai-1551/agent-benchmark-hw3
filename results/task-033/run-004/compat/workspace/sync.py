#!/usr/bin/env python3
"""Downstream sync command-line utility."""
import json
import sqlite3
import sys
from pathlib import Path


_ROOT = Path(__file__).resolve().parent
_DB_PATH = _ROOT / "downstream" / "store.db"


def export_tickets(db_path: str | Path = _DB_PATH) -> list[dict]:
    """Read the complete ticket table and return it sorted lexicographically."""
    connection = sqlite3.connect(str(db_path))
    try:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            "SELECT id, title, priority, status FROM tickets"
        ).fetchall()
    finally:
        connection.close()

    tickets = [
        {
            "id": row["id"],
            "title": row["title"],
            "priority": row["priority"],
            "status": row["status"],
        }
        for row in rows
    ]
    tickets.sort(key=lambda ticket: ticket["id"])
    return tickets


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args != ["export"]:
        print("usage: python sync.py export", file=sys.stderr)
        return 2
    print(json.dumps(export_tickets(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
