import csv
import json
from pathlib import Path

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
