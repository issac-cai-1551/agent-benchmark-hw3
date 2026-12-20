import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path


def cancellation_fee(record, closures_by_venue):
    if closures_by_venue:
        booking_start = datetime.fromisoformat(record["starts_at"])
        booking_end = datetime.fromisoformat(record["ends_at"])
        for closure_start, closure_end in closures_by_venue.get(record["venue"], ()):
            if booking_start < closure_end and closure_start < booking_end:
                return 0

    starts_at = datetime.fromisoformat(record["starts_at"])
    cancelled_at = datetime.fromisoformat(record["cancelled_at"])
    return 30 if starts_at - cancelled_at < timedelta(hours=24) else 0


def load_closures(path):
    if path is None:
        return {}

    closures = json.loads(path.read_text(encoding="utf-8"))
    by_venue = {}
    for closure in closures:
        by_venue.setdefault(closure["venue"], []).append(
            (
                datetime.fromisoformat(closure["starts_at"]),
                datetime.fromisoformat(closure["ends_at"]),
            )
        )
    return by_venue


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("bookings", type=Path)
    parser.add_argument("--closures", type=Path)
    args = parser.parse_args()

    records = json.loads(args.bookings.read_text(encoding="utf-8"))
    closures_by_venue = load_closures(args.closures)
    fees = [
        {
            "id": record["id"],
            "fee_yuan": cancellation_fee(record, closures_by_venue),
        }
        for record in records
    ]
    print(json.dumps(fees, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
