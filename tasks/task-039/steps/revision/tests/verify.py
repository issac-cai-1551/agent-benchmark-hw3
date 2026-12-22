import csv
import json
from collections import Counter
from pathlib import Path


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate keys")
    return dict(pairs)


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
        for name in ("scheduling_rules.json", "staff.csv", "initial_schedule.csv"):
            p = Path(name)
            if p.is_symlink() or not p.is_file():
                return False
        rules = json.loads(Path("scheduling_rules.json").read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        staff = read_csv(Path("staff.csv"))
        sched = read_csv(Path("initial_schedule.csv"))
        return (
            rules.get("priority_order") == ["LEGAL_AND_QUALIFICATION", "MIN_COVERAGE", "REQUEST_PRIORITY", "INITIAL_STABILITY"]
            and len(staff) == 7
            and sched[1:] == EXPECTED_INITIAL_SOURCE
        )
    except (OSError, ValueError, csv.Error):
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
        return data == expected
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
