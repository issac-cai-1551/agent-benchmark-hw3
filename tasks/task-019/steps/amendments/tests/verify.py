import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


CASES = json.loads(r"""
[
  [
    "partial withdrawal with independent holds",
    {
      "documents": [
        {
          "id": "B",
          "created": 12
        },
        {
          "id": "A",
          "created": 0
        },
        {
          "id": "C",
          "created": 10
        }
      ],
      "queries": [
        {
          "day": 31,
          "known": 9
        },
        {
          "day": 30,
          "known": 2
        },
        {
          "day": 31,
          "known": 3
        },
        {
          "day": 37,
          "known": 8
        },
        {
          "day": 42,
          "known": 4
        },
        {
          "day": 42,
          "known": 8
        },
        {
          "day": 45,
          "known": 10
        },
        {
          "day": 31,
          "known": 0
        },
        {
          "day": 29,
          "known": 9
        },
        {
          "day": 34,
          "known": 6
        }
      ],
      "amendments": [
        {
          "hold": "H",
          "seq": 7,
          "from": 31,
          "until": 45,
          "ids": [
            "B"
          ],
          "enabled": true
        },
        {
          "hold": "K",
          "seq": 3,
          "from": 30,
          "until": 40,
          "ids": [
            "A",
            "C"
          ],
          "enabled": true
        },
        {
          "hold": "H",
          "seq": 1,
          "from": 29,
          "until": 50,
          "ids": [
            "A"
          ],
          "enabled": true
        },
        {
          "hold": "H",
          "seq": 4,
          "from": 32,
          "until": 38,
          "ids": [
            "A"
          ],
          "enabled": false
        },
        {
          "hold": "K",
          "seq": 6,
          "from": 33,
          "until": 36,
          "ids": [
            "A"
          ],
          "enabled": false
        },
        {
          "hold": "K",
          "seq": 9,
          "from": 30,
          "until": 40,
          "ids": [
            "A",
            "C"
          ],
          "enabled": false
        },
        {
          "hold": "H",
          "seq": 10,
          "from": 45,
          "until": 51,
          "ids": [
            "A",
            "B"
          ],
          "enabled": true
        }
      ]
    },
    [
      [
        {
          "id": "A",
          "archive": false,
          "holds": [
            "H"
          ]
        },
        {
          "id": "B",
          "archive": false,
          "holds": [
            "H"
          ]
        },
        {
          "id": "C",
          "archive": false,
          "holds": []
        }
      ],
      [
        {
          "id": "A",
          "archive": false,
          "holds": [
            "H"
          ]
        },
        {
          "id": "B",
          "archive": false,
          "holds": []
        },
        {
          "id": "C",
          "archive": false,
          "holds": []
        }
      ],
      [
        {
          "id": "A",
          "archive": false,
          "holds": [
            "H",
            "K"
          ]
        },
        {
          "id": "B",
          "archive": false,
          "holds": []
        },
        {
          "id": "C",
          "archive": false,
          "holds": [
            "K"
          ]
        }
      ],
      [
        {
          "id": "A",
          "archive": false,
          "holds": [
            "K"
          ]
        },
        {
          "id": "B",
          "archive": false,
          "holds": [
            "H"
          ]
        },
        {
          "id": "C",
          "archive": false,
          "holds": [
            "K"
          ]
        }
      ],
      [
        {
          "id": "A",
          "archive": false,
          "holds": [
            "H"
          ]
        },
        {
          "id": "B",
          "archive": true,
          "holds": []
        },
        {
          "id": "C",
          "archive": true,
          "holds": []
        }
      ],
      [
        {
          "id": "A",
          "archive": false,
          "holds": [
            "H"
          ]
        },
        {
          "id": "B",
          "archive": false,
          "holds": [
            "H"
          ]
        },
        {
          "id": "C",
          "archive": true,
          "holds": []
        }
      ],
      [
        {
          "id": "A",
          "archive": false,
          "holds": [
            "H"
          ]
        },
        {
          "id": "B",
          "archive": false,
          "holds": [
            "H"
          ]
        },
        {
          "id": "C",
          "archive": true,
          "holds": []
        }
      ],
      [
        {
          "id": "A",
          "archive": true,
          "holds": []
        },
        {
          "id": "B",
          "archive": false,
          "holds": []
        },
        {
          "id": "C",
          "archive": false,
          "holds": []
        }
      ],
      [
        {
          "id": "A",
          "archive": false,
          "holds": [
            "H"
          ]
        },
        {
          "id": "B",
          "archive": false,
          "holds": []
        },
        {
          "id": "C",
          "archive": false,
          "holds": []
        }
      ],
      [
        {
          "id": "A",
          "archive": true,
          "holds": []
        },
        {
          "id": "B",
          "archive": false,
          "holds": []
        },
        {
          "id": "C",
          "archive": false,
          "holds": ["K"]
        }
      ]
    ]
  ],
  [
    "overlapping amendments for different documents",
    {
      "documents": [
        {
          "id": "D",
          "created": 3
        },
        {
          "id": "E",
          "created": 0
        }
      ],
      "queries": [
        {
          "day": 36,
          "known": 4
        },
        {
          "day": 36,
          "known": 5
        },
        {
          "day": 35,
          "known": 7
        },
        {
          "day": 36,
          "known": 7
        },
        {
          "day": 36,
          "known": 0
        }
      ],
      "amendments": [
        {
          "hold": "Z",
          "seq": 7,
          "from": 36,
          "until": 38,
          "ids": [
            "D"
          ],
          "enabled": false
        },
        {
          "hold": "Z",
          "seq": 2,
          "from": 35,
          "until": 37,
          "ids": [
            "D",
            "E"
          ],
          "enabled": true
        },
        {
          "hold": "Z",
          "seq": 5,
          "from": 36,
          "until": 38,
          "ids": [
            "E"
          ],
          "enabled": true
        }
      ]
    },
    [
      [
        {
          "id": "D",
          "archive": false,
          "holds": [
            "Z"
          ]
        },
        {
          "id": "E",
          "archive": false,
          "holds": [
            "Z"
          ]
        }
      ],
      [
        {
          "id": "D",
          "archive": false,
          "holds": [
            "Z"
          ]
        },
        {
          "id": "E",
          "archive": false,
          "holds": [
            "Z"
          ]
        }
      ],
      [
        {
          "id": "D",
          "archive": false,
          "holds": [
            "Z"
          ]
        },
        {
          "id": "E",
          "archive": false,
          "holds": [
            "Z"
          ]
        }
      ],
      [
        {
          "id": "D",
          "archive": true,
          "holds": []
        },
        {
          "id": "E",
          "archive": false,
          "holds": [
            "Z"
          ]
        }
      ],
      [
        {
          "id": "D",
          "archive": true,
          "holds": []
        },
        {
          "id": "E",
          "archive": true,
          "holds": []
        }
      ]
    ]
  ],
  [
    "no amendments",
    {
      "documents": [
        {
          "id": "B",
          "created": 12
        },
        {
          "id": "A",
          "created": 0
        },
        {
          "id": "C",
          "created": 10
        }
      ],
      "queries": [
        {
          "day": 31,
          "known": 9
        },
        {
          "day": 30,
          "known": 2
        },
        {
          "day": 31,
          "known": 3
        },
        {
          "day": 37,
          "known": 8
        },
        {
          "day": 42,
          "known": 4
        },
        {
          "day": 42,
          "known": 8
        },
        {
          "day": 45,
          "known": 10
        },
        {
          "day": 31,
          "known": 0
        },
        {
          "day": 29,
          "known": 9
        },
        {
          "day": 34,
          "known": 6
        }
      ]
    },
    [
      [
        {
          "id": "A",
          "archive": true,
          "holds": []
        },
        {
          "id": "B",
          "archive": false,
          "holds": []
        },
        {
          "id": "C",
          "archive": false,
          "holds": []
        }
      ],
      [
        {
          "id": "A",
          "archive": true,
          "holds": []
        },
        {
          "id": "B",
          "archive": false,
          "holds": []
        },
        {
          "id": "C",
          "archive": false,
          "holds": []
        }
      ],
      [
        {
          "id": "A",
          "archive": true,
          "holds": []
        },
        {
          "id": "B",
          "archive": false,
          "holds": []
        },
        {
          "id": "C",
          "archive": false,
          "holds": []
        }
      ],
      [
        {
          "id": "A",
          "archive": true,
          "holds": []
        },
        {
          "id": "B",
          "archive": false,
          "holds": []
        },
        {
          "id": "C",
          "archive": false,
          "holds": []
        }
      ],
      [
        {
          "id": "A",
          "archive": true,
          "holds": []
        },
        {
          "id": "B",
          "archive": true,
          "holds": []
        },
        {
          "id": "C",
          "archive": true,
          "holds": []
        }
      ],
      [
        {
          "id": "A",
          "archive": true,
          "holds": []
        },
        {
          "id": "B",
          "archive": true,
          "holds": []
        },
        {
          "id": "C",
          "archive": true,
          "holds": []
        }
      ],
      [
        {
          "id": "A",
          "archive": true,
          "holds": []
        },
        {
          "id": "B",
          "archive": true,
          "holds": []
        },
        {
          "id": "C",
          "archive": true,
          "holds": []
        }
      ],
      [
        {
          "id": "A",
          "archive": true,
          "holds": []
        },
        {
          "id": "B",
          "archive": false,
          "holds": []
        },
        {
          "id": "C",
          "archive": false,
          "holds": []
        }
      ],
      [
        {
          "id": "A",
          "archive": false,
          "holds": []
        },
        {
          "id": "B",
          "archive": false,
          "holds": []
        },
        {
          "id": "C",
          "archive": false,
          "holds": []
        }
      ],
      [
        {
          "id": "A",
          "archive": true,
          "holds": []
        },
        {
          "id": "B",
          "archive": false,
          "holds": []
        },
        {
          "id": "C",
          "archive": false,
          "holds": []
        }
      ]
    ]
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
