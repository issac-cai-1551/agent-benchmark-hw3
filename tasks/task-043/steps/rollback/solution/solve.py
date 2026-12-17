import csv

with open("catalog.csv", encoding="utf-8-sig", newline="") as stream:
    rows = [row for row in list(csv.reader(stream))[1:] if row]
with open("works.csv", encoding="utf-8", newline="") as stream:
    titles = {r["work_id"]: r["official_title"] for r in csv.DictReader(stream)}
for row in rows:
    if row[0] in {"P02", "P03", "P06", "P08"}:
        row[1] = titles[row[0]]

with open("catalog.csv", "w", encoding="utf-8", newline="") as stream:
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["work_id", "title", "photographer", "hall"])
    writer.writerows(rows)
