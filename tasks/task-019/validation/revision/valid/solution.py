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
            for revision in payload.get("amendments", []):
                if revision["seq"] > known or not revision["from"] <= day < revision["until"]:
                    continue
                if doc_id not in revision["ids"]:
                    continue
                prior = selected.get(revision["hold"])
                if prior is None or revision["seq"] > prior["seq"]:
                    selected[revision["hold"]] = revision
            active = sorted([hold for hold in selected if selected[hold]["enabled"]])
            archive = day - document["created"] >= 30 and not active
            rows.append({"id": doc_id, "archive": archive, "holds": active})
        results.append(rows)
    return results


if __name__ == "__main__":
    print(json.dumps(classify(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))))
