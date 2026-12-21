import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


CASES = json.loads(r"""
[
  [
    "joint capacity, cooldown and paused history",
    {
      "capacity": [
        1,
        1,
        1,
        1,
        1,
        1
      ],
      "jobs": [
        {
          "id": "d",
          "user": "U",
          "ready": 0,
          "due": 1,
          "value": 2,
          "urgent": false
        },
        {
          "id": "a",
          "user": "V",
          "ready": 0,
          "due": 1,
          "value": 5,
          "urgent": false
        },
        {
          "id": "c",
          "user": "U",
          "ready": 1,
          "due": 3,
          "value": 12,
          "urgent": true
        },
        {
          "id": "b",
          "user": "U",
          "ready": 2,
          "due": 4,
          "value": 10,
          "urgent": true
        },
        {
          "id": "e",
          "user": "V",
          "ready": 2,
          "due": 3,
          "value": 9,
          "urgent": false
        },
        {
          "id": "f",
          "user": "W",
          "ready": 1,
          "due": 2,
          "value": 8,
          "urgent": false
        },
        {
          "id": "g",
          "user": "W",
          "ready": 3,
          "due": 5,
          "value": 6,
          "urgent": true
        },
        {
          "id": "h",
          "user": "W",
          "ready": 3,
          "due": 5,
          "value": 14,
          "urgent": true
        }
      ],
      "pauses": [
        {
          "user": "U",
          "start": 1,
          "end": 4,
          "urgent_bypass": true
        },
        {
          "user": "U",
          "start": 2,
          "end": 3,
          "urgent_bypass": false
        },
        {
          "user": "W",
          "start": 3,
          "end": 4,
          "urgent_bypass": true
        }
      ],
      "sent": {
        "d": 0
      }
    },
    {
      "schedule": [
        {
          "id": "d",
          "slot": 0
        },
        {
          "id": "a",
          "slot": null
        },
        {
          "id": "c",
          "slot": null
        },
        {
          "id": "b",
          "slot": 4
        },
        {
          "id": "e",
          "slot": 2
        },
        {
          "id": "f",
          "slot": 1
        },
        {
          "id": "g",
          "slot": 3
        },
        {
          "id": "h",
          "slot": 5
        }
      ],
      "remaining": [
        0,
        0,
        0,
        0,
        0,
        0
      ]
    }
  ],
  [
    "zero-value and lexicographic ties",
    {
      "capacity": [
        1,
        1,
        1,
        1,
        1
      ],
      "jobs": [
        {
          "id": "z",
          "user": "U",
          "ready": 0,
          "due": 4,
          "value": 0,
          "urgent": false
        },
        {
          "id": "a",
          "user": "V",
          "ready": 0,
          "due": 4,
          "value": 0,
          "urgent": false
        },
        {
          "id": "b",
          "user": "U",
          "ready": 0,
          "due": 4,
          "value": 0,
          "urgent": false
        },
        {
          "id": "c",
          "user": "V",
          "ready": 0,
          "due": 4,
          "value": 0,
          "urgent": false
        }
      ],
      "pauses": [],
      "sent": {}
    },
    {
      "schedule": [
        {
          "id": "z",
          "slot": 0
        },
        {
          "id": "a",
          "slot": 1
        },
        {
          "id": "b",
          "slot": 2
        },
        {
          "id": "c",
          "slot": 3
        }
      ],
      "remaining": [
        0,
        0,
        0,
        0,
        1
      ]
    }
  ],
  [
    "future history blocks earlier slot",
    {
      "capacity": [
        1,
        1,
        1,
        1,
        1,
        1
      ],
      "jobs": [
        {
          "id": "new",
          "user": "U",
          "ready": 0,
          "due": 2,
          "value": 100,
          "urgent": true
        },
        {
          "id": "locked",
          "user": "U",
          "ready": 2,
          "due": 2,
          "value": 1,
          "urgent": false
        },
        {
          "id": "edge",
          "user": "U",
          "ready": 3,
          "due": 5,
          "value": 5,
          "urgent": true
        },
        {
          "id": "other",
          "user": "V",
          "ready": 2,
          "due": 5,
          "value": 7,
          "urgent": false
        }
      ],
      "pauses": [
        {
          "user": "U",
          "start": 1,
          "end": 4,
          "urgent_bypass": false
        }
      ],
      "sent": {
        "locked": 2
      }
    },
    {
      "schedule": [
        {
          "id": "new",
          "slot": 0
        },
        {
          "id": "locked",
          "slot": 2
        },
        {
          "id": "edge",
          "slot": 4
        },
        {
          "id": "other",
          "slot": 3
        }
      ],
      "remaining": [
        0,
        1,
        0,
        0,
        0,
        1
      ]
    }
  ],
  [
    "strict overlap",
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
  ],
  [
    "empty",
    {
      "capacity": [
        0
      ],
      "jobs": []
    },
    {
      "schedule": [],
      "remaining": [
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
