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

    revisions_by_hold = {}
    for revision in amendments:
        revisions_by_hold.setdefault(revision["hold"], []).append(revision)

    results = []

    for query in data["queries"]:
        day = query["day"]
        known = query["known"]
        result = []

        for doc in documents:
            active_holds = []

            for hold, revisions in revisions_by_hold.items():
                candidates = [
                    revision
                    for revision in revisions
                    if revision["seq"] <= known
                    and revision["from"] <= day < revision["until"]
                    and doc["id"] in revision["ids"]
                ]
                if not candidates:
                    continue

                selected = max(candidates, key=lambda revision: revision["seq"])
                if selected.get("enabled", True):
                    active_holds.append(hold)

            active_holds.sort()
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
