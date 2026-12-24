import csv
import hashlib
import io
import json
import sys
from pathlib import Path

INPUT_SHA = {"orders.json": "4c93854e61a0ca6de9db95c5a318aa9b215641c7efbd380f2b86b9844433b73b"}

import json

def compute(wd):
    data = json.loads((wd / "orders.json").read_text(encoding="utf-8"))
    returns = {r["order_id"]: r["returned_qty"] for r in data["returns"]}
    price = {o["order_id"]: o["unit_price_cents"] for o in data["orders"]}
    rows, refund_rows = [], []
    remaining = dict(data["stock"])
    notices = {}
    for o in sorted(data["orders"], key=lambda x: x["order_id"]):
        rq = returns.get(o["order_id"], 0)
        status = "PARTIAL_REFUNDED" if rq > 0 else ("SHIPPED" if o["shipped"] else "PENDING")
        rows.append([o["order_id"], o["customer"], o["sku"], str(o["qty"]), status])
        if o["shipped"]:
            remaining[o["sku"]] -= o["qty"] - rq
        if rq > 0:
            refund_rows.append([o["order_id"], o["customer"], str(rq * price[o["order_id"]])])
            notices.setdefault(o["customer"], []).append(o["order_id"])
    for v in notices.values():
        v.sort()
    return {"fulfilment.csv": ("csv", ["order_id", "customer", "sku", "qty", "status"], rows),
            "refund.csv": ("csv", ["order_id", "customer", "refund_cents"], refund_rows),
            "inventory.json": ("json", {k: str(v) for k, v in remaining.items()}),
            "notices.json": ("json", notices)}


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
