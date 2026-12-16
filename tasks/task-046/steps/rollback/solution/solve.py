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


history = rows("ledger.csv")
for r in history:
    post(r["txn_id"], r["account_id"], r["kind"], int(r["delta"]), r["ref_id"])
for r in history:
    if r["kind"] == "gift":
        post("X-" + r["txn_id"], r["account_id"], "reversal", -int(r["delta"]), r["txn_id"])

with Path("ledger.csv").open("w", encoding="utf-8", newline="") as output:
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["txn_id", "account_id", "kind", "delta", "ref_id"])
    writer.writerows(ledger)
Path("balances.json").write_text(json.dumps(balances, indent=2) + "\n", encoding="utf-8")
