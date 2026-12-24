import csv
import json
from pathlib import Path

import json
from datetime import date

def compute(wd):
    data = json.loads((wd / "shifts.json").read_text(encoding="utf-8"))
    hours_map = data["shift_hours"]
    by_emp = {}
    for a in data["assignments"]:
        by_emp.setdefault(a["employee"], []).append(a)
    kept, removed = [], []
    for emp, lst in by_emp.items():
        streak, prev = 0, None
        for a in sorted(lst, key=lambda x: x["date"]):
            d = date.fromisoformat(a["date"])
            if prev is not None and (d - prev).days == 1:
                streak += 1
            else:
                streak = 1
            if streak > 4:
                removed.append(a)
                streak = 0
                prev = None
            else:
                kept.append(a)
                prev = d
    rows = sorted([[a["date"], a["employee"], a["shift"]] for a in kept], key=lambda r: (r[0], r[1]))
    rem = sorted([[a["date"], a["employee"], a["shift"]] for a in removed], key=lambda r: (r[0], r[1]))
    totals = {}
    for a in kept:
        totals[a["employee"]] = totals.get(a["employee"], 0) + hours_map[a["shift"]]
    hours = {k: str(v) for k, v in totals.items()}
    return {"roster.csv": ("csv", ["date", "employee", "shift"], rows),
            "removed.csv": ("csv", ["date", "employee", "shift"], rem),
            "hours.json": ("json", hours)}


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
