import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


CASES = json.loads(r"""
[
  [
    "input order breaks tie before unassigned",
    {
      "warehouses": [{"id": "A", "stock": {"s": 1}}],
      "orders": [
        {"id": "z", "home": "A", "alternates": [], "items": {"s": 1}, "value": 3},
        {"id": "a", "home": "A", "alternates": [], "items": {"s": 1}, "value": 3}
      ]
    },
    {
      "assignments": [{"id": "z", "warehouse": "A"}, {"id": "a", "warehouse": null}],
      "stock": {"A": {"s": 0}}
    }
  ],
  [
    "greedy trap",
    {
      "warehouses": [
        {
          "id": "A",
          "stock": {
            "x": 2,
            "y": 1
          }
        },
        {
          "id": "B",
          "stock": {
            "x": 1,
            "y": 1
          }
        },
        {
          "id": "C",
          "stock": {
            "x": 1,
            "y": 0
          }
        }
      ],
      "orders": [
        {
          "id": "E",
          "home": "A",
          "items": {
            "x": 1,
            "y": 1
          },
          "value": 8,
          "alternates": [
            "B",
            "C"
          ]
        },
        {
          "id": "N",
          "home": "A",
          "items": {
            "x": 2,
            "y": 1
          },
          "value": 12,
          "alternates": []
        },
        {
          "id": "F",
          "home": "B",
          "items": {
            "x": 1
          },
          "value": 4,
          "alternates": [
            "C"
          ]
        },
        {
          "id": "G",
          "home": "B",
          "items": {
            "y": 1
          },
          "value": 2,
          "alternates": []
        }
      ]
    },
    {
      "assignments": [
        {
          "id": "E",
          "warehouse": "B"
        },
        {
          "id": "N",
          "warehouse": "A"
        },
        {
          "id": "F",
          "warehouse": "C"
        },
        {
          "id": "G",
          "warehouse": null
        }
      ],
      "stock": {
        "A": {
          "x": 0,
          "y": 0
        },
        "B": {
          "x": 0,
          "y": 0
        },
        "C": {
          "x": 0,
          "y": 0
        }
      }
    }
  ],
  [
    "locked capacity and partial rejection",
    {
      "warehouses": [
        {
          "id": "A",
          "stock": {
            "x": 2,
            "y": 1
          }
        },
        {
          "id": "B",
          "stock": {
            "x": 1,
            "y": 1
          }
        },
        {
          "id": "C",
          "stock": {
            "x": 1,
            "y": 0
          }
        }
      ],
      "orders": [
        {
          "id": "E",
          "home": "A",
          "items": {
            "x": 1,
            "y": 1
          },
          "value": 8,
          "alternates": [
            "B",
            "C"
          ]
        },
        {
          "id": "N",
          "home": "A",
          "items": {
            "x": 2,
            "y": 1
          },
          "value": 12,
          "alternates": []
        },
        {
          "id": "F",
          "home": "B",
          "items": {
            "x": 1
          },
          "value": 4,
          "alternates": [
            "C"
          ]
        },
        {
          "id": "G",
          "home": "B",
          "items": {
            "y": 1
          },
          "value": 2,
          "alternates": []
        }
      ],
      "locked": {
        "G": "B"
      }
    },
    {
      "assignments": [
        {
          "id": "E",
          "warehouse": null
        },
        {
          "id": "N",
          "warehouse": "A"
        },
        {
          "id": "F",
          "warehouse": "B"
        },
        {
          "id": "G",
          "warehouse": "B"
        }
      ],
      "stock": {
        "A": {
          "x": 0,
          "y": 0
        },
        "B": {
          "x": 0,
          "y": 0
        },
        "C": {
          "x": 1,
          "y": 0
        }
      }
    }
  ],
  [
    "zero value still counts",
    {
      "warehouses": [
        {
          "id": "A",
          "stock": {
            "x": 0
          }
        },
        {
          "id": "B",
          "stock": {
            "x": 1
          }
        },
        {
          "id": "C",
          "stock": {
            "x": 1
          }
        }
      ],
      "orders": [
        {
          "id": "Z",
          "home": "A",
          "items": {
            "x": 1
          },
          "value": 0,
          "alternates": [
            "C",
            "B"
          ]
        },
        {
          "id": "A",
          "home": "B",
          "items": {
            "x": 1
          },
          "value": 0,
          "alternates": [
            "C"
          ]
        }
      ]
    },
    {
      "assignments": [
        {
          "id": "Z",
          "warehouse": "C"
        },
        {
          "id": "A",
          "warehouse": "B"
        }
      ],
      "stock": {
        "A": {
          "x": 0
        },
        "B": {
          "x": 0
        },
        "C": {
          "x": 0
        }
      }
    }
  ],
  [
    "cross-warehouse tie follows home",
    {
      "warehouses": [
        {
          "id": "A",
          "stock": {
            "x": 1
          }
        },
        {
          "id": "B",
          "stock": {
            "x": 1
          }
        }
      ],
      "orders": [
        {
          "id": "1",
          "home": "B",
          "items": {
            "x": 1
          },
          "value": 1,
          "alternates": [
            "A"
          ]
        },
        {
          "id": "2",
          "home": "A",
          "items": {
            "x": 1
          },
          "value": 1,
          "alternates": [
            "B"
          ]
        }
      ]
    },
    {
      "assignments": [
        {
          "id": "1",
          "warehouse": "B"
        },
        {
          "id": "2",
          "warehouse": "A"
        }
      ],
      "stock": {
        "A": {
          "x": 0
        },
        "B": {
          "x": 0
        }
      }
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
