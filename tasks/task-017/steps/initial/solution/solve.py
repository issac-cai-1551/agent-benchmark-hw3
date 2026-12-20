from pathlib import Path


Path("settle.py").write_text('''import argparse
import json
from datetime import date, timedelta
from pathlib import Path


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def friday(posted):
    return posted + timedelta(days=(4 - posted.weekday()) % 7)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("transactions", type=Path)
    args = parser.parse_args()
    transactions = read_json(args.transactions)
    schedule = [
        {"id": record["id"], "settlement_on": friday(date.fromisoformat(record["posted_on"])).isoformat()}
        for record in transactions
    ]
    print(json.dumps(schedule))


if __name__ == "__main__":
    main()
''', encoding="utf-8")
