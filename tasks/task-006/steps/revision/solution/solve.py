import csv
import json
from pathlib import Path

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
