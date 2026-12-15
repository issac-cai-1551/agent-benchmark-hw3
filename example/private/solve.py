import csv
import json
from pathlib import Path

totals = {}
with open("orders.csv", encoding="utf-8", newline="") as f:
    for row in csv.DictReader(f):
        if row["status"] == "paid":
            shop = row["shop"]
            totals[shop] = totals.get(shop, 0) + int(row["cents"])
Path("report.json").write_text(json.dumps(totals), encoding="utf-8")
