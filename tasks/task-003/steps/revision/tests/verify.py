import csv
import hashlib
import io
import json
import sys
from pathlib import Path

INPUT_SHA = {"shifts.json": "7b855a45ff5ed21157a58356a7f650ae15f911100c95aed120a892aa3a8f7d8c"}

import json
from datetime import date

def compute(wd):
    data = json.loads((wd / "shifts.json").read_text(encoding="utf-8"))
    hours_map = data["shift_hours"]
    by_emp = {}
    for a in data["assignments"]:
        by_emp.setdefault(a["employee"], []).append(a)
    kept, removed = [], []
    for emp, lst in by_emp.items():
        streak, prev = 0, None
        for a in sorted(lst, key=lambda x: x["date"]):
            d = date.fromisoformat(a["date"])
            if prev is not None and (d - prev).days == 1:
                streak += 1
            else:
                streak = 1
            if streak > 4:
                removed.append(a)
                streak = 0
                prev = None
            else:
                kept.append(a)
                prev = d
    rows = sorted([[a["date"], a["employee"], a["shift"]] for a in kept], key=lambda r: (r[0], r[1]))
    rem = sorted([[a["date"], a["employee"], a["shift"]] for a in removed], key=lambda r: (r[0], r[1]))
    totals = {}
    for a in kept:
        totals[a["employee"]] = totals.get(a["employee"], 0) + hours_map[a["shift"]]
    hours = {k: str(v) for k, v in totals.items()}
    return {"roster.csv": ("csv", ["date", "employee", "shift"], rows),
            "removed.csv": ("csv", ["date", "employee", "shift"], rem),
            "hours.json": ("json", hours)}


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
