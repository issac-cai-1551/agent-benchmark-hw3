import argparse
import json
from datetime import date, timedelta
from pathlib import Path


FRIDAY = 4


def next_friday(posted_on: date) -> date:
    days_until_friday = (FRIDAY - posted_on.weekday()) % 7
    return posted_on + timedelta(days=days_until_friday)


def load_calendar(
    path: Path,
) -> tuple[
    dict[str, str],
    dict[tuple[date, str], tuple[date, set[str]]],
    dict[tuple[str, date], list[tuple[date, date]]],
]:
    data = json.loads(path.read_text(encoding="utf-8"))
    merchant_regions = {
        merchant["id"]: merchant["region"]
        for merchant in data.get("merchants", [])
    }
    advances = {
        (date.fromisoformat(advance["regular_on"]), advance["region"]): (
            date.fromisoformat(advance["advance_on"]),
            set(advance["merchant_ids"]),
        )
        for advance in data.get("advances", [])
    }

    suspensions: dict[tuple[str, date], list[tuple[date, date]]] = {}
    for suspension in data.get("suspensions", []):
        key = (
            suspension["merchant_id"],
            date.fromisoformat(suspension["regular_on"]),
        )
        suspensions.setdefault(key, []).append(
            (
                date.fromisoformat(suspension["posted_from"]),
                date.fromisoformat(suspension["posted_until"]),
            )
        )

    return merchant_regions, advances, suspensions


def load_paid(path: Path) -> dict[str, str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        payment["id"]: payment["settlement_on"]
        for payment in data
    }


def is_suspended(
    merchant_id: str,
    regular_on: date,
    posted_on: date,
    suspensions: dict[tuple[str, date], list[tuple[date, date]]],
) -> bool:
    for posted_from, posted_until in suspensions.get(
        (merchant_id, regular_on), []
    ):
        if posted_from <= posted_on < posted_until:
            return True
    return False


def settlement_date(
    transaction: dict,
    merchant_regions: dict[str, str],
    advances: dict[tuple[date, str], tuple[date, set[str]]],
    suspensions: dict[tuple[str, date], list[tuple[date, date]]],
) -> date:
    posted_on = date.fromisoformat(transaction["posted_on"])
    regular_on = next_friday(posted_on)
    merchant_id = transaction["merchant_id"]

    if is_suspended(merchant_id, regular_on, posted_on, suspensions):
        return regular_on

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
    parser.add_argument("--paid", type=Path)
    args = parser.parse_args()

    transactions = json.loads(args.transactions.read_text(encoding="utf-8"))

    if args.calendar is None:
        merchant_regions = {}
        advances = {}
        suspensions = {}
    else:
        merchant_regions, advances, suspensions = load_calendar(args.calendar)

    paid_by_transaction = {} if args.paid is None else load_paid(args.paid)

    schedule = []
    for transaction in transactions:
        transaction_id = transaction["id"]
        if transaction_id in paid_by_transaction:
            settlement_on = paid_by_transaction[transaction_id]
        else:
            settlement_on = settlement_date(
                transaction, merchant_regions, advances, suspensions
            ).isoformat()

        schedule.append(
            {
                "id": transaction_id,
                "settlement_on": settlement_on,
            }
        )

    print(json.dumps(schedule, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
