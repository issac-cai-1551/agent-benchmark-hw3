import csv
import hashlib
import io
import json
import sys
from collections import Counter
from pathlib import Path

INPUT_SHA = {"loans.json": "5987ba470a0cc4fc492eaa6c0d92ba27c4cf2f9cebfc7801717caaa7d3caeb35"}

import json
from datetime import date, timedelta

def compute(wd):
    data = json.loads((wd / "loans.json").read_text(encoding="utf-8"))
    period = data["period_days"]
    by_borrower = {}
    for idx, ln in enumerate(data["loans"]):
        by_borrower.setdefault(ln["borrower"], []).append(idx)
    over_ids = set()
    over_counts = {}
    for b, idxs in by_borrower.items():
        ordered = sorted(idxs, key=lambda i: (data["loans"][i]["loan_date"], data["loans"][i]["book"]))
        for i in ordered[3:]:
            over_ids.add(i)
        if len(ordered) > 3:
            over_counts[b] = str(len(ordered) - 3)
    rows, counts = [], {}
    for idx, ln in enumerate(data["loans"]):
        due = date.fromisoformat(ln["loan_date"]) + timedelta(days=period[ln["book"]])
        status = "OVER_LIMIT" if idx in over_ids else "ACTIVE"
        rows.append([ln["borrower"], ln["book"], due.isoformat(), status])
        counts[ln["borrower"]] = counts.get(ln["borrower"], 0) + 1
    rows.sort(key=lambda r: (r[0], r[1]))
    stats = {k: str(v) for k, v in counts.items()}
    return {"due.csv": ("csv", ["borrower", "book", "due_date", "status"], rows),
            "stats.json": ("json", stats), "over_limit.json": ("json", over_counts)}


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
            elif fname == "due.csv":
                keys = [(r[0], r[1]) if len(r) >= 2 else ("", "") for r in rows[1:]]
                if keys != sorted(keys):
                    errors.append(f"{fname} sort order mismatch")
                elif Counter(tuple(r) for r in rows[1:]) != Counter(tuple(r) for r in spec[2]):
                    errors.append(f"{fname} content mismatch")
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
