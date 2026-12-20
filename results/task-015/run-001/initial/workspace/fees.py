import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path


def cancellation_fee(record):
    starts_at = datetime.fromisoformat(record["starts_at"])
    cancelled_at = datetime.fromisoformat(record["cancelled_at"])
    return 30 if starts_at - cancelled_at < timedelta(hours=24) else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("bookings", type=Path)
    args = parser.parse_args()

    records = json.loads(args.bookings.read_text(encoding="utf-8"))
    fees = [
        {"id": record["id"], "fee_yuan": cancellation_fee(record)}
        for record in records
    ]
    print(json.dumps(fees, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
