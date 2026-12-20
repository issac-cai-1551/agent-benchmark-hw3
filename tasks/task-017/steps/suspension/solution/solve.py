from pathlib import Path


Path("settle.py").write_text('''import argparse
import json
from datetime import date, timedelta
from pathlib import Path


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def friday(posted):
    return posted + timedelta(days=(4 - posted.weekday()) % 7)


def settlement(transaction, merchants, advances, suspensions, paid):
    if transaction["id"] in paid:
        return paid[transaction["id"]]

    posted = date.fromisoformat(transaction["posted_on"])
    regular = friday(posted).isoformat()
    merchant_id = transaction["merchant_id"]
    if any(
        notice["posted_from"] <= transaction["posted_on"] < notice["posted_until"]
        for notice in suspensions.get((regular, merchant_id), ())
    ):
        return regular
    region = merchants.get(merchant_id)
    plan = advances.get((regular, region))
    if plan and merchant_id in plan["merchant_ids"] and posted <= date.fromisoformat(plan["advance_on"]):
        return plan["advance_on"]
    return regular


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("transactions", type=Path)
    parser.add_argument("--calendar", type=Path)
    parser.add_argument("--paid", type=Path)
    args = parser.parse_args()
    transactions = read_json(args.transactions)
    calendar = read_json(args.calendar) if args.calendar else {"merchants": [], "advances": []}
    merchants = {record["id"]: record["region"] for record in calendar["merchants"]}
    advances = {(plan["regular_on"], plan["region"]): plan for plan in calendar["advances"]}
    suspensions = {}
    for notice in calendar.get("suspensions", []):
        key = (notice["regular_on"], notice["merchant_id"])
        suspensions.setdefault(key, []).append(notice)
    paid = {item["id"]: item["settlement_on"] for item in read_json(args.paid)} if args.paid else {}
    schedule = [
        {"id": record["id"], "settlement_on": settlement(record, merchants, advances, suspensions, paid)}
        for record in transactions
    ]
    print(json.dumps(schedule))


if __name__ == "__main__":
    main()
''', encoding="utf-8")
