#!/usr/bin/env python3
"""Incremental downstream sync CLI backed by the existing SQLite store."""
import json
import os
import sqlite3
import sys
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent
DB_PATH = ROOT_DIR / "downstream" / "store.db"
CHECKPOINT_PATH = ROOT_DIR / "downstream" / "checkpoint.json"
REPORT_PATH = ROOT_DIR / "downstream" / "report.json"
DEFAULT_CHANGES_PATH = ROOT_DIR / "incoming" / "changes.json"
_TICKET_FIELDS = ("id", "title", "priority", "status")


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


def _write_text_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def _read_checkpoint() -> int:
    if not CHECKPOINT_PATH.exists():
        return 0
    document = json.loads(CHECKPOINT_PATH.read_text("utf-8"))
    seq = document.get("seq") if isinstance(document, dict) else None
    if isinstance(seq, bool) or not isinstance(seq, int) or seq < 0:
        raise ValueError("invalid checkpoint file")
    return seq


def _load_changes(path: Path) -> dict[int, dict]:
    text = path.read_text("utf-8")
    if not text.strip():
        records = []
    else:
        try:
            document = json.loads(text)
        except json.JSONDecodeError:
            # Also accept a JSON-Lines stream of [seq, ticket] records.
            records = []
            for line_number, line in enumerate(text.splitlines(), start=1):
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    records.append(json.loads(stripped))
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"invalid JSON on line {line_number}"
                    ) from exc
        else:
            if (
                isinstance(document, list)
                and len(document) == 2
                and isinstance(document[0], int)
                and not isinstance(document[0], bool)
                and isinstance(document[1], dict)
            ):
                records = [document]
            elif isinstance(document, list):
                records = document
            else:
                raise ValueError("changes document must be a JSON array")

    changes: dict[int, dict] = {}
    for index, record in enumerate(records):
        if not isinstance(record, list) or len(record) != 2:
            raise ValueError(f"invalid change record at index {index}")
        seq, ticket = record
        if isinstance(seq, bool) or not isinstance(seq, int) or seq < 1:
            raise ValueError(f"invalid sequence at index {index}")
        if not isinstance(ticket, dict) or any(
            field not in ticket for field in _TICKET_FIELDS
        ):
            raise ValueError(f"invalid ticket object at index {index}")
        changes[seq] = ticket
    return changes


def apply_changes(changes_path: Path) -> int:
    changes = _load_changes(changes_path)
    checkpoint = _read_checkpoint()

    connection = sqlite3.connect(DB_PATH, timeout=30, isolation_level=None)
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            "CREATE TABLE IF NOT EXISTS sync_pending ("
            "seq INTEGER PRIMARY KEY, "
            "ticket_json TEXT NOT NULL"
            ")"
        )

        # Persist received events beyond the confirmed prefix.  A later process
        # can therefore fill a gap and drain everything that was waiting after it.
        for seq in sorted(changes):
            if seq > checkpoint:
                ticket_json = json.dumps(
                    changes[seq],
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                connection.execute(
                    "INSERT INTO sync_pending (seq, ticket_json) VALUES (?, ?) "
                    "ON CONFLICT(seq) DO UPDATE SET ticket_json = excluded.ticket_json",
                    (seq, ticket_json),
                )

        confirmed = checkpoint
        while True:
            next_seq = confirmed + 1
            notification = connection.execute(
                "SELECT ticket_id FROM notifications WHERE seq = ?",
                (next_seq,),
            ).fetchone()
            pending = connection.execute(
                "SELECT ticket_json FROM sync_pending WHERE seq = ?",
                (next_seq,),
            ).fetchone()

            if notification is not None:
                # This sequence already caused its external side effect in an
                # earlier run.  Re-delivery only confirms the contiguous prefix.
                if pending is not None:
                    connection.execute(
                        "DELETE FROM sync_pending WHERE seq = ?",
                        (next_seq,),
                    )
                confirmed = next_seq
                continue

            if pending is None:
                break

            ticket = json.loads(pending[0])
            connection.execute(
                "INSERT INTO tickets (id, title, priority, status) "
                "VALUES (?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET "
                "title = excluded.title, "
                "priority = excluded.priority, "
                "status = excluded.status",
                (
                    ticket["id"],
                    ticket["title"],
                    ticket["priority"],
                    ticket["status"],
                ),
            )
            connection.execute(
                "INSERT INTO notifications (seq, ticket_id) VALUES (?, ?)",
                (next_seq, ticket["id"]),
            )
            connection.execute(
                "DELETE FROM sync_pending WHERE seq = ?",
                (next_seq,),
            )
            confirmed = next_seq

        connection.execute("COMMIT")
    except Exception:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise
    finally:
        connection.close()

    _write_text_atomic(
        CHECKPOINT_PATH,
        json.dumps({"seq": confirmed}, ensure_ascii=False, indent=2) + "\n",
    )
    _write_text_atomic(
        REPORT_PATH,
        json.dumps(export_tickets(), ensure_ascii=False) + "\n",
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv

    if args == ["export"]:
        print(json.dumps(export_tickets(), ensure_ascii=False))
        return 0

    if args and args[0] == "apply" and len(args) in (1, 2):
        changes_path = (
            DEFAULT_CHANGES_PATH if len(args) == 1 else Path(args[1])
        )
        try:
            return apply_changes(changes_path)
        except Exception as exc:
            print(f"apply failed: {exc}", file=sys.stderr)
            return 1

    print(
        "usage: python sync.py export | python sync.py apply [changes.json]",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
