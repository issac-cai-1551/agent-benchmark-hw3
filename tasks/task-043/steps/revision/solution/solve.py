import csv

with open("catalog.csv", encoding="utf-8-sig", newline="") as stream:
    rows = [row for row in list(csv.reader(stream))[1:] if row]
by_id = {row[0]: row for row in rows}
by_id["P02"][1] = "山的回声"
by_id["P03"][1] = "城市之水"
by_id["P06"][1] = "开往昨天"
by_id["P08"][1] = "雾里的船"
by_id["P01"][2] = "张铭"
by_id["P03"][2] = "林洲"
by_id["P07"][2] = "陆闻"
by_id["P08"][2] = "苏航"

with open("catalog.csv", "w", encoding="utf-8", newline="") as stream:
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["work_id", "title", "photographer", "hall"])
    writer.writerows(rows)
