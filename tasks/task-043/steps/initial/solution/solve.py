import csv

with open("works.csv", encoding="utf-8", newline="") as stream:
    rows = [row[:4] for row in list(csv.reader(stream))[1:] if row[4] == "public"]

with open("catalog.csv", "w", encoding="utf-8", newline="") as stream:
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["work_id", "title", "photographer", "hall"])
    writer.writerows(rows)
