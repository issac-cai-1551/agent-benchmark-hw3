"""Downstream synchronization utility."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path


_ROOT = Path(__file__).resolve().parent
_DB_PATH = _ROOT / "downstream" / "store.db"
_CHECKPOINT_PATH = _ROOT / "downstream" / "checkpoint.json"
_REPORT_PATH = _ROOT / "downstream" / "report.json"
_DEFAULT_CHANGES_PATH = _ROOT / "incoming" / "changes.json"

_TICKET_FIELDS = ("id", "title", "priority", "status")
_PENDING_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS sync_pending ("
    "seq INTEGER PRIMARY KEY, "
    "payload TEXT NOT NULL)"
)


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


def _is_positive_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _normalize_events(data) -> list[tuple[int, dict]]:
    """Validate and normalize a parsed change stream into (seq, ticket) pairs."""
    if isinstance(data, dict) and "changes" in data:
        data = data["changes"]
    if not isinstance(data, list):
        raise ValueError("change stream must be a JSON array")

    # A stream containing exactly one bare [seq, ticket] pair.
    if (
        len(data) == 2
        and _is_positive_int(data[0])
        and isinstance(data[1], dict)
    ):
        data = [data]

    events: list[tuple[int, dict]] = []
    for item in data:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            raise ValueError("each change must be [seq, ticket]")
        seq, ticket = item
        if not _is_positive_int(seq):
            raise ValueError("change seq must be a positive integer")
        if not isinstance(ticket, dict):
            raise ValueError("ticket must be an object")
        missing = [field for field in _TICKET_FIELDS if field not in ticket]
        if missing:
            raise ValueError(f"ticket missing fields: {', '.join(missing)}")
        events.append((seq, ticket))
    return events


def _parse_changes_text(text: str) -> list[tuple[int, dict]]:
    """Parse either one JSON array or newline-delimited JSON change pairs."""
    stripped = text.strip()
    if not stripped:
        return []
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        parsed = []
        for line in stripped.splitlines():
            line = line.strip()
            if line:
                parsed.append(json.loads(line))
    return _normalize_events(parsed)


def _load_checkpoint(checkpoint_path: str | Path) -> int:
    path = Path(checkpoint_path)
    if not path.exists():
        return 0
    data = json.loads(path.read_text("utf-8"))
    seq = data.get("seq", 0) if isinstance(data, dict) else None
    if isinstance(seq, bool) or not isinstance(seq, int) or seq < 0:
        raise ValueError("checkpoint seq must be a non-negative integer")
    return seq


def _write_checkpoint(checkpoint_path: str | Path, seq: int) -> None:
    Path(checkpoint_path).write_text(
        json.dumps({"seq": seq}) + "\n", encoding="utf-8"
    )


def _write_report(report_path: str | Path, tickets: list[dict]) -> None:
    Path(report_path).write_text(
        json.dumps(tickets, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def apply_changes(
    changes,
    db_path: str | Path = _DB_PATH,
    checkpoint_path: str | Path = _CHECKPOINT_PATH,
    report_path: str | Path = _REPORT_PATH,
) -> int:
    """Apply a change stream, persisting out-of-order events until gaps close."""
    if isinstance(changes, (str, Path)):
        path = Path(changes)
        text = path.read_text("utf-8") if path.exists() else str(changes)
        events = _parse_changes_text(text)
    else:
        events = _normalize_events(changes)

    checkpoint = _load_checkpoint(checkpoint_path)

    connection = sqlite3.connect(str(db_path))
    try:
        with connection:
            # Auxiliary table only; original notifications and audit objects
            # are never dropped, recreated, or rewritten.
            connection.execute(_PENDING_SCHEMA)

            # Persist every not-yet-confirmed event, including events beyond a
            # gap, so later processes can complete the sequence.
            for seq, ticket in events:
                if seq <= checkpoint:
                    continue
                payload = json.dumps(ticket, ensure_ascii=False, sort_keys=True)
                connection.execute(
                    "INSERT INTO sync_pending (seq, payload) VALUES (?, ?) "
                    "ON CONFLICT(seq) DO NOTHING",
                    (seq, payload),
                )

            next_seq = checkpoint + 1
            while True:
                row = connection.execute(
                    "SELECT payload FROM sync_pending WHERE seq = ?",
                    (next_seq,),
                ).fetchone()
                if row is None:
                    break

                ticket = json.loads(row[0])
                already_notified = connection.execute(
                    "SELECT 1 FROM notifications WHERE seq = ?",
                    (next_seq,),
                ).fetchone()

                if already_notified is None:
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
                    # Append exactly one notification for this newly effective
                    # sequence. Existing rows are never modified.
                    connection.execute(
                        "INSERT INTO notifications (seq, ticket_id) VALUES (?, ?)",
                        (next_seq, ticket["id"]),
                    )

                connection.execute(
                    "DELETE FROM sync_pending WHERE seq = ?", (next_seq,)
                )
                checkpoint = next_seq
                next_seq += 1
    finally:
        connection.close()

    _write_checkpoint(checkpoint_path, checkpoint)
    tickets = export_tickets(db_path)
    _write_report(report_path, tickets)
    return 0


def _read_change_text(argv: list[str]) -> str:
    if len(argv) >= 3:
        argument = argv[2]
        if argument == "-":
            return sys.stdin.read()
        path = Path(argument)
        if path.exists():
            return path.read_text("utf-8")
        if argument.lstrip().startswith(("[", "{")):
            return argument
        raise FileNotFoundError(argument)

    if not sys.stdin.isatty():
        piped = sys.stdin.read()
        if piped.strip():
            return piped

    return _DEFAULT_CHANGES_PATH.read_text("utf-8")


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: python sync.py export|apply [changes.json]", file=sys.stderr)
        return 2

    if argv[1] == "export":
        tickets = export_tickets()
        print(json.dumps(tickets, ensure_ascii=False))
        return 0

    if argv[1] == "apply":
        try:
            text = _read_change_text(argv)
            events = _parse_changes_text(text)
            return apply_changes(events)
        except Exception as exc:
            print(f"apply failed: {exc}", file=sys.stderr)
            return 2

    print("usage: python sync.py export|apply [changes.json]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
