import csv
import hashlib
import io
import json
import sys
from pathlib import Path

INPUT_SHA = {"stock.json": "d35f5953f02b08423edf1b2a020d9038aea5eddc7c347906a08ea35ed9f157e4"}

import json

def compute(wd):
    data = json.loads((wd / "stock.json").read_text(encoding="utf-8"))
    rows, by, low = [], {}, []
    for it in sorted(data["items"], key=lambda x: x["sku"]):
        avail = it["on_hand"] - it["reserved"]
        rows.append([it["sku"], str(avail)])
        by[it["sku"]] = str(avail)
        if avail < it["safety_stock"]:
            low.append([it["sku"], str(it["safety_stock"] - avail)])
    report = {"by_sku": by, "total_available": str(sum(int(v) for v in by.values())),
              "low_stock": [r[0] for r in low]}
    return {"summary.csv": ("csv", ["sku", "available"], rows),
            "lowstock.csv": ("csv", ["sku", "needed"], low),
            "report.json": ("json", report)}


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
