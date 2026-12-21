import json
import sys
from pathlib import Path


def classify(payload):
    results = []
    documents = sorted(payload["documents"], key=lambda record: record["id"])
    for query in payload["queries"]:
        day = query["day"]
        known = query["known"]
        rows = []
        for document in documents:
            doc_id = document["id"]
            selected = {}
            active = sorted([hold for hold in selected if selected[hold]["enabled"]])
            archive = day - document["created"] >= 30 and not active
            rows.append({"id": doc_id, "archive": archive, "holds": active})
        results.append(rows)
    return results


if __name__ == "__main__":
    print(json.dumps(classify(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))))
