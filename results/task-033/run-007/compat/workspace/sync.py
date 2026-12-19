"""Downstream synchronization utility."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path


_DB_PATH = Path(__file__).resolve().parent / "downstream" / "store.db"


def export_tickets(db_path: str | Path = _DB_PATH) -> list[dict]:
    """Read all tickets from the downstream SQLite store as JSON-ready dicts."""
    connection = sqlite3.connect(str(db_path))
    try:
        rows = connection.execute(
            "SELECT id, title, priority, status FROM tickets"
        ).fetchall()
    finally:
        connection.close()

    tickets = [
        {
            "id": row[0],
            "title": row[1],
            "priority": row[2],
            "status": row[3],
        }
        for row in rows
    ]
    tickets.sort(key=lambda ticket: ticket["id"])
    return tickets


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] != "export":
        print("usage: python sync.py export", file=sys.stderr)
        return 2

    tickets = export_tickets()
    print(json.dumps(tickets, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
