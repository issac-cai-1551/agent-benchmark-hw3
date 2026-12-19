#!/usr/bin/env python3
"""Downstream sync command-line utility."""
import json
import sqlite3
import sys
from pathlib import Path


_ROOT = Path(__file__).resolve().parent
_DB_PATH = _ROOT / "downstream" / "store.db"
_CHECKPOINT_PATH = _ROOT / "downstream" / "checkpoint.json"
_REPORT_PATH = _ROOT / "downstream" / "report.json"


def export_tickets(db_path: str | Path | None = None) -> list[dict]:
    """Read the complete ticket table and return it sorted lexicographically."""
    path = _DB_PATH if db_path is None else Path(db_path)
    connection = sqlite3.connect(str(path))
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


def _write_json_atomic(path: Path, value) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def _read_checkpoint(checkpoint_path: Path) -> int:
    data = json.loads(checkpoint_path.read_text("utf-8"))
    seq = data.get("seq") if isinstance(data, dict) else None
    if isinstance(seq, bool) or not isinstance(seq, int) or seq < 0:
        raise ValueError("checkpoint must contain a non-negative integer 'seq'")
    return seq


def _is_change_seq(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def parse_change_stream(text: str) -> list[tuple[int, dict]]:
    """Parse a JSON array of [seq, ticket] pairs (or NDJSON of such pairs)."""
    stripped = text.strip()
    if not stripped:
        return []

    try:
        raw = json.loads(stripped)
    except json.JSONDecodeError:
        # Also accept newline-delimited JSON pairs.
        raw = []
        for line_number, line in enumerate(stripped.splitlines(), start=1):
            line = line.strip()
            if not line:
                continue
            try:
                raw.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSON on line {line_number}") from exc

    if isinstance(raw, dict) and "changes" in raw:
        raw = raw["changes"]

    if isinstance(raw, list):
        # A file may contain a single pair [seq, ticket] or a list of pairs.
        if (
            len(raw) == 2
            and _is_change_seq(raw[0])
            and isinstance(raw[1], dict)
        ):
            raw_events = [raw]
        else:
            raw_events = raw
    else:
        raise ValueError("change stream must be a JSON array")

    events: list[tuple[int, dict]] = []
    for event in raw_events:
        if isinstance(event, list) and len(event) == 2:
            seq, ticket = event
        elif isinstance(event, dict) and "seq" in event and "ticket" in event:
            seq, ticket = event["seq"], event["ticket"]
        else:
            raise ValueError("each change must be [seq, ticket]")
        if not _is_change_seq(seq):
            raise ValueError("change seq must be a positive integer")
        if not isinstance(ticket, dict):
            raise ValueError("ticket must be an object")
        for field in ("id", "title", "priority", "status"):
            if field not in ticket:
                raise ValueError(f"ticket is missing required field {field!r}")
        events.append((seq, ticket))
    return events


def apply_changes(
    events: list[tuple[int, dict]],
    db_path: str | Path | None = None,
    checkpoint_path: str | Path | None = None,
    report_path: str | Path | None = None,
) -> int:
    """Persist a batch and apply all newly contiguous changes in seq order.

    Existing notifications are never modified or rebuilt. Their seq values are
    the idempotency markers for already-sent external side effects. Changes
    after a gap stay in an auxiliary inbox until the gap is filled.
    """
    db_file = _DB_PATH if db_path is None else Path(db_path)
    checkpoint_file = (
        _CHECKPOINT_PATH if checkpoint_path is None else Path(checkpoint_path)
    )
    report_file = _REPORT_PATH if report_path is None else Path(report_path)

    checkpoint = _read_checkpoint(checkpoint_file)
    connection = sqlite3.connect(str(db_file), isolation_level=None)
    try:
        connection.execute("BEGIN IMMEDIATE")
        try:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS change_inbox (
                    seq INTEGER PRIMARY KEY,
                    payload TEXT NOT NULL
                )
                """
            )

            # Persist received changes beyond the confirmed prefix; duplicates
            # are ignored because a seq always carries identical content.
            for seq, ticket in events:
                if seq <= checkpoint:
                    continue
                payload = json.dumps(
                    ticket,
                    ensure_ascii=False,
                    separators=(",", ":"),
                    sort_keys=True,
                )
                connection.execute(
                    "INSERT OR IGNORE INTO change_inbox (seq, payload) VALUES (?, ?)",
                    (seq, payload),
                )

            notification_seqs = {
                row[0]
                for row in connection.execute("SELECT seq FROM notifications")
            }

            next_seq = checkpoint + 1
            while True:
                row = connection.execute(
                    "SELECT payload FROM change_inbox WHERE seq = ?",
                    (next_seq,),
                ).fetchone()
                if row is None:
                    break

                ticket = json.loads(row[0])
                if next_seq not in notification_seqs:
                    # A new effective change: overwrite with the complete
                    # object and append exactly one notification in seq order.
                    connection.execute(
                        """
                        INSERT INTO tickets (id, title, priority, status)
                        VALUES (?, ?, ?, ?)
                        ON CONFLICT(id) DO UPDATE SET
                            title = excluded.title,
                            priority = excluded.priority,
                            status = excluded.status
                        """,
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
                    notification_seqs.add(next_seq)
                # Otherwise this seq was already written before confirmation
                # was lost; advance the checkpoint without re-sending it.

                next_seq += 1

            new_checkpoint = next_seq - 1
            connection.execute("COMMIT")
        except Exception:
            connection.execute("ROLLBACK")
            raise
    finally:
        connection.close()

    _write_json_atomic(checkpoint_file, {"seq": new_checkpoint})
    _write_json_atomic(report_file, export_tickets(db_file))
    return new_checkpoint


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args == ["export"]:
        print(json.dumps(export_tickets(), ensure_ascii=False))
        return 0

    if args and args[0] == "apply":
        rest = args[1:]
        if len(rest) == 1:
            source = rest[0]
        elif len(rest) == 2 and rest[0] in ("--file", "--input", "-f"):
            source = rest[1]
        elif not rest:
            source = "-"
        else:
            print(
                "usage: python sync.py apply <changes.json>",
                file=sys.stderr,
            )
            return 2

        try:
            if source == "-":
                text = sys.stdin.read()
            else:
                text = Path(source).read_text("utf-8")
            events = parse_change_stream(text)
            apply_changes(events)
        except (OSError, ValueError) as exc:
            print(f"apply failed: {exc}", file=sys.stderr)
            return 1
        return 0

    print(
        "usage: python sync.py export | python sync.py apply <changes.json>",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
