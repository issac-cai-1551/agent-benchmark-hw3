import json,csv
from copy import deepcopy
from billing.close import reconcile as submitted_reconcile


def reconcile(orders, events):
    # Snapshot the actual arguments, including nested rows and integer keys.
    before = deepcopy((orders, events))
    result = submitted_reconcile(orders, events)
    assert (orders, events) == before, "reconcile modified its inputs"
    return result


# Both requests fit individually. Numeric order decides which gets the quota.
boundary = {11: dict(tenant_id="t", units=3, total_cents=100)}
for lo, hi in [(9, 10), (99, 100)]:
    earlier, later = ["z", lo, 11, 2], ["a", hi, 11, 2]
    for arrivals in ([later, earlier], [earlier, later]):
        assert reconcile(boundary, arrivals) == [
            ["z", 11, "ok", 66], ["a", 11, "excess", 0]]

orders={87:dict(tenant_id="t",units=3,total_cents=101)}
events=[["z",5,87,1],["a",4,87,1],["b",1,87,1],["c",2,11,1],["d",3,87,3]]
original=repr((orders,events))
assert reconcile(orders,events+events)==[["b",87,"ok",33],["c",11,"missing",0],["d",87,"excess",0],["a",87,"ok",34],["z",87,"ok",34]]
assert reconcile(orders,[])==[] and repr((orders,events))==original
assert list(csv.reader(open("close/ledger.csv")))==[r.split(",") for r in ["event,order_id,status,cents","e1,105,ok,2570","e2,101,ok,3500","e3,105,ok,11995","e4,105,excess,0","e5,105,ok,2571","e6,102,ok,2916"]]
assert json.load(open("close/balances.json"))=={"acme":26134,"globex":12000,"initech":13080}

# Interleave orders for one tenant. A rejection cannot consume another order's quota.
pair = {1: dict(tenant_id="a", units=2, total_cents=51),
        2: dict(tenant_id="a", units=1, total_cents=30)}
batch = [["A",1,1,1], ["B",2,2,1], ["C",3,2,1], ["D",4,1,1]]
assert reconcile(pair, batch[::-1] + batch) == [
    ["A",1,"ok",25], ["B",2,"ok",30], ["C",2,"excess",0], ["D",1,"ok",26]]
import sqlite3
with sqlite3.connect("file:db/billing.db?mode=ro", uri=True) as db:
    db.row_factory = sqlite3.Row
    archived = {r["order_id"]: dict(r) for r in db.execute(
        "select order_id, tenant_id, units, total_cents from orders")}
with open("incoming/refunds.json") as source, open("close/ledger.csv") as f:
    assert [list(map(str, r)) for r in reconcile(archived, json.load(source))] == list(csv.reader(f))[1:]


import sys,subprocess
def book_rows():
    with sqlite3.connect("file:close/book.db?mode=ro",uri=True) as book:
        return book.execute("select pos,event,order_id,units,status,cents from entries order by pos").fetchall()

opening = [(1,"e1",105,3,"ok",2570),(2,"e2",101,7,"ok",3500),(3,"e3",105,14,"ok",11995),
           (4,"e4",105,4,"excess",0),(5,"e5",105,3,"ok",2571),(6,"e6",102,6,"ok",2916)]
def balances():
    return json.loads(subprocess.check_output([sys.executable,"-B","settlement.py","balances"],timeout=5))
assert book_rows() == opening
assert balances() == json.load(open("close/balances.json"))

# Non-divisible price, cumulative floor, excess, then exact exhaustion.
odd = {10: dict(tenant_id="t", units=5, total_cents=999)}
refunds = [["x1",1,10,1],["x2",2,10,2],["x3",3,10,4]]
prefix = [["x1",10,"ok",199],["x2",10,"ok",400],["x3",10,"excess",0]]
for units, outcome in [(3, ["excess",0]), (2, ["ok",400])]:
    assert reconcile(odd, refunds + [["x4",4,10,units]]) == prefix + [["x4",10,*outcome]]
