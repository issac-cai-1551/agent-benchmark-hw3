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
    """Fee under the original cancellation-time rule, ignoring closures."""
    starts_at = parse_utc_timestamp(event["starts_at"])
    cancelled_at = parse_utc_timestamp(event["cancelled_at"])

    if starts_at - cancelled_at < FREE_CANCELLATION_NOTICE:
        return LATE_CANCELLATION_FEE_CENTS
    return 0


def is_closure(event: object) -> bool:
    return isinstance(event, dict) and event.get("type") == "closure"


def closure_window(event: dict) -> tuple:
    return (
        event["venue"],
        parse_utc_timestamp(event["starts_at"]),
        parse_utc_timestamp(event["ends_at"]),
    )


def notice_state_from_events(events: list) -> tuple:
    """Rebuild highest notice versions and currently active closure windows.

    Events are stored in delivery order.  For a notice_id the first event with
    the highest version wins; equal or lower versions never replace it.  A
    highest-version notice with active=false is retained in max_versions but
    contributes no active window.
    """
    max_versions = {}
    active_windows = {}

    for event in events:
        if not is_closure(event):
            continue

        notice_id = event["notice_id"]
        version = event["version"]
        if notice_id in max_versions and version <= max_versions[notice_id]:
            continue

        max_versions[notice_id] = version
        if event.get("active") is True:
            active_windows[notice_id] = closure_window(event)
        else:
            active_windows.pop(notice_id, None)

    return max_versions, active_windows


def cancellations_by_booking(events: list) -> dict:
    cancellations = {}
    for event in events:
        if isinstance(event, dict) and event.get("type") == "cancel":
            cancellations[event["booking_id"]] = event
    return cancellations


def is_waived_by_closure(event: dict, windows) -> bool:
    """Check for positive-duration overlap with an active closure.

    Both intervals are half-open [starts_at, ends_at).  Touching at an
    endpoint is not an overlap.
    """
    venue = event["venue"]
    booking_start = parse_utc_timestamp(event["starts_at"])
    booking_end = parse_utc_timestamp(event["ends_at"])

    for closure_venue, closure_start, closure_end in windows:
        if closure_venue != venue:
            continue
        if booking_start < closure_end and closure_start < booking_end:
            return True
    return False


def receivable_cents(event: dict, active_windows) -> int:
    """Current amount owed for a cancelled booking."""
    if is_waived_by_closure(event, active_windows):
        return 0
    return cancellation_fee_cents(event)


def recalculate_cancelled_bookings(
    state: dict,
    cancellations: dict,
    active_windows: dict,
    notice_event_id: str,
) -> None:
    """Apply a newly accepted notice version to all already-cancelled bookings."""
    windows = list(active_windows.values())

    # Python string ordering is required for corrections from one notice.
    for booking_id in sorted(cancellations):
        cancel_event = cancellations[booking_id]
        new_balance = receivable_cents(cancel_event, windows)
        current_balance = state["balances"].get(booking_id, 0)

        if new_balance == current_balance:
            continue

        state["entries"].append(
            {
                "event_id": notice_event_id,
                "booking_id": booking_id,
                "delta_cents": new_balance - current_balance,
            }
        )
        state["balances"][booking_id] = new_balance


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
    max_versions, active_windows = notice_state_from_events(state["events"])
    cancellations = cancellations_by_booking(state["events"])

    changed = False
    for event in events:
        if not isinstance(event, dict):
            continue

        event_type = event.get("type")
        if event_type not in ("cancel", "closure"):
            continue

        event_id = event["event_id"]
        if event_id in seen_event_ids:
            continue

        # Preserve the original event fields and remember the event_id.
        state["events"].append(event)
        seen_event_ids.add(event_id)
        changed = True

        if event_type == "closure":
            notice_id = event["notice_id"]
            version = event["version"]
            previous_version = max_versions.get(notice_id)
            if previous_version is not None and version <= previous_version:
                # Lower and equal versions are ignored even with a new event_id.
                continue

            max_versions[notice_id] = version
            if event.get("active") is True:
                active_windows[notice_id] = closure_window(event)
            else:
                active_windows.pop(notice_id, None)

            recalculate_cancelled_bookings(
                state, cancellations, active_windows, event_id
            )
            continue

        # New cancellation: charge under the original rule, then waive if a
        # currently active closure covers the booking's usage interval.
        booking_id = event["booking_id"]
        cancellations[booking_id] = event
        delta_cents = receivable_cents(event, active_windows.values())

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
