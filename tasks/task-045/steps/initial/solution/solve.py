import csv

with open("registrations.csv", encoding="utf-8", newline="") as stream:
    reader = csv.DictReader(stream)
    fields = reader.fieldnames
    eligible = [r for r in reader if r["status"] == "approved"]

selected = eligible

with open("roster.csv", "w", encoding="utf-8", newline="") as stream:
    writer = csv.DictWriter(stream, fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(selected)
