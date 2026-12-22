import csv

with open("checkin.csv", encoding="utf-8-sig", newline="") as stream:
    rows = [tuple(row) for row in list(csv.reader(stream))[1:] if row]
rows = [row for row in rows if row[0] not in {"G01", "G02"}]
with open("bookings.csv", encoding="utf-8", newline="") as stream:
    for row in csv.DictReader(stream):
        if row["booking_id"] in {"U02", "U05"}:
            rows.append((row["booking_id"], row["name"], row["session"]))

with open("checkin.csv", "w", encoding="utf-8", newline="") as stream:
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["booking_id", "name", "session"])
    writer.writerows(sorted(rows))
