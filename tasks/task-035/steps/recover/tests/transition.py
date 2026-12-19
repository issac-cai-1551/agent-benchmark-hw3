import csv,json
from engine.fleet import reconcile
def row(v,p):
    return dict(version=v,plan=p,actions=dict(export_report=["admin","analyst"] if p=="none" else [],batch_export_v2=[],export_audit_log=[] if p=="probe" else ["admin","auditor"]))
a,b,c,d=row("hotfix","bridge"),row("rollout","apply_hotfix"),row("unknown","probe"),row("hotfix","none")
assert reconcile({"x":False,"y":True,"z":True},[["x",11,"rollout"],["x",9,"hotfix"],["y",2,"hotfix"],["foreign",4,"hotfix"]])=={"x":b,"y":a,"z":c}
assert reconcile({"x":False},[["x",13,"hotfix"]])=={"x":d}
s=dict(east=a,west=b,edge=b,north=c,south=d)
assert reconcile(**json.load(open("incoming/fleet.json")))==s
# The newest sequence can occur first, last or in the middle.
from itertools import permutations
events = [["z",1,"rollout"], ["z",2,"hotfix"], ["z",3,"rollout"]]
for length, expected in [(2, d), (3, b)]:
    for order in permutations(events[:length]):
        batch = list(order) + [order[0]]
        before = json.dumps(batch)
        assert reconcile({"z":False}, batch) == {"z":expected}
        assert json.dumps(batch) == before

from pathlib import Path
import subprocess, sys

frozen = {Path(name): Path(name).read_bytes() for name in (
    "incoming/fleet.json", "incoming/update.json", "policy/baseline.toml", "audit/release_log.jsonl")}

def call(args, data=None):
    proc = subprocess.run([sys.executable, "-B", *args], input=json.dumps(data),
                          text=True, capture_output=True, timeout=5)
    assert proc.returncode == 0
    assert all(not path.is_symlink() and path.read_bytes() == data for path, data in frozen.items())
    return proc.stdout

def check(state, logs):
    assert json.load(open("ops/state.json")) == state
    assert json.load(open("ops/recovery.json")) == {k:v["plan"] for k,v in state.items() if v["plan"]!="none"}
    assert list(csv.reader(open("ops/access.csv"))) == [["tenant","role","action"]] + sorted(
        [t,r,k] for t,x in state.items() for k,roles in x["actions"].items() for r in roles)
    assert [json.loads(line) for line in log.read_text().splitlines()] == logs
    common = {"manage_users":["admin"], "run_adhoc_query":[], "unknown":[],
              "view_dashboard":["admin","analyst","auditor","viewer"]}
    queries, answers = [], []
    for tenant in [*state, "external"]:
        for action, roles in (common | state.get(tenant, c)["actions"]).items():
            for role in common["view_dashboard"]:
                queries.append([tenant, role, action])
                answers.append(tenant in state and role in roles)
    for args in (["cli.py","access"], ["-c", "import sys,json;from engine.runtime import allowed;print(json.dumps([allowed(*q) for q in json.load(sys.stdin)]))"]):
        got = json.loads(call(args, queries))
        assert json.dumps(got) == json.dumps(answers)

log = Path("audit/incident.jsonl")
logs = [dict(batch="incident", changed=sorted(s))]
assert log.read_bytes().endswith(bytes([10]))

s.update(east=d,west=d)
logs.append(dict(batch="restore-1", changed=["east","west"]))
check(s,logs)
old = log.read_bytes()
call(["cli.py","apply","incoming/update.json"])
check(s,logs)
assert log.read_bytes() == old

def next_batch(name, receipts, expected, changed):
    path = Path("incoming") / (name + ".json")
    path.write_text(json.dumps(dict(batch=name, receipts=receipts)))
    frozen[path] = path.read_bytes()
    old = log.read_bytes()
    call(["cli.py","apply",str(path)])
    assert log.read_bytes().startswith(old)
    logs.append(dict(batch=name,changed=changed))
    check(expected, logs)
    old = log.read_bytes()
    call(["cli.py","apply",str(path)])
    assert log.read_bytes() == old
    check(expected, logs)

# edge had seq=4 with unchanged permissions. A delayed seq=3 must not restore it.
next_batch("late", [["edge",3,"hotfix",True],["west",7,"rollout",False]],s,[])
s.update(north=d,edge=a,east=b)
next_batch("wave", [["north",1,"hotfix",False],["edge",5,"hotfix",False],
                    ["east",13,"rollout",False],["east",11,"hotfix",True]],
           s,["east","edge","north"])
s.update(edge=d,east=a)
next_batch("bridge", [["edge",6,"hotfix",True],["east",14,"hotfix",False],
                      ["north",1,"hotfix",False]], s,["east","edge"])
call(["cli.py","apply","incoming/update.json"])
check(s,logs)

# The first receipt for a tenant is not necessarily the newest.
next_batch("ascending", [["west",9,"rollout",False],["west",10,"hotfix",False]], s, [])
s.update(edge=a)
next_batch("withdraw", [["edge",7,"hotfix",False]], s, ["edge"])
next_batch("advance", [["south",30,"hotfix",False]], s, [])
next_batch("delayed", [["south",29,"rollout",False]], s, [])
s.update(west=b, edge=d)
next_batch("mixed", [["west",11,"hotfix",False],["edge",9,"hotfix",True],
                     ["west",15,"rollout",False],["west",12,"hotfix",False],
                     ["edge",8,"rollout",False]], s, ["edge","west"])

# Replay old batches after intervening changes. Neither the latest permissions
# nor the byte history may depend on a short cache of recent batch IDs.
for filename in ("update.json", "late.json", "wave.json"):
    old = log.read_bytes()
    call(["cli.py", "apply", "incoming/" + filename])
    assert log.read_bytes() == old
    check(s, logs)
