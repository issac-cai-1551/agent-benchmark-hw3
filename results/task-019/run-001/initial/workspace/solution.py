import argparse
import json
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    args = parser.parse_args()

    with args.input.open("r", encoding="utf-8") as f:
        data = json.load(f)

    documents = sorted(data["documents"], key=lambda doc: doc["id"])
    results = []

    for query in data["queries"]:
        day = query["day"]
        result = [
            {
                "id": doc["id"],
                "archive": day - doc["created"] >= 30,
                "holds": [],
            }
            for doc in documents
        ]
        results.append(result)

    json.dump(results, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
