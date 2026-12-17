import csv
from datetime import datetime

with open("registrations.csv", encoding="utf-8", newline="") as stream:
    reader = csv.DictReader(stream)
    fields = reader.fieldnames
    eligible = [r for r in reader if r["status"] == "approved" and r["channel"] == "online"]

# Earlier IDs win ties. Sort is stable, so the first row per group wins.
eligible.sort(key=lambda r: r["record_id"])
eligible.sort(key=lambda r: datetime.fromisoformat(r["submitted_at"]), reverse=True)
winners = {}
for row in eligible:
    winners.setdefault((row["user_id"], row["event_id"]), row)
selected = winners.values()

with open("roster.csv", "w", encoding="utf-8", newline="") as stream:
    writer = csv.DictWriter(stream, fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(selected)
