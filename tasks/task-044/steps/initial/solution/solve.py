import csv

with open("bookings.csv", encoding="utf-8", newline="") as stream:
    rows = [(key, name, slot) for key, name, slot, status in list(csv.reader(stream))[1:]
            if status == "confirmed"]

with open("checkin.csv", "w", encoding="utf-8", newline="") as stream:
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["booking_id", "name", "session"])
    writer.writerows(sorted(rows))
