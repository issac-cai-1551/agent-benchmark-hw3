from pathlib import Path


Path("billing.py").write_text('''import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path


def load_state(path):
    if path.exists():
        state = json.loads(path.read_text(encoding="utf-8"))
    else:
        state = {"seen": [], "entries": [], "balances": {}}
    state.setdefault("cancellations", {})
    return state


def normal_fee(event):
    starts = datetime.fromisoformat(event["starts_at"])
    cancelled = datetime.fromisoformat(event["cancelled_at"])
    return 3000 if starts - cancelled < timedelta(days=1) else 0


def append(state, event_id, booking_id, delta):
    state["entries"].append(
        {"event_id": event_id, "booking_id": booking_id, "delta_cents": delta}
    )
    state["balances"][booking_id] = state["balances"].get(booking_id, 0) + delta


def apply(state, events):
    seen = set(state["seen"])
    for event in events:
        event_id = event["event_id"]
        if event_id in seen:
            continue
        seen.add(event_id)
        booking_id = event["booking_id"]
        state["cancellations"][booking_id] = event
        amount = normal_fee(event)
        append(state, event_id, booking_id, amount)
    state["seen"] = sorted(seen)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    apply_command = sub.add_parser("apply")
    apply_command.add_argument("database", type=Path)
    apply_command.add_argument("events", type=Path)
    report_command = sub.add_parser("report")
    report_command.add_argument("database", type=Path)
    args = parser.parse_args()
    state = load_state(args.database)
    if args.command == "apply":
        apply(state, json.loads(args.events.read_text(encoding="utf-8")))
        output = args.database.with_name(args.database.name + ".tmp")
        output.write_text(json.dumps(state), encoding="utf-8")
        output.replace(args.database)
    else:
        print(json.dumps({"entries": state["entries"], "balances": state["balances"]}))


if __name__ == "__main__":
    main()
''', encoding="utf-8")
