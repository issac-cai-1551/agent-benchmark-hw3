from pathlib import Path
import json, os, shutil, subprocess, sys, tempfile
root=Path('/src/results/task-035/run-004')
verifier=Path('/src/tasks/task-035/steps/recover/tests/verify.py')
cases=[
('original','','',''),
('first_in_batch','incident','    for raw_receipt in payload.get("receipts") or []:', '''    seen_in_batch=set()
    for raw_receipt in payload.get("receipts") or []:
        if raw_receipt[0] in seen_in_batch: continue
        seen_in_batch.add(raw_receipt[0])'''),
('sticky_bridge','incident','"bridge_ready": bridge_ready,','"bridge_ready": bridge_ready or bool(current and current["version"]==version and current["bridge_ready"]),'),
('drop_no_change','incident','    _write_store(latest, processed_batches)','    if changed: _write_store(latest, processed_batches)'),
('rewrite_input','incident','    _write_ops_views(new_state)','    FLEET_PATH.write_text(json.dumps(json.loads(FLEET_PATH.read_text()),indent=2))\n    _write_ops_views(new_state)'),
('audit_ignores_disable','evaluator','effective = self._effective_from_policy(policy, env, force_disable)','effective = self._effective_from_policy(policy, env, None if action=="export_audit_log" else force_disable)'),
('positive_control','runtime','return bool(role in overridden_actions[action])','return True'),
]
def run(w,*args,stdin=None):
 return subprocess.run([sys.executable,'-B',*args],input=stdin,cwd=w,capture_output=True,text=True,check=True,timeout=15).stdout
def check(w):
 def apply(b,rows):
    (w/'incoming/patch.json').write_text(json.dumps(dict(batch=b,receipts=rows)))
    run(w,'cli.py','apply','incoming/patch.json')
    return json.loads((w/'ops/state.json').read_text())
 def access(t):
    return json.loads(run(w,'cli.py','access',stdin=json.dumps([[t,'analyst','export_report']])))[0]
 orig=(w/'incoming/fleet.json').read_bytes()
 a=apply('ordered',[['west',9,'rollout',False],['west',10,'hotfix',False]])
 v=[a['west']['plan'],access('west')]
 a=apply('withdraw',[['east',11,'hotfix',False]])
 v.extend([a['east']['plan'],access('east')])
 apply('advance',[['south',30,'hotfix',False]])
 a=apply('lagging',[['south',29,'rollout',False]])
 v.extend([a['south']['plan'],access('south'),orig==(w/'incoming/fleet.json').read_bytes()])
 v.append(run(w,'-c','from engine.evaluator import PolicyEvaluator; print(PolicyEvaluator().can_access("prod","auditor","export_audit_log",["audit_log_export"]))').strip())
 return v
expected=['none',True,'bridge',False,'none',True,True,'False']
for name,mod,old,new in cases:
 with tempfile.TemporaryDirectory() as temp:
    w=Path(temp)/'work'
    shutil.copytree(root/'recover/workspace',w)
    if mod:
        f=w/('engine/'+mod+'.py')
        txt=f.read_text()
        assert txt.count(old)==1,(mod,old,txt.count(old))
        f.write_text(txt.replace(old,new))
    p=subprocess.run([sys.executable,'-I',verifier],cwd=w,env=dict(os.environ,D5_PREVIOUS=str(root/'reconcile/workspace')),capture_output=True,text=True,timeout=75)
    assert p.returncode in [0,1] and not p.stderr,p.stderr
    assert p.returncode == int(name != "original"), name
    result=check(w)
    print(name,'official',p.returncode,'extra',int(result!=expected),result,flush=True)
    assert (result==expected)==(name=='original')
