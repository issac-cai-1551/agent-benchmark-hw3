import csv

with open("checkin.csv", encoding="utf-8-sig", newline="") as stream:
    rows = [tuple(row) for row in list(csv.reader(stream))[1:] if row]
rows = [(key, name, "晚场" if key == "U09" else slot)
        for key, name, slot in rows if key not in {"U02", "U05", "U07"}]
rows.extend([("G01", "林澄", "下午场"), ("G02", "苏晴", "晚场"), ("N01", "方禾", "晚场")])

with open("checkin.csv", "w", encoding="utf-8", newline="") as stream:
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["booking_id", "name", "session"])
    writer.writerows(sorted(rows))
