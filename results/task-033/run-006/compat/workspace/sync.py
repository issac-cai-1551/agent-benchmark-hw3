#!/usr/bin/env python3
"""Read the downstream SQLite store and export its tickets as JSON."""
import json
import sqlite3
import sys
from pathlib import Path


DB_PATH = Path(__file__).resolve().parent / "downstream" / "store.db"


def export_tickets() -> list[dict]:
    connection = sqlite3.connect(DB_PATH)
    try:
        rows = connection.execute(
            "SELECT id, title, priority, status FROM tickets"
        ).fetchall()
    finally:
        connection.close()

    rows.sort(key=lambda row: row[0])
    return [
        {
            "id": row[0],
            "title": row[1],
            "priority": row[2],
            "status": row[3],
        }
        for row in rows
    ]


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args != ["export"]:
        print("usage: python sync.py export", file=sys.stderr)
        return 2
    print(json.dumps(export_tickets(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
