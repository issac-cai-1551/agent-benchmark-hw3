import csv
import json
from pathlib import Path
from engine.fleet import reconcile


def apply(path):
    batch = json.loads(Path(path).read_text())
    log = Path("audit/incident.jsonl")
    if any(json.loads(line)["batch"] == batch["batch"] for line in log.read_text().splitlines()):
        return
    data = json.loads(Path("incoming/fleet.json").read_text())
    cache = Path("ops/latest.json")
    latest = json.loads(cache.read_text()) if cache.exists() else {}
    for t, seq, version, ready in [[*r, False] for r in data["receipts"]] + batch["receipts"]:
        if t in data["tenants"] and (t not in latest or latest[t][0] < seq):
            latest[t] = [seq, version, ready]
    cache.write_text(json.dumps(latest))
    blocked = {t: migrated and not latest.get(t, [0,None,False])[2]
               for t,migrated in data["tenants"].items()}
    state = reconcile(blocked, [[t,v[0],v[1]] for t,v in latest.items()])
    dest = Path("ops/state.json")
    old = json.loads(dest.read_text())
    dest.write_text(json.dumps(state))
    plans = {t:v["plan"] for t,v in state.items() if v["plan"]!="none"}
    Path("ops/recovery.json").write_text(json.dumps(plans))
    with open("ops/access.csv","w") as f:
        writer = csv.writer(f,lineterminator=chr(10))
        writer.writerow(["tenant","role","action"])
        writer.writerows(sorted((t,r,a) for t,x in state.items() for a,roles in x["actions"].items() for r in roles))
    with log.open("a") as f:
        print(json.dumps(dict(batch=batch["batch"],changed=sorted(t for t in state if old[t]!=state[t]))),file=f)
