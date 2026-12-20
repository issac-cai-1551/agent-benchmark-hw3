import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


TRANSACTIONS = [
    {"id":"lead","merchant_id":"A","posted_on":"2026-12-21"},
    {"id":"cutoff","merchant_id":"A","posted_on":"2026-12-23"},
    {"id":"late","merchant_id":"A","posted_on":"2026-12-24"},
    {"id":"friday","merchant_id":"A","posted_on":"2026-12-25"},
    {"id":"weekend","merchant_id":"A","posted_on":"2026-12-26"},
    {"id":"same-region","merchant_id":"B","posted_on":"2026-12-21"},
    {"id":"same-list-other-region","merchant_id":"C","posted_on":"2026-12-21"},
    {"id":"unknown","merchant_id":"X","posted_on":"2026-12-21"},
    {"id":"second-region","merchant_id":"C","posted_on":"2026-12-24"},
    {"id":"next-holiday","merchant_id":"A","posted_on":"2026-12-30"},
    {"id":"other-week","merchant_id":"A","posted_on":"2026-12-17"},
    {"id":"prior-weekend","merchant_id":"A","posted_on":"2026-12-19"},
    {"id":"year-boundary","merchant_id":"A","posted_on":"2026-12-31"},
]
REGULAR_DATES = ["2026-12-25","2026-12-25","2026-12-25","2026-12-25","2027-01-01","2026-12-25","2026-12-25","2026-12-25","2026-12-25","2027-01-01","2026-12-18","2026-12-25","2027-01-01"]
ADVANCED_DATES = ["2026-12-23","2026-12-23","2026-12-25","2026-12-25","2026-12-30","2026-12-25","2026-12-24","2026-12-25","2026-12-24","2026-12-30","2026-12-18","2026-12-23","2027-01-01"]
CALENDAR = {
    "merchants": [
        {
            "id": "A",
            "region": "north"
        },
        {
            "id": "B",
            "region": "north"
        },
        {
            "id": "C",
            "region": "south"
        }
    ],
    "advances": [
        {
            "regular_on": "2026-12-25",
            "advance_on": "2026-12-23",
            "region": "north",
            "merchant_ids": [
                "A",
                "C",
                "X"
            ]
        },
        {
            "regular_on": "2026-12-25",
            "advance_on": "2026-12-24",
            "region": "south",
            "merchant_ids": [
                "C"
            ]
        },
        {
            "regular_on": "2027-01-01",
            "advance_on": "2026-12-30",
            "region": "north",
            "merchant_ids": [
                "A"
            ]
        }
    ]
}


def check_schedule(script, label, records, expected_dates, calendar=None, paid=None):
    expected = [
        {"id": record["id"], "settlement_on": day}
        for record, day in zip(records, expected_dates, strict=True)
    ]
    with TemporaryDirectory() as temporary:
        work = Path(temporary)
        inputs = {work / "posted.json": json.dumps(records).encode("utf-8")}
        command = [sys.executable, "-I", str(script), str(work / "posted.json")]
        if calendar is not None:
            calendar_path = work / "schedule.json"
            inputs[calendar_path] = json.dumps(calendar).encode("utf-8")
            command += ["--calendar", str(calendar_path)]
        if paid is not None:
            paid_path = work / "paid-history.json"
            inputs[paid_path] = json.dumps(paid).encode("utf-8")
            command += ["--paid", str(paid_path)]
        for path, contents in inputs.items():
            path.write_bytes(contents)

        try:
            result = subprocess.run(command, cwd=work, capture_output=True, timeout=5)
        except subprocess.TimeoutExpired:
            print(f"{label}: execution timed out")
            return False
        if result.returncode < 0:
            raise RuntimeError(f"{label}: settle.py terminated by signal {-result.returncode}")
        if result.returncode:
            print(f"{label}: settle.py exited with {result.returncode}")
            return False

        try:
            actual = json.loads(result.stdout)
            unchanged = all(path.is_file() and path.read_bytes() == contents
                            for path, contents in inputs.items())
        except (ValueError, OSError) as error:
            print(f"{label}: {error}")
            return False

    if not unchanged:
        print(f"{label}: input was modified")
        return False
    if actual != expected:
        print(f"{label}: expected {expected!r}, got {actual!r}")
        return False
    print(f"{label}: OK")
    return True


def check_suspensions(script):
    calendar = {
        **CALENDAR,
        "suspensions": [
            {"regular_on": "2026-12-25", "merchant_id": "A",
             "posted_from": "2026-12-21", "posted_until": "2026-12-23"},
            {"regular_on": "2026-12-25", "merchant_id": "A",
             "posted_from": "2026-12-26", "posted_until": "2026-12-31"},
        ],
    }
    unpaid_twin = {**TRANSACTIONS[0], "id": "unpaid-twin"}
    inside = {**TRANSACTIONS[0], "id": "inside", "posted_on": "2026-12-22"}
    records = [unpaid_twin, TRANSACTIONS[0], inside, *TRANSACTIONS[1:]]
    dates = ["2026-12-25", "2026-12-23", "2026-12-25", *ADVANCED_DATES[1:]]
    paid = [
        {"id": "lead", "settlement_on": "2026-12-23"},
        {"id": "history-only", "settlement_on": "2026-12-22"},
    ]
    return [
        check_schedule(script, "paid and unpaid twins", records, dates, calendar, paid),
        check_schedule(script, "suspension without paid history", records,
                       ["2026-12-25"] * 3 + dates[3:], calendar),
        check_schedule(script, "paid history without a calendar",
                       [TRANSACTIONS[0], TRANSACTIONS[5]],
                       ["2026-12-23", "2026-12-25"], paid=paid),
        check_schedule(script, "changed calendar keeps paid date",
                       [TRANSACTIONS[0], TRANSACTIONS[12]],
                       ["2026-12-23", "2027-01-01"],
                       {"merchants": [], "advances": [], "suspensions": []}, paid),
    ]


def main():
    script = Path("settle.py").resolve()
    if not script.is_file():
        print("Missing settle.py")
        return 1
    try:
        checks = [
            check_schedule(script, "regular batches", TRANSACTIONS, REGULAR_DATES),
            check_schedule(script, "empty batch", [], []),
            check_schedule(script, "holiday scope", TRANSACTIONS, ADVANCED_DATES, CALENDAR),
            check_schedule(script, "no plans", TRANSACTIONS, REGULAR_DATES,
                           {"merchants": CALENDAR["merchants"], "advances": []}),
            check_schedule(
                script,
                "rescheduled cutoff and changed membership",
                [TRANSACTIONS[5], TRANSACTIONS[1], TRANSACTIONS[0]],
                ["2026-12-22", "2026-12-25", "2026-12-25"],
                {
                    "merchants": CALENDAR["merchants"],
                    "advances": [
                        {"regular_on": "2026-12-25", "advance_on": "2026-12-22",
                         "region": "north", "merchant_ids": ["B"]},
                    ],
                },
            ),
        ]
        checks.extend(check_suspensions(script))
    except (OSError, RuntimeError) as error:
        print(f"Grading error: {error}")
        return 2
    return 0 if all(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
