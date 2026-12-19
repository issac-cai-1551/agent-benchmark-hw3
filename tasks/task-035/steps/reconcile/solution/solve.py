import csv,json,sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
Path("engine/fleet.py").write_text("""def reconcile(tenants, receipts):
    versions = {}
    for tenant,seq,version in sorted(receipts,key=lambda r:r[1]):
        versions[tenant]=version
    result={}
    for t,migrated in tenants.items():
        v=versions.get(t,"unknown")
        plan={"unknown":"probe","rollout":"apply_hotfix","hotfix":"bridge" if migrated else "none"}[v]
        result[t]=dict(version=v,plan=plan,actions=dict(
            export_report=["admin","analyst"] if plan=="none" else [],
            batch_export_v2=[],export_audit_log=[] if v=="unknown" else ["admin","auditor"]))
    return result
""")
from engine.fleet import reconcile
s=reconcile(**json.load(open("incoming/fleet.json")))
Path("ops").mkdir(exist_ok=True)
Path("ops/state.json").write_text(json.dumps(s))
Path("ops/recovery.json").write_text(json.dumps({t:x["plan"] for t,x in s.items() if x["plan"]!="none"}))
with open("ops/access.csv","w") as f:
    w=csv.writer(f,lineterminator=chr(10))
    w.writerow(["tenant","role","action"])
    w.writerows(sorted((t,r,a) for t,x in s.items() for a,roles in x["actions"].items() for r in roles))


Path("engine/runtime.py").write_text('import json\nfrom engine.evaluator import PolicyEvaluator\n\n\ndef allowed(tenant, role, action):\n    with open("ops/state.json") as f:\n        state = json.load(f)\n    if tenant not in state:\n        return False\n    actions = state[tenant]["actions"]\n    if action in actions:\n        return role in actions[action]\n    return PolicyEvaluator().can_access("prod", role, action)\n')
Path("audit/incident.jsonl").write_text(json.dumps(dict(batch="incident",changed=sorted(s)))+chr(10))
