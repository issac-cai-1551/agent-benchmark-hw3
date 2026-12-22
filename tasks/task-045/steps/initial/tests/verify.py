"""Validate an unordered CSV against the original, fixed set of registrations."""
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

SOURCE = Path("registrations.csv")
OUTPUT = Path("roster.csv")
SHA256 = "82b37f5f7fea242618bf95d31b382c764ce4a4d1730b66bac95183d98b5df14f"
UNIQUE = False
CHANNELS = {"online", "offline"}


def expected(source):
    groups = defaultdict(list)
    for row in source:
        if row[5] == "approved" and row[3] in CHANNELS:
            groups[row[1:3]].append(row)
    if not UNIQUE:
        return [row for group in groups.values() for row in group]
    winners = []
    for group in groups.values():
        # Fixed-width UTC strings sort chronologically in this input.
        latest = max(row[4] for row in group)
        winners.append(min((row for row in group if row[4] == latest), key=lambda r: r[0]))
    return winners


def check():
    if not SOURCE.is_file() or SOURCE.is_symlink() or hashlib.sha256(SOURCE.read_bytes()).hexdigest() != SHA256:
        return ["missing or changed input"]
    with SOURCE.open(encoding="utf-8", newline="") as stream:
        header, *raw = csv.reader(stream, strict=True)
    source = {row[0]: tuple(row) for row in raw}
    wanted = expected(source.values())
    if not OUTPUT.is_file() or OUTPUT.is_symlink():
        return ["missing roster.csv"]
    with OUTPUT.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, None) != header:
            return ["wrong header"]
        rows = [tuple(row) for row in reader if row]
    if any(len(row) != len(header) for row in rows):
        return ["wrong field count"]

    issues = []
    counts = Counter(row[0] for row in rows)
    if any(n > 1 for n in counts.values()):
        issues.append("repeated record_id")
    if any(row[0] not in source for row in rows):
        issues.append("unknown record_id")
    if any(row[0] in source and source[row[0]] != row for row in rows):
        issues.append("changed source fields")
    if any(row[5] != "approved" or row[3] not in CHANNELS for row in rows):
        issues.append("ineligible submission")
    if UNIQUE:
        groups = Counter(row[1:3] for row in rows)
        target = {row[1:3]: row[0] for row in wanted}
        if any(n > 1 for n in groups.values()):
            issues.append("duplicate group")
        if target.keys() - groups.keys():
            issues.append("missing group")
        if groups.keys() - target.keys():
            issues.append("unexpected group")
        if any(row[1:3] in target and target[row[1:3]] != row[0] for row in rows):
            issues.append("wrong winner")
    if counts != Counter(row[0] for row in wanted):
        issues.append("record selection mismatch")
    return issues


if __name__ == "__main__":
    try:
        errors = check()
    except (UnicodeError, csv.Error, OSError):
        errors = ["unreadable input or output"]
    except Exception as exc:
        print(json.dumps({"verifier_error": type(exc).__name__}))
        raise SystemExit(2)
    print(json.dumps({"errors": errors}))
    raise SystemExit(int(bool(errors)))
