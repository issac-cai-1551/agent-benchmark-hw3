import csv
import json
from pathlib import Path

import json

def compute(wd):
    data = json.loads((wd / "expenses.json").read_text(encoding="utf-8"))
    rows, totals = [], {}
    for it in sorted(data["items"], key=lambda x: x["id"]):
        if it["has_receipt"]:
            rows.append([it["id"], it["employee"], str(it["amount_cents"])])
            totals[it["employee"]] = totals.get(it["employee"], 0) + it["amount_cents"]
    return {"approved.csv": ("csv", ["id", "employee", "amount_cents"], rows),
            "totals.json": ("json", {k: str(v) for k, v in totals.items()})}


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
