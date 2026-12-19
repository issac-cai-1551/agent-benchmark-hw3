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

def call(args, data=None):
    proc = subprocess.run([sys.executable, "-B", *args], input=json.dumps(data),
                          text=True, capture_output=True, timeout=5)
    assert proc.returncode == 0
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
check(s,logs)
