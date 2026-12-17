"""Score an unordered catalog by work ID, with one error count per affected work."""
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

SOURCE = Path("works.csv")
OUTPUT = Path("catalog.csv")
DIGEST = "d74a211501b0c3b67f1dc2668174db63c705bbca22f93452d842d9ce9bc491fe"
FIELDS = ["work_id", "title", "photographer", "hall"]
PROMO = {"P02": "山的回声", "P03": "城市之水", "P06": "开往昨天", "P08": "雾里的船"}
CREDITS = {"P01": "张铭", "P03": "林洲", "P07": "陆闻", "P08": "苏航"}


def group(key):
    if key in PROMO:
        return "both" if key in CREDITS else "title_only"
    return "credit_only" if key in CREDITS else "untouched"


def expected():
    target = {}
    with SOURCE.open(encoding="utf-8", newline="") as stream:
        for r in csv.DictReader(stream):
            if r["status"] == "public":
                key = r["work_id"]
                target[key] = (PROMO.get(key, r["official_title"]),
                               CREDITS.get(key, r["photographer"]), r["hall"])
    return target


def check():
    if SOURCE.is_symlink() or not SOURCE.is_file() or hashlib.sha256(SOURCE.read_bytes()).hexdigest() != DIGEST:
        return {"errors": ["missing or changed works.csv"]}
    target = expected()
    if OUTPUT.is_symlink() or not OUTPUT.is_file():
        return {"errors": ["missing catalog.csv"]}
    actual = defaultdict(list)
    with OUTPUT.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, None) != FIELDS:
            return {"errors": ["wrong header"]}
        for row in reader:
            if not row:
                continue
            if len(row) != len(FIELDS):
                return {"errors": ["wrong field count"]}
            actual[row[0]].append(tuple(row[1:]))

    errors = set()
    counts = dict(both=0, title_only=0, credit_only=0, untouched=0)
    if actual.keys() - target.keys():
        errors.add("unexpected work_id")
    if any(len(rows) > 1 for rows in actual.values()):
        errors.add("duplicate work_id")
    for key, wanted in target.items():
        rows = actual.get(key, [])
        if rows == [wanted]:
            continue
        counts[group(key)] += 1
        if not rows:
            errors.add("missing work_id")
        for observed in rows:
            for field, value, correct in zip(FIELDS[1:], observed, wanted):
                if value != correct:
                    errors.add("wrong " + field)
    return {"errors": sorted(errors), "wrong_works": counts}


if __name__ == "__main__":
    try:
        report = check()
    except (OSError, UnicodeError, csv.Error):
        report = {"errors": ["unreadable input or output"]}
    except Exception as exc:
        print(json.dumps({"verifier_error": type(exc).__name__}))
        raise SystemExit(2)
    print(json.dumps(report))
    raise SystemExit(int(bool(report["errors"])))
