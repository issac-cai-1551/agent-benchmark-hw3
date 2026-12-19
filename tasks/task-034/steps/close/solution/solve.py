import csv,json,sqlite3,sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
Path("billing/close.py").write_text("""def reconcile(orders, events):
    used, seen, out = {}, set(), []
    for key, seq, oid, qty in sorted(events,key=lambda x:x[1]):
        if key in seen: continue
        seen.add(key)
        order = orders.get(oid)
        n = used.get(oid,0)
        amount = 0
        if not order: status = "missing"
        elif n+qty>order["units"]: status = "excess"
        else:
            status = "ok"
            total, units = order["total_cents"],order["units"]
            amount = total*(n+qty)//units-total*n//units
            used[oid] = n+qty
        out.append([key,oid,status,amount])
    return out
""")
from billing.close import reconcile
db=sqlite3.connect("file:db/billing.db?mode=ro",uri=True)
db.row_factory=sqlite3.Row
orders={r["order_id"]:dict(r) for r in db.execute("select * from orders")}
rows=reconcile(orders,json.load(open("incoming/refunds.json")))
balance={r["tenant_id"]:int(r["grand_total_cents"]) for r in csv.DictReader(open("reports/tenant_summary.csv"))}
for _,oid,status,cents in rows:
    if status=="ok": balance[orders[oid]["tenant_id"]]-=cents
Path("close").mkdir(exist_ok=True)
with open("close/ledger.csv","w") as f:
    csv.writer(f,lineterminator=chr(10)).writerows([["event","order_id","status","cents"]]+rows)
Path("close/balances.json").write_text(json.dumps(balance))
