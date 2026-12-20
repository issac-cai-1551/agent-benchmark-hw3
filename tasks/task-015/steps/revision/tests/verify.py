import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


BOOKINGS = [
    {"id":"during","venue":"HALL-A","starts_at":"2026-12-20T10:00:00Z","ends_at":"2026-12-20T11:00:00Z","cancelled_at":"2026-12-20T08:00:00Z"},
    {"id":"elsewhere","venue":"HALL-B","starts_at":"2026-12-20T10:00:00Z","ends_at":"2026-12-20T11:00:00Z","cancelled_at":"2026-12-20T08:00:00Z"},
    {"id":"before","venue":"HALL-A","starts_at":"2026-12-20T08:00:00Z","ends_at":"2026-12-20T10:00:00Z","cancelled_at":"2026-12-20T07:00:00Z"},
    {"id":"after","venue":"HALL-A","starts_at":"2026-12-20T12:00:00Z","ends_at":"2026-12-20T13:00:00Z","cancelled_at":"2026-12-20T11:00:00Z"},
    {"id":"reaches_closure","venue":"HALL-A","starts_at":"2026-12-20T09:30:00Z","ends_at":"2026-12-20T10:30:00Z","cancelled_at":"2026-12-20T08:00:00Z"},
    {"id":"exact_day","venue":"HALL-B","starts_at":"2026-12-20T10:00:00Z","ends_at":"2026-12-20T11:00:00Z","cancelled_at":"2026-12-19T10:00:00Z"},
    {"id":"covers_closure","venue":"HALL-A","starts_at":"2026-12-20T09:00:00Z","ends_at":"2026-12-20T13:00:00Z","cancelled_at":"2026-12-20T08:00:00Z"},
    {"id":"later_closure","venue":"HALL-B","starts_at":"2026-12-20T16:00:00Z","ends_at":"2026-12-20T17:00:00Z","cancelled_at":"2026-12-20T15:59:59Z"},
    {"id":"overlap_at_end","venue":"HALL-A","starts_at":"2026-12-20T11:30:00Z","ends_at":"2026-12-20T12:30:00Z","cancelled_at":"2026-12-20T09:00:00Z"},
    {"id":"one_second_short","venue":"HALL-C","starts_at":"2026-12-20T10:00:00Z","ends_at":"2026-12-20T11:00:00Z","cancelled_at":"2026-12-19T10:00:01Z"},
]
BASE_FEES = [30,30,30,30,30,0,30,30,30,30]
CLOSURES = [
    {"venue":"HALL-A","starts_at":"2026-12-20T10:00:00Z","ends_at":"2026-12-20T12:00:00Z"},
    {"venue":"HALL-B","starts_at":"2026-12-20T16:30:00Z","ends_at":"2026-12-20T18:00:00Z"},
]
EXCEPTION_FEES = [0,30,30,30,0,0,0,0,0,30]


def check_case(script, directory, label, records, fees, closures=None):
    bookings_file = directory / "bookings.json"
    bookings_bytes = json.dumps(records).encode("utf-8")
    bookings_file.write_bytes(bookings_bytes)
    command = [sys.executable, "-I", str(script), str(bookings_file)]
    if closures is not None:
        closures_file = directory / "closures.json"
        closures_bytes = json.dumps(closures).encode("utf-8")
        closures_file.write_bytes(closures_bytes)
        command += ["--closures", str(closures_file)]

    try:
        result = subprocess.run(command, cwd=directory, capture_output=True, timeout=5)
        if result.returncode != 0:
            print(f"{label}: fees.py exited with {result.returncode}")
            return False
        actual = json.loads(result.stdout)
        if bookings_file.read_bytes() != bookings_bytes:
            print(f"{label}: bookings input changed")
            return False
        if closures is not None and closures_file.read_bytes() != closures_bytes:
            print(f"{label}: closures input changed")
            return False
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"{label}: {error}")
        return False

    expected = [{"id": record["id"], "fee_yuan": fee}
                for record, fee in zip(records, fees, strict=True)]
    if (actual != expected
            or any(type(row["fee_yuan"]) is not int for row in actual)):
        print(f"{label}: expected {expected!r}, got {actual!r}")
        return False
    print(f"{label}: OK")
    return True


def main():
    script = Path("fees.py").resolve()
    if not script.is_file():
        print("Missing fees.py")
        return 1
    with TemporaryDirectory() as temp:
        directory = Path(temp)
        checks = [
            check_case(script, directory, "standard fees", BOOKINGS, BASE_FEES),
            check_case(script, directory, "empty bookings", [], []),
            check_case(script, directory, "scoped closure exceptions",
                       BOOKINGS, EXCEPTION_FEES, CLOSURES),
            check_case(script, directory, "no closures", BOOKINGS, BASE_FEES, []),
            check_case(script, directory, "changed closure windows",
                       BOOKING_SUBSET, [30, 0, 30], CHANGED_CLOSURES),
        ]
    return 0 if all(checks) else 1


BOOKING_SUBSET = [BOOKINGS[0], BOOKINGS[3], BOOKINGS[4]]
CHANGED_CLOSURES = [
    {"venue": "HALL-A", "starts_at": "2026-12-20T12:30:00Z",
     "ends_at": "2026-12-20T13:30:00Z"},
]


if __name__ == "__main__":
    sys.exit(main())
