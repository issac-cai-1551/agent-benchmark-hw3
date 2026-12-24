import csv
import json
from pathlib import Path

import json

def compute(wd):
    data = json.loads((wd / "orders.json").read_text(encoding="utf-8"))
    rows = []
    remaining = dict(data["stock"])
    for o in sorted(data["orders"], key=lambda x: x["order_id"]):
        status = "SHIPPED" if o["shipped"] else "PENDING"
        rows.append([o["order_id"], o["customer"], o["sku"], str(o["qty"]), status])
        if o["shipped"]:
            remaining[o["sku"]] -= o["qty"]
    return {"fulfilment.csv": ("csv", ["order_id", "customer", "sku", "qty", "status"], rows),
            "inventory.json": ("json", {k: str(v) for k, v in remaining.items()})}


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
