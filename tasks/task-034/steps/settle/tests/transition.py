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
assert book_rows()[:6] == opening


from pathlib import Path
frozen = {p:p.read_bytes() for p in [*Path('incoming').glob('*.json'), *map(Path,['db/migrations/001_init.sql', 'db/migrations/002_tax_discount.sql', 'db/billing.db', 'reports/tenant_summary.csv', 'close/ledger.csv', 'close/balances.json'])]}
expected = opening.copy()

def verify(extra):
    for event in extra:
        expected.append((len(expected)+1,*event))
    assert book_rows()==expected
    with open("live/ledger.csv") as f:
        assert list(csv.reader(f))==[["pos","event","order_id","units","status","cents"]]+[list(map(str,row)) for row in expected]
    net=dict(acme=32550,globex=29136,initech=13080)
    for _,_,oid,_,_,amount in expected:
        if amount:
            net[archived[oid]["tenant_id"]]-=amount
    assert balances()==net==json.load(open("live/balances.json"))
    assert all(p.read_bytes()==b for p,b in frozen.items())

def load(name, events, extra):
    p=Path('incoming')/name
    if events is not None:
        p.write_text(json.dumps(events))
        frozen[p]=p.read_bytes()
    for changes in (extra,[]):
        subprocess.run([sys.executable,'-B','settlement.py','apply',str(p)],check=True,timeout=5)
        verify(changes)

verify([('c1',105,0,'reversed',-11996),('c2',105,4,'ok',3428),('c3',102,0,'invalid',0),
        ('c4',101,24,'excess',0),('c5',103,10,'ok',5400)])
load('channel.json',None,[])
load('bank.json',[['d4',4,101,30,None],['d1',1,105,0,'e3'],['d2',2,105,10,None],
                  ['d3',3,101,0,'e2'],['d5',5,102,19,None],['d6',6,999,3,None]],
    [('d1',105,0,'invalid',0),('d2',105,10,'ok',8568),('d3',101,0,'reversed',-3500),
     ('d4',101,30,'ok',15000),('d5',102,19,'ok',9234),('d6',999,3,'missing',0)])
load('changes.json',[['f1',1,105,0,'c2'],['f2',2,105,0,'c1'],['f3',3,105,0,'f4'],
                     ['f4',4,105,4,None],['f5',5,103,0,'c5'],['f6',6,103,5,None]],
    [('f1',105,0,'reversed',-3428),('f2',105,0,'invalid',0),('f3',105,0,'invalid',0),
     ('f4',105,4,'ok',3428),('f5',103,0,'reversed',-5400),('f6',103,5,'ok',2700)])
load('channel.json',None,[])

# e6 is active on 102. Order 101 has enough units for an erroneous reversal.
# A rejected cross-order attempt must leave e6 available for its owner.
load("ownership.json", [["g1",1,101,0,"e6"]], [("g1",101,0,"invalid",0)])
load("owner.json", [["g2",1,102,0,"e6"]], [("g2",102,0,"reversed",-2916)])
# Six units remain. Reject seven, use all six, reverse in this same batch,
# then reuse the restored quota in a fresh process.
load("quota.json", [["h3",3,102,0,"h2"],["h1",1,102,7,None],["h2",2,102,6,None]],
     [("h1",102,7,"excess",0),("h2",102,6,"ok",2916),("h3",102,0,"reversed",-2916)])
load("reuse.json", [["i1",1,102,6,None],["i2",2,102,0,"h2"]],
     [("i1",102,6,"ok",2916),("i2",102,0,"invalid",0)])

# Non-divisible price, cumulative floor, excess, then exact exhaustion.
odd = {10: dict(tenant_id="t", units=5, total_cents=999)}
refunds = [["x1",1,10,1],["x2",2,10,2],["x3",3,10,4]]
prefix = [["x1",10,"ok",199],["x2",10,"ok",400],["x3",10,"excess",0]]
for units, outcome in [(3, ["excess",0]), (2, ["ok",400])]:
    assert reconcile(odd, refunds + [["x4",4,10,units]]) == prefix + [["x4",10,*outcome]]
