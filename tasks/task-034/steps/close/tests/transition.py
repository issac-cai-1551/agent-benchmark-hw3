import json,csv
from billing.close import reconcile
orders={87:dict(tenant_id="t",units=3,total_cents=101)}
events=[["z",5,87,1],["a",4,87,1],["b",1,87,1],["c",2,11,1],["d",3,87,3]]
original=repr((orders,events))
assert reconcile(orders,events+events)==[["b",87,"ok",33],["c",11,"missing",0],["d",87,"excess",0],["a",87,"ok",34],["z",87,"ok",34]]
assert reconcile(orders,[])==[] and repr((orders,events))==original
assert list(csv.reader(open("close/ledger.csv")))==[r.split(",") for r in ["event,order_id,status,cents","e1,105,ok,2570","e2,101,ok,3500","e3,105,ok,11995","e4,105,excess,0","e5,105,ok,2571","e6,102,ok,2916"]]
assert json.load(open("close/balances.json"))=={"acme":26134,"globex":12000,"initech":13080}
