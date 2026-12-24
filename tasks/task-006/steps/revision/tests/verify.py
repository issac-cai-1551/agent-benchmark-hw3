import csv
import hashlib
import io
import json
import sys
from pathlib import Path

INPUT_SHA = {"payroll.json": "b6702c72e26689100569dc88d3216bafedf1f7da5277d8eb7aef3e6abada2fe3"}

import json

def compute(wd):
    data = json.loads((wd / "payroll.json").read_text(encoding="utf-8"))
    rows, dept_net, export = [], {}, {}
    for e in sorted(data["employees"], key=lambda x: x["id"]):
        gross = e["base_cents"] + e["overtime_hours"] * e["hourly_rate_cents"]
        insurance = min(max(gross * 8 // 100, 20000), 80000)
        taxable = gross - insurance
        tax = 0
        if taxable > 500000:
            tax += (min(taxable, 1000000) - 500000) * 10 // 100
        if taxable > 1000000:
            tax += (taxable - 1000000) * 20 // 100
        net = gross - insurance - tax
        rows.append([e["id"], str(gross), str(insurance), str(tax), str(net)])
        dept_net[e["dept"]] = dept_net.get(e["dept"], 0) + net
        export[e["id"]] = str(net)
    return {"payslips.csv": ("csv", ["id", "gross_cents", "insurance_cents", "tax_cents", "net_cents"], rows),
            "summary.json": ("json", {k: str(v) for k, v in dept_net.items()}),
            "export.json": ("json", export)}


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
