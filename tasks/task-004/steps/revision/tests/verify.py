import csv
import hashlib
import io
import json
import sys
from pathlib import Path

INPUT_SHA = {"expenses.json": "52f19cde1b9acfe22e81fcf3828a771177f911cfeec2647487adefa5a2a35b50"}

import json

def compute(wd):
    data = json.loads((wd / "expenses.json").read_text(encoding="utf-8"))
    rows, pending, totals = [], [], {}
    for it in sorted(data["items"], key=lambda x: x["id"]):
        if not it["has_receipt"]:
            continue
        if it["amount_cents"] >= 50000 and not it["manager_approved"]:
            pending.append([it["id"], it["employee"], str(it["amount_cents"])])
        else:
            rows.append([it["id"], it["employee"], str(it["amount_cents"])])
            totals[it["employee"]] = totals.get(it["employee"], 0) + it["amount_cents"]
    return {"approved.csv": ("csv", ["id", "employee", "amount_cents"], rows),
            "pending.csv": ("csv", ["id", "employee", "amount_cents"], pending),
            "totals.json": ("json", {k: str(v) for k, v in totals.items()})}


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
