import argparse
import json
from datetime import date, timedelta
from pathlib import Path


FRIDAY = 4


def next_friday(posted_on: date) -> date:
    days_until_friday = (FRIDAY - posted_on.weekday()) % 7
    return posted_on + timedelta(days=days_until_friday)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("transactions", type=Path)
    args = parser.parse_args()

    transactions = json.loads(args.transactions.read_text(encoding="utf-8"))
    schedule = [
        {
            "id": transaction["id"],
            "settlement_on": next_friday(
                date.fromisoformat(transaction["posted_on"])
            ).isoformat(),
        }
        for transaction in transactions
    ]

    print(json.dumps(schedule, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
