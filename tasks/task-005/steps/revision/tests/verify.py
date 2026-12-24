import csv
import hashlib
import io
import json
import sys
from pathlib import Path

INPUT_SHA = {"members.json": "e4866ac71b697694602660ccfe46c2440b7d18ec35c05c256a2b124858df5f74"}

import json

def compute(wd):
    data = json.loads((wd / "members.json").read_text(encoding="utf-8"))
    as_of = data["as_of"]
    rows, unverified = [], []
    counts = {"ACTIVE": 0, "EXPIRED": 0, "UNVERIFIED": 0}
    for m in sorted(data["members"], key=lambda x: x["id"]):
        if m["expires"] < as_of:
            state = "EXPIRED"
        elif m["plan"] == "student" and not m["student_verified"]:
            state = "UNVERIFIED"
            unverified.append([m["id"]])
        else:
            state = "ACTIVE"
        counts[state] += 1
        rows.append([m["id"], m["name"], m["plan"], state])
    return {"registry.csv": ("csv", ["id", "name", "plan", "state"], rows),
            "unverified.csv": ("csv", ["id"], unverified),
            "counts.json": ("json", {k: str(v) for k, v in counts.items()})}


def main():
    wd = Path.cwd()
    errors = []
    for fname, sha in INPUT_SHA.items():
        p = wd / fname
        if not p.is_file():
            errors.append(f"missing input {fname}")
        elif hashlib.sha256(p.read_bytes()).hexdigest() != sha:
            errors.append(f"input modified {fname}")
    if errors:
        for e in errors:
            print("FAIL", e)
        return 1
    expected = compute(wd)
    for fname, spec in expected.items():
        p = wd / fname
        if not p.is_file() or p.is_symlink():
            errors.append(f"missing deliverable {fname}")
            continue
        if p.stat().st_size > 1000000:
            errors.append(f"{fname} too large")
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except Exception:
            errors.append(f"{fname} is not utf-8")
            continue
        if spec[0] == "csv":
            rows = list(csv.reader(io.StringIO(text, newline="")))
            if not rows or rows[0] != spec[1]:
                errors.append(f"{fname} header mismatch")
            elif rows[1:] != spec[2]:
                errors.append(f"{fname} content mismatch")
        else:
            def no_dup(pairs):
                obj = {}
                for k, v in pairs:
                    if k in obj:
                        raise ValueError("duplicate key " + k)
                    obj[k] = v
                return obj
            try:
                data = json.loads(text, object_pairs_hook=no_dup)
            except Exception as exc:
                errors.append(f"{fname} invalid json: {exc}")
                continue
            if data != spec[1]:
                errors.append(f"{fname} content mismatch")
    if errors:
        for e in errors:
            print("FAIL", e)
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"VERIFIER_ERROR {type(exc).__name__}: {exc}")
        sys.exit(2)
