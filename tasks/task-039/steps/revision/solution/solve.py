import csv
import json
from pathlib import Path

REQUESTS = [
    {"id": "REQ-1", "submitted_order": 1, "priority": "P2", "op": "REASSIGN", "slot": ("Wed", "DAY", "WARD"), "target": "D06"},
    {"id": "REQ-2", "submitted_order": 2, "priority": "P1", "op": "REASSIGN", "slot": ("Wed", "DAY", "ICU"), "target": "D04"},
    {"id": "REQ-3", "submitted_order": 3, "priority": "P1", "op": "REASSIGN", "slot": ("Mon", "DAY", "WARD"), "target": "D06"},
    {"id": "REQ-4", "submitted_order": 4, "priority": "P2", "op": "REASSIGN", "slot": ("Tue", "NIGHT", "WARD"), "target": "D05"},
    {"id": "REQ-5", "submitted_order": 5, "priority": "P2", "op": "REASSIGN", "slot": ("Mon", "DAY", "ICU"), "target": "D02"},
    {"id": "REQ-6", "submitted_order": 6, "priority": "P3", "op": "DROP", "slot": ("Wed", "DAY", "WARD"), "target": None},
    {"id": "REQ-7", "submitted_order": 7, "priority": "P3", "op": "REASSIGN", "slot": ("Tue", "DAY", "WARD"), "target": "D05"},
]

PRIORITY_RANK = {"P1": 1, "P2": 2, "P3": 3}
DAY_INDEX = {"Mon": 0, "Tue": 1, "Wed": 2}


def validate_candidate(schedule_map, staff_map, slot, target):
    reasons = []
    day, shift_type, unit = slot
    doc = staff_map[target]
    if unit == "ICU" and doc["icu_certified"].lower() != "true":
        reasons.append("QUAL_MISMATCH")

    doc_slots = [s for s, sid in schedule_map.items() if sid == target and s != slot]
    if len(doc_slots) + 1 > int(doc["max_shifts"]):
        reasons.append("MAX_SHIFTS_EXCEEDED")
    if any(d == day for d, _, _ in doc_slots):
        reasons.append("SINGLE_SHIFT_PER_DAY")
    if shift_type == "NIGHT":
        idx = DAY_INDEX[day]
        if any(st == "NIGHT" and abs(DAY_INDEX[d] - idx) == 1 for d, st, _ in doc_slots):
            reasons.append("CONSECUTIVE_NIGHT")
    return sorted(set(reasons))


def main():
    with open("staff.csv", encoding="utf-8-sig", newline="") as f:
        staff_rows = list(csv.DictReader(f))
    staff_map = {r["staff_id"]: r for r in staff_rows}
    with open("initial_schedule.csv", encoding="utf-8-sig", newline="") as f:
        sched_rows = list(csv.DictReader(f))

    schedule_map = {(r["day"], r["shift_type"], r["unit"]): r["staff_id"] for r in sched_rows}
    ordered = sorted(REQUESTS, key=lambda r: (PRIORITY_RANK[r["priority"]], r["submitted_order"]))
    decisions = {}

    for req in ordered:
        if req["op"] == "DROP":
            decisions[req["id"]] = {"status": "REJECTED", "reasons": ["MIN_COVERAGE"]}
            continue
        reasons = validate_candidate(schedule_map, staff_map, req["slot"], req["target"])
        if reasons:
            decisions[req["id"]] = {"status": "REJECTED", "reasons": reasons}
        else:
            decisions[req["id"]] = {"status": "APPROVED", "reasons": []}
            schedule_map[req["slot"]] = req["target"]

    ordered_decisions = {r["id"]: decisions[r["id"]] for r in REQUESTS}
    hours = {r["staff_id"]: {"total_shifts": 0, "night_shifts": 0, "icu_shifts": 0} for r in staff_rows}
    pair_map = {}
    roster_rows = []
    for (d, st, u), sid in schedule_map.items():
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

    Path("request_decisions.json").write_text(
        json.dumps(ordered_decisions, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
