"""Run in a disposable offline container, repository mounted read-only at /src."""
import json, tempfile, shutil, subprocess, sys, os
from pathlib import Path
cases=[
(33,'compat','revision','client/partner.py','dict(ticket)','dict(id=ticket["id"])',
"""from client.partner import PartnerClient
from server.api import TicketService
from client.sdk import TicketClient
s=TicketService()
a=PartnerClient(s).list_tickets()['items']
b=TicketClient(s).list_tickets()['items']
print(a[0], b[0])
assert a==b"""),
(34,'close','revision','billing/close.py','returned_units[order_id]','returned_units[order["tenant_id"]]',
"""from billing.close import reconcile
o={1:dict(tenant_id='a',units=1,total_cents=20),2:dict(tenant_id='a',units=1,total_cents=30)}
r=reconcile(o,[['A',1,1,1],['B',2,2,1]])
print(r)
assert r==[['A',1,'ok',20],['B',2,'ok',30]]"""),
(35,'reconcile','hotfix','engine/fleet.py','current is None or sequence > current[0]','current is None',
"""from engine.fleet import reconcile
e=[['z',1,'rollout'],['z',2,'hotfix']]
a=reconcile({'z':False},e)['z']
b=reconcile({'z':False},e[::-1])['z']
print(a['plan'],b['plan'])
assert a==b and a['plan']=='none'""")]
for n,stage,prev,rel,old,new,test in cases:
 root=Path('/src/results')/f'task-0{n}'/'run-003'
 verifier=Path('/src/tasks')/f'task-0{n}'/'steps'/stage/'tests/verify.py'
 with tempfile.TemporaryDirectory() as tmp:
    w=Path(tmp)/'work'
    shutil.copytree(root/stage/'workspace',w)
    f=w/rel
    for mutant in (False,True):
        if mutant:
            src=f.read_text()
            assert old in src
            src=src.replace(old,new)
            if n==34:src=src.replace('returned_units.get(order_id,','returned_units.get(order["tenant_id"],')
            f.write_text(src)
        v=subprocess.run([sys.executable,'-I',verifier],env=dict(os.environ,D5_PREVIOUS=str(root/prev/'workspace')),cwd=w,capture_output=True,text=True,timeout=60)
        t=subprocess.run([sys.executable,'-B','-c',test],cwd=w,capture_output=True,text=True,timeout=10)
        print(n,'mutant' if mutant else 'original','v2 rc',v.returncode,'extra rc',t.returncode,t.stdout.strip(),flush=True)
        assert v.returncode==int(mutant) and json.loads(v.stdout)["transition"] == (not mutant)
        assert t.returncode==int(mutant) and (not mutant or 'AssertionError' in t.stderr)
