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

with Path("ledger.csv").open("w", encoding="utf-8", newline="") as output:
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["txn_id", "account_id", "kind", "delta", "ref_id"])
    writer.writerows(ledger)
Path("balances.json").write_text(json.dumps(balances, indent=2) + "\n", encoding="utf-8")
