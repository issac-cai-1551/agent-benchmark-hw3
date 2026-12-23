import csv
import json
from pathlib import Path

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
    data = compute(wd)
    for fname, spec in data.items():
        p = wd / fname
        if spec[0] == "csv":
            with p.open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f, lineterminator="\n")
                w.writerow(spec[1])
                w.writerows(spec[2])
        else:
            p.write_text(json.dumps(spec[1], ensure_ascii=False, sort_keys=True, indent=2) + '\n', encoding="utf-8", newline='\n')


if __name__ == "__main__":
    main()
