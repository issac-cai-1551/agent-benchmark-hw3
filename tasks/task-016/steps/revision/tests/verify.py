import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


CLAIMS = [
    {"id":"exact","employee_id":"E-17","trip_id":"T-42","category":"lodging","amount_cents":60000,"approval_id":"A-8","used_cents":60000},
    {"id":"one-cent-over","employee_id":"E-17","trip_id":"T-42","category":"lodging","amount_cents":60001,"approval_id":"A-8","used_cents":60000},
    {"id":"rail","employee_id":"E-17","trip_id":"T-42","category":"rail","amount_cents":60000,"approval_id":"A-8","used_cents":60000},
    {"id":"other-employee","employee_id":"E-19","trip_id":"T-42","category":"lodging","amount_cents":60000,"approval_id":"A-8","used_cents":60000},
    {"id":"other-trip","employee_id":"E-17","trip_id":"T-43","category":"lodging","amount_cents":60000,"approval_id":"A-8","used_cents":60000},
    {"id":"pending","employee_id":"E-17","trip_id":"T-42","category":"lodging","amount_cents":60000,"approval_id":"A-3","used_cents":60000},
    {"id":"not-found","employee_id":"E-17","trip_id":"T-42","category":"lodging","amount_cents":60000,"approval_id":"A-0","used_cents":60000},
    {"id":"under","employee_id":"E-17","trip_id":"T-42","category":"lodging","amount_cents":58000,"approval_id":"A-8","used_cents":0},
    {"id":"no-approval","employee_id":"E-17","trip_id":"T-42","category":"lodging","amount_cents":71000,"used_cents":0},
    {"id":"no-used-balance","employee_id":"E-17","trip_id":"T-42","category":"lodging","amount_cents":64000,"approval_id":"A-8"},
    {"id":"exact-threshold","employee_id":"E-17","trip_id":"T-42","category":"lodging","amount_cents":50000},
    {"id":"above-threshold","employee_id":"E-17","trip_id":"T-42","category":"lodging","amount_cents":50001},
    {"id":"zero","employee_id":"E-17","trip_id":"T-42","category":"lodging","amount_cents":0},
]
BASE_REVIEW = [True, True, True, True, True, True, True, True, True, True, False, True, False]
APPROVALS = [
    {"id":"A-3","employee_id":"E-17","trip_id":"T-42","status":"pending","limit_cents":120000},
    {"id":"A-8","employee_id":"E-17","trip_id":"T-42","status":"approved","limit_cents":120000},
]
SCOPED_REVIEW = [False, True, True, True, True, True, True, False, True, True, False, True, False]


def check_case(script, label, claims, decisions, approvals=None):
    expected = [
        {"id": claim["id"], "requires_review": decision}
        for claim, decision in zip(claims, decisions, strict=True)
    ]
    with TemporaryDirectory() as temporary:
        directory = Path(temporary)
        files = {directory / "expenses.json": json.dumps(claims).encode("utf-8")}
        command = [sys.executable, "-I", str(script), str(directory / "expenses.json")]
        if approvals is not None:
            approvals_path = directory / "travel.json"
            files[approvals_path] = json.dumps(approvals).encode("utf-8")
            command += ["--approvals", str(approvals_path)]
        for path, contents in files.items():
            path.write_bytes(contents)

        try:
            result = subprocess.run(command, cwd=directory, capture_output=True, timeout=5)
            if result.returncode != 0:
                print(f"{label}: review.py exited with {result.returncode}")
                return False
            actual = json.loads(result.stdout)
            if any(path.read_bytes() != contents for path, contents in files.items()):
                print(f"{label}: input was modified")
                return False
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            print(f"{label}: {error}")
            return False

    if actual != expected or any(type(row["requires_review"]) is not bool for row in actual):
        print(f"{label}: expected {expected!r}, got {actual!r}")
        return False
    print(f"{label}: OK")
    return True


def main():
    script = Path("review.py").resolve()
    if not script.is_file():
        print("Missing review.py")
        return 1
    checks = [
        check_case(script, "ordinary threshold", CLAIMS, BASE_REVIEW),
        check_case(script, "empty batch", [], []),
        check_case(script, "approval scope", CLAIMS, SCOPED_REVIEW, APPROVALS),
        check_case(script, "empty approval list", CLAIMS, BASE_REVIEW, []),
        check_case(
            script,
            "reordered exports with reduced approval",
            [CLAIMS[7], CLAIMS[0], CLAIMS[10]],
            [False, True, False],
            [{**APPROVALS[1], "limit_cents": 110_000}, APPROVALS[0]],
        ),
    ]
    return 0 if all(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
