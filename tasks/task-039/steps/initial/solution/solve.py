import csv
import json
from pathlib import Path


def build_outputs(schedule, staff_ids):
    hours = {sid: {"total_shifts": 0, "night_shifts": 0, "icu_shifts": 0} for sid in staff_ids}
    pair_map = {}
    roster_rows = []
    for slot in schedule:
        d, st, u, sid = slot["day"], slot["shift_type"], slot["unit"], slot["staff_id"]
        roster_rows.append([d, st, u, sid])
        hours[sid]["total_shifts"] += 1
        if st == "NIGHT":
            hours[sid]["night_shifts"] += 1
        if u == "ICU":
            hours[sid]["icu_shifts"] += 1
        pair_map.setdefault((d, u), {})[st] = sid

    with open("roster.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["day", "shift_type", "unit", "staff_id"])
        w.writerows(roster_rows)

    Path("hours_summary.json").write_text(
        json.dumps(hours, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    with open("handover.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["day", "unit", "day_staff", "night_staff"])
        for (d, u), m in pair_map.items():
            w.writerow([d, u, m["DAY"], m["NIGHT"]])


def main():
    with open("staff.csv", encoding="utf-8-sig", newline="") as f:
        staff_ids = [r["staff_id"] for r in csv.DictReader(f)]
    with open("initial_schedule.csv", encoding="utf-8-sig", newline="") as f:
        schedule = list(csv.DictReader(f))
    build_outputs(schedule, staff_ids)


if __name__ == "__main__":
    main()
