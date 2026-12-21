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
    amendments = data.get("amendments", [])
    results = []

    for query in data["queries"]:
        day = query["day"]
        known = query["known"]
        result = []

        for doc in documents:
            active_holds = sorted(
                amendment["hold"]
                for amendment in amendments
                if amendment.get("enabled", True)
                and amendment["seq"] <= known
                and amendment["from"] <= day < amendment["until"]
                and doc["id"] in amendment["ids"]
            )

            result.append(
                {
                    "id": doc["id"],
                    "archive": day - doc["created"] >= 30 and not active_holds,
                    "holds": active_holds,
                }
            )

        results.append(result)

    json.dump(results, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
