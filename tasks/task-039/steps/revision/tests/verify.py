import csv
import hashlib
import json
from collections import Counter
from pathlib import Path


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate keys")
    return dict(pairs)


def strict_equal(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(strict_equal(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(strict_equal(x, y) for x, y in zip(a, b))
    return a == b


EXPECTED_SOURCE_SHA256 = {
    "scheduling_rules.json": "1b85ddada4c7ab83180645ad58a9f2609f4e6a3d531c734bd5c305c7561d170b",
    "staff.csv": "c34e16d1cb2c31bdf3a7d477b5ce20e7af5dda5e317664a6eae7ccd38f7d53c2",
    "initial_schedule.csv": "187e7ad67513522ac9803c7c9368d10b72d934d8ba003cade6341903733bed5e",
}


EXPECTED_INITIAL_SOURCE = [
    ["Mon", "DAY", "ICU", "D01"],
    ["Mon", "NIGHT", "ICU", "D02"],
    ["Mon", "DAY", "WARD", "D04"],
    ["Mon", "NIGHT", "WARD", "D05"],
    ["Tue", "DAY", "ICU", "D03"],
    ["Tue", "NIGHT", "ICU", "D06"],
    ["Tue", "DAY", "WARD", "D01"],
    ["Tue", "NIGHT", "WARD", "D04"],
    ["Wed", "DAY", "ICU", "D02"],
    ["Wed", "NIGHT", "ICU", "D01"],
    ["Wed", "DAY", "WARD", "D05"],
    ["Wed", "NIGHT", "WARD", "D03"],
]

EXPECTED_ROSTER_HEADER = ["day", "shift_type", "unit", "staff_id"]
EXPECTED_ROSTER_ROWS = [
    ("Mon", "DAY", "ICU", "D01"),
    ("Mon", "NIGHT", "ICU", "D02"),
    ("Mon", "DAY", "WARD", "D06"),
    ("Mon", "NIGHT", "WARD", "D05"),
    ("Tue", "DAY", "ICU", "D03"),
    ("Tue", "NIGHT", "ICU", "D06"),
    ("Tue", "DAY", "WARD", "D05"),
    ("Tue", "NIGHT", "WARD", "D04"),
    ("Wed", "DAY", "ICU", "D02"),
    ("Wed", "NIGHT", "ICU", "D01"),
    ("Wed", "DAY", "WARD", "D05"),
    ("Wed", "NIGHT", "WARD", "D03"),
]

EXPECTED_HANDOVER_HEADER = ["day", "unit", "day_staff", "night_staff"]
EXPECTED_HANDOVER_ROWS = [
    ("Mon", "ICU", "D01", "D02"),
    ("Mon", "WARD", "D06", "D05"),
    ("Tue", "ICU", "D03", "D06"),
    ("Tue", "WARD", "D05", "D04"),
    ("Wed", "ICU", "D02", "D01"),
    ("Wed", "WARD", "D05", "D03"),
]

EXPECTED_HOURS = {
    "D01": {"total_shifts": 2, "night_shifts": 1, "icu_shifts": 2},
    "D02": {"total_shifts": 2, "night_shifts": 1, "icu_shifts": 2},
    "D03": {"total_shifts": 2, "night_shifts": 1, "icu_shifts": 1},
    "D04": {"total_shifts": 1, "night_shifts": 1, "icu_shifts": 0},
    "D05": {"total_shifts": 3, "night_shifts": 1, "icu_shifts": 0},
    "D06": {"total_shifts": 2, "night_shifts": 1, "icu_shifts": 1},
}

EXPECTED_DECISIONS = {
    "REQ-1": {"status": "REJECTED", "reasons": ["MAX_SHIFTS_EXCEEDED"]},
    "REQ-2": {"status": "REJECTED", "reasons": ["QUAL_MISMATCH"]},
    "REQ-3": {"status": "APPROVED", "reasons": []},
    "REQ-4": {"status": "REJECTED", "reasons": ["CONSECUTIVE_NIGHT"]},
    "REQ-5": {"status": "REJECTED", "reasons": ["SINGLE_SHIFT_PER_DAY"]},
    "REQ-6": {"status": "REJECTED", "reasons": ["MIN_COVERAGE"]},
    "REQ-7": {"status": "APPROVED", "reasons": []},
}


def read_csv(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f, strict=True))


def check_sources():
    try:
        for name, expected_sha in EXPECTED_SOURCE_SHA256.items():
            p = Path(name)
            if p.is_symlink() or not p.is_file() or p.stat().st_size > 1_000_000:
                return False
            if hashlib.sha256(p.read_bytes()).hexdigest() != expected_sha:
                return False
        return True
    except OSError:
        return False


def check_csv(name, header, expected_rows):
    p = Path(name)
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 1_000_000:
        return False
    try:
        rows = read_csv(p)
        return bool(rows) and rows[0] == header and Counter(map(tuple, rows[1:])) == Counter(expected_rows)
    except (OSError, ValueError, csv.Error):
        return False


def check_json(name, expected):
    p = Path(name)
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 1_000_000:
        return False
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        return strict_equal(data, expected)
    except (OSError, ValueError, RecursionError):
        return False


def main():
    checks = {
        "sources_intact": check_sources(),
        "roster.csv": check_csv("roster.csv", EXPECTED_ROSTER_HEADER, EXPECTED_ROSTER_ROWS),
        "hours_summary.json": check_json("hours_summary.json", EXPECTED_HOURS),
        "handover.csv": check_csv("handover.csv", EXPECTED_HANDOVER_HEADER, EXPECTED_HANDOVER_ROWS),
        "request_decisions.json": check_json("request_decisions.json", EXPECTED_DECISIONS),
    }
    print(json.dumps(checks, ensure_ascii=False))
    raise SystemExit(0 if all(checks.values()) else 1)


if __name__ == "__main__":
    main()
