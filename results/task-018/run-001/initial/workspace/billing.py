import argparse
import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path


LATE_CANCELLATION_FEE_CENTS = 3000
FREE_CANCELLATION_NOTICE = timedelta(hours=24)
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def empty_state() -> dict:
    return {"events": [], "entries": [], "balances": {}}


def load_state(path: Path) -> dict:
    """Load persisted state, treating a missing or empty file as empty state."""
    if not path.exists():
        return empty_state()

    with path.open("r", encoding="utf-8") as state_file:
        content = state_file.read()

    if not content.strip():
        return empty_state()

    state = json.loads(content)
    if not isinstance(state, dict):
        raise ValueError("state file must contain a JSON object")

    # These defaults also make the report command tolerant of a hand-created
    # minimal state file.
    state.setdefault("events", [])
    state.setdefault("entries", [])
    state.setdefault("balances", {})
    return state


def save_state(path: Path, state: dict) -> None:
    """Atomically write state as UTF-8 JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)

    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as state_file:
            json.dump(state, state_file, ensure_ascii=False, indent=2)
            state_file.write("\n")
        os.replace(temporary_name, path)
    except BaseException:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


def parse_utc_timestamp(value: str) -> datetime:
    return datetime.strptime(value, TIMESTAMP_FORMAT).replace(tzinfo=timezone.utc)


def cancellation_fee_cents(event: dict) -> int:
    starts_at = parse_utc_timestamp(event["starts_at"])
    cancelled_at = parse_utc_timestamp(event["cancelled_at"])

    if starts_at - cancelled_at < FREE_CANCELLATION_NOTICE:
        return LATE_CANCELLATION_FEE_CENTS
    return 0


def apply_events(state_path: Path, events_path: Path) -> None:
    state_existed = state_path.exists()
    state = load_state(state_path)

    with events_path.open("r", encoding="utf-8") as events_file:
        events = json.load(events_file)

    if not isinstance(events, list):
        raise ValueError("events file must contain a JSON array")

    seen_event_ids = {
        event["event_id"]
        for event in state["events"]
        if isinstance(event, dict) and "event_id" in event
    }

    changed = False
    for event in events:
        if not isinstance(event, dict) or event.get("type") != "cancel":
            continue

        event_id = event["event_id"]
        if event_id in seen_event_ids:
            continue

        booking_id = event["booking_id"]
        delta_cents = cancellation_fee_cents(event)

        # Keep every original field from the cancellation event for auditing.
        state["events"].append(event)
        state["entries"].append(
            {
                "event_id": event_id,
                "booking_id": booking_id,
                "delta_cents": delta_cents,
            }
        )
        state["balances"][booking_id] = (
            state["balances"].get(booking_id, 0) + delta_cents
        )
        seen_event_ids.add(event_id)
        changed = True

    # The first apply creates the state file, but a batch containing only
    # duplicate events must not change (or rewrite) existing state.
    if changed or not state_existed:
        save_state(state_path, state)


def print_report(state_path: Path) -> None:
    state = load_state(state_path)
    report = {
        "entries": state["entries"],
        "balances": state["balances"],
    }
    print(json.dumps(report, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    apply = commands.add_parser("apply")
    apply.add_argument("database", type=Path)
    apply.add_argument("events", type=Path)
    report = commands.add_parser("report")
    report.add_argument("database", type=Path)
    args = parser.parse_args()

    if args.command == "apply":
        apply_events(args.database, args.events)
    elif args.command == "report":
        print_report(args.database)


if __name__ == "__main__":
    main()
