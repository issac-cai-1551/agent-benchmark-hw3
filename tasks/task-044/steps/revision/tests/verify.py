"""Compute the stage target from the immutable source and applicable notices."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

SOURCE = Path("bookings.csv")
OUTPUT = Path("checkin.csv")
DIGEST = "fe278a2de9f33d89399e85d15d43717c3328b054383e66af5ec985f128b40071"
HEADER = ["booking_id", "name", "session"]


def expected():
    with SOURCE.open(encoding="utf-8", newline="") as stream:
        people = {r["booking_id"]: (r["name"], r["session"])
                  for r in csv.DictReader(stream) if r["status"] == "confirmed"}
    del people["U07"]
    people["U09"] = (people["U09"][0], "晚场")
    people["N01"] = ("方禾", "晚场")
    del people["U02"], people["U05"]
    people["G01"] = ("林澄", "下午场")
    people["G02"] = ("苏晴", "晚场")
    return people


def check():
    if SOURCE.is_symlink() or not SOURCE.is_file() or hashlib.sha256(SOURCE.read_bytes()).hexdigest() != DIGEST:
        return ["missing or changed bookings.csv"]
    target = expected()
    if OUTPUT.is_symlink() or not OUTPUT.is_file():
        return ["missing checkin.csv"]
    with OUTPUT.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, None) != HEADER:
            return ["wrong header"]
        rows = [row for row in reader if row]
    if any(len(row) != len(HEADER) for row in rows):
        return ["wrong field count"]

    errors = []
    counts = Counter(row[0] for row in rows)
    if any(n > 1 for n in counts.values()):
        errors.append("duplicate booking_id")
    if target.keys() - counts.keys():
        errors.append("missing booking_id")
    if counts.keys() - target.keys():
        errors.append("unexpected booking_id")
    for column, label in enumerate(HEADER[1:], start=1):
        if any(r[0] in target and r[column] != target[r[0]][column - 1] for r in rows):
            errors.append("wrong " + label)
    return errors


if __name__ == "__main__":
    try:
        errors = check()
    except (OSError, UnicodeError, csv.Error):
        errors = ["unreadable input or output"]
    except Exception as exc:
        print(json.dumps({"verifier_error": type(exc).__name__}))
        raise SystemExit(2)
    print(json.dumps({"errors": errors}))
    raise SystemExit(int(bool(errors)))
