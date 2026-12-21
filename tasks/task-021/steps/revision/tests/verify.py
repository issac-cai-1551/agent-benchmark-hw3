import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


CASES = json.loads(r"""
[
  [
    "strict pause blocks an urgent notification at its only slot",
    {
      "capacity": [0, 1],
      "jobs": [{"id": "urgent", "user": "X", "ready": 0, "due": 1, "value": 3, "urgent": true}],
      "pauses": [
        {"user": "X", "start": 0, "end": 2, "urgent_bypass": true},
        {"user": "X", "start": 1, "end": 2, "urgent_bypass": false}
      ]
    },
    {"schedule": [{"id": "urgent", "slot": null}], "remaining": [0, 1]}
  ],
  [
    "scoped pause",
    {
      "capacity": [
        1,
        2,
        1,
        1
      ],
      "jobs": [
        {
          "id": "a",
          "user": "U",
          "ready": 0,
          "due": 2,
          "value": 4,
          "urgent": false
        },
        {
          "id": "b",
          "user": "U",
          "ready": 1,
          "due": 3,
          "value": 8,
          "urgent": true
        },
        {
          "id": "c",
          "user": "V",
          "ready": 0,
          "due": 1,
          "value": 7,
          "urgent": false
        }
      ],
      "pauses": [
        {
          "user": "U",
          "start": 0,
          "end": 2,
          "urgent_bypass": true
        },
        {
          "user": "V",
          "start": 0,
          "end": 1,
          "urgent_bypass": false
        }
      ]
    },
    {
      "schedule": [
        {
          "id": "a",
          "slot": 2
        },
        {
          "id": "b",
          "slot": 1
        },
        {
          "id": "c",
          "slot": 1
        }
      ],
      "remaining": [
        1,
        0,
        0,
        1
      ]
    }
  ],
  [
    "strict pause wins on overlap",
    {
      "capacity": [
        1,
        0,
        1
      ],
      "jobs": [
        {
          "id": "x",
          "user": "X",
          "ready": 0,
          "due": 2,
          "value": 2,
          "urgent": true
        },
        {
          "id": "y",
          "user": "Y",
          "ready": 0,
          "due": 2,
          "value": 3,
          "urgent": false
        }
      ],
      "pauses": [
        {
          "user": "X",
          "start": 0,
          "end": 3,
          "urgent_bypass": true
        },
        {
          "user": "X",
          "start": 2,
          "end": 3,
          "urgent_bypass": false
        }
      ],
      "sent": {}
    },
    {
      "schedule": [
        {
          "id": "x",
          "slot": 0
        },
        {
          "id": "y",
          "slot": 2
        }
      ],
      "remaining": [
        0,
        0,
        0
      ]
    }
  ]
]
""")


def check(script, case):
    name, payload, expected = case
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    with TemporaryDirectory() as temporary:
        workspace = Path(temporary)
        input_path = workspace / "batch.json"
        input_path.write_bytes(raw)
        try:
            completed = subprocess.run(
                [sys.executable, "-I", str(script), str(input_path)],
                cwd=workspace, capture_output=True, timeout=15,
            )
        except subprocess.TimeoutExpired:
            print(f"{name}: command exceeded 15 seconds")
            return False
        if completed.returncode < 0:
            raise RuntimeError(f"{name}: child terminated by signal {-completed.returncode}")
        if completed.returncode:
            print(f"{name}: exit code {completed.returncode}")
            return False
        try:
            actual = json.loads(completed.stdout)
        except ValueError as error:
            print(f"{name}: invalid JSON: {error}")
            return False
        if not input_path.is_file() or input_path.read_bytes() != raw:
            print(f"{name}: input changed")
            return False
    if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
        print(f"{name}: expected {expected!r}; got {actual!r}")
        return False
    print(f"{name}: OK")
    return True


def main():
    script = Path("solution.py").resolve()
    if not script.is_file():
        print("Missing solution.py")
        return 1
    try:
        checks = [check(script, case) for case in CASES]
    except (OSError, RuntimeError) as error:
        print(f"Grading error: {error}")
        return 2
    return 0 if all(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
