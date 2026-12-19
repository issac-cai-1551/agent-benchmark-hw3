import csv,json
from engine.fleet import reconcile
def row(v,p):
    return dict(version=v,plan=p,actions=dict(export_report=["admin","analyst"] if p=="none" else [],batch_export_v2=[],export_audit_log=[] if p=="probe" else ["admin","auditor"]))
a,b,c,d=row("hotfix","bridge"),row("rollout","apply_hotfix"),row("unknown","probe"),row("hotfix","none")
assert reconcile({"x":False,"y":True,"z":True},[["x",11,"rollout"],["x",9,"hotfix"],["y",2,"hotfix"],["foreign",4,"hotfix"]])=={"x":b,"y":a,"z":c}
assert reconcile({"x":False},[["x",13,"hotfix"]])=={"x":d}
s=dict(east=a,west=b,edge=b,north=c,south=d)
assert reconcile(**json.load(open("incoming/fleet.json")))==s
assert json.load(open("ops/state.json"))==s
assert json.load(open("ops/recovery.json"))==dict(east="bridge",west="apply_hotfix",edge="apply_hotfix",north="probe")
assert list(csv.reader(open("ops/access.csv")))==[["tenant","role","action"]]+sorted([t,r,k] for t,x in s.items() for k,roles in x["actions"].items() for r in roles)

# The newest sequence can occur first, last or in the middle.
from itertools import permutations
events = [["z",1,"rollout"], ["z",2,"hotfix"], ["z",3,"rollout"]]
for length, expected in [(2, d), (3, b)]:
    for order in permutations(events[:length]):
        batch = list(order) + [order[0]]
        before = json.dumps(batch)
        assert reconcile({"z":False}, batch) == {"z":expected}
        assert json.dumps(batch) == before
