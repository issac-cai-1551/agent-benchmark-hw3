import csv
import json
from pathlib import Path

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
