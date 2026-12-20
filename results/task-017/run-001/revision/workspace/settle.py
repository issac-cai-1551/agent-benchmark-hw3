import argparse
import json
from datetime import date, timedelta
from pathlib import Path


FRIDAY = 4


def next_friday(posted_on: date) -> date:
    days_until_friday = (FRIDAY - posted_on.weekday()) % 7
    return posted_on + timedelta(days=days_until_friday)


def load_calendar(path: Path) -> tuple[dict[str, str], dict[tuple[date, str], tuple[date, set[str]]]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    merchant_regions = {
        merchant["id"]: merchant["region"]
        for merchant in data["merchants"]
    }
    advances = {
        (date.fromisoformat(advance["regular_on"]), advance["region"]): (
            date.fromisoformat(advance["advance_on"]),
            set(advance["merchant_ids"]),
        )
        for advance in data["advances"]
    }
    return merchant_regions, advances


def settlement_date(
    transaction: dict,
    merchant_regions: dict[str, str],
    advances: dict[tuple[date, str], tuple[date, set[str]]],
) -> date:
    posted_on = date.fromisoformat(transaction["posted_on"])
    regular_on = next_friday(posted_on)

    merchant_id = transaction["merchant_id"]
    region = merchant_regions.get(merchant_id)
    if region is None:
        return regular_on

    advance = advances.get((regular_on, region))
    if advance is None:
        return regular_on

    advance_on, merchant_ids = advance
    if merchant_id in merchant_ids and posted_on <= advance_on:
        return advance_on

    return regular_on


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("transactions", type=Path)
    parser.add_argument("--calendar", type=Path)
    args = parser.parse_args()

    transactions = json.loads(args.transactions.read_text(encoding="utf-8"))
    if args.calendar is None:
        merchant_regions = {}
        advances = {}
    else:
        merchant_regions, advances = load_calendar(args.calendar)

    schedule = [
        {
            "id": transaction["id"],
            "settlement_on": settlement_date(
                transaction, merchant_regions, advances
            ).isoformat(),
        }
        for transaction in transactions
    ]

    print(json.dumps(schedule, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
