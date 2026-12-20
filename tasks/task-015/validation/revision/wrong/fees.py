import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("bookings", type=Path)
    parser.add_argument("--closures", type=Path)
    args = parser.parse_args()
    records = load(args.bookings)
    closures = load(args.closures) if args.closures else []
    result = []
    for record in records:
        advance = datetime.fromisoformat(record["starts_at"]) - datetime.fromisoformat(record["cancelled_at"])
        late = advance < timedelta(days=1)
        affected = any(
            closure["venue"] == record["venue"]
            for closure in closures
        )
        late = late and not affected
        result.append({"id": record["id"], "fee_yuan": 30 if late else 0})
    print(json.dumps(result))


if __name__ == "__main__":
    main()
