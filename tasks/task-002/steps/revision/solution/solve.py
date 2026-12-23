import csv
import json
from pathlib import Path

import json
from datetime import date, timedelta

def compute(wd):
    data = json.loads((wd / "loans.json").read_text(encoding="utf-8"))
    period = data["period_days"]
    by_borrower = {}
    for ln in data["loans"]:
        by_borrower.setdefault(ln["borrower"], []).append(ln)
    over = {}
    for b, lns in by_borrower.items():
        ordered = sorted(lns, key=lambda x: (x["loan_date"], x["book"]))
        for ln in ordered[3:]:
            over.setdefault(b, set()).add(ln["book"])
    rows, counts = [], {}
    for ln in data["loans"]:
        due = date.fromisoformat(ln["loan_date"]) + timedelta(days=period[ln["book"]])
        status = "OVER_LIMIT" if ln["book"] in over.get(ln["borrower"], set()) else "ACTIVE"
        rows.append([ln["borrower"], ln["book"], due.isoformat(), status])
        counts[ln["borrower"]] = counts.get(ln["borrower"], 0) + 1
    rows.sort(key=lambda r: (r[0], r[1]))
    stats = {k: str(v) for k, v in counts.items()}
    over_json = {b: str(len(s)) for b, s in over.items()}
    return {"due.csv": ("csv", ["borrower", "book", "due_date", "status"], rows),
            "stats.json": ("json", stats), "over_limit.json": ("json", over_json)}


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
