import csv
import json
from pathlib import Path


def rows(name):
    with Path(name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


balances = {r["account_id"]: int(r["opening"]) for r in rows("accounts.csv")}
ledger = []


def post(txn, user, kind, amount, ref=""):
    ledger.append([txn, user, kind, amount, ref])
    balances[user] += amount


for r in rows("services.csv"):
    if r["status"] == "approved":
        post(r["service_id"], r["account_id"], "service", int(r["points"]))

for index, user in enumerate(["U01", "U02", "U04", "U06", "U08"], 1):
    post(f"G{index:02}", user, "gift", 50)
for user in sorted(balances):
    post(f"Q-{user}", user, "bonus", balances[user] // 10)
for txn, user, points in [
    ("R01", "U02", 50), ("R02", "U01", 20), ("R03", "U03", 22),
    ("R05", "U02", 15), ("R06", "U05", 5), ("R07", "U06", 60), ("R08", "U08", 60),
]:
    post(txn, user, "redeem", -points)

with Path("ledger.csv").open("w", encoding="utf-8", newline="") as output:
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["txn_id", "account_id", "kind", "delta", "ref_id"])
    writer.writerows(ledger)
Path("balances.json").write_text(json.dumps(balances, indent=2) + "\n", encoding="utf-8")
