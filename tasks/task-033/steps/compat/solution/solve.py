import csv,json,sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from server.api import TicketService
from incoming.partner import export_page,dispatch
src=Path("client/partner.py")
src.write_text("""from client.sdk import TicketClient, ApiError

class PartnerClient:
    def __init__(self, service):
        self.client=TicketClient(service)
    def list_tickets(self,page=1,per_page=10):
        def number(v):
            if isinstance(v,str) and v.isdecimal(): v=int(v)
            if type(v)!=int or v<1: raise ApiError(400,'INVALID_PAGE',False)
            return v
        p,n=number(page),number(per_page)
        if n>50: raise ApiError(400,'INVALID_PAGE',False)
        rows=[]
        cursor=None
        while True:
            part=self.client.list_tickets(cursor=cursor,limit=20)
            rows.extend(part['items'])
            if not part['has_more']: break
            cursor=part['next_cursor']
        return dict(items=rows[(p-1)*n:p*n],page=p,per_page=n,total=len(rows))
    def deliver(self,ref,title,priority):
        try: return self.client.create_ticket(title,priority,idempotency_key=ref)
        except TimeoutError: return self.client.create_ticket(title,priority,idempotency_key=ref)
""")
from client.partner import PartnerClient
from client.sdk import ApiError
class Link:
    lost=False
    def handle(self,*a,**kw):
        value=service.handle(*a,**kw)
        if self.lost:
            self.lost=False
            raise TimeoutError
        return value
service=TicketService()
link=Link()
c=PartnerClient(link)
out=Path('partner');out.mkdir(exist_ok=True)
with (out/'receipts.csv').open('w') as f:
    w=csv.writer(f,lineterminator=chr(10));w.writerow(['ref','result'])
    for e in json.load(open('incoming/outbox.json')):
        link.lost=e['lost']
        try: result=dispatch(c,e)['id']
        except ApiError as exc:result=exc.error_code
        w.writerow([e['ref'],result])
ids=[]
while rows:=export_page(c,len(ids)//2+1):
    ids.extend(x['id'] for x in rows)
    if len(rows)<2: break
(out/'export.json').write_text(json.dumps(ids))
(out/'contract.json').write_text(json.dumps(dict(page_limit=50,upstream_limit=20,idempotency_field='ref',timeout_retries=1)))

import sqlite3
Path("sync.py").write_text('import json, sqlite3, sys\n\ndef export(db):\n    db.row_factory=sqlite3.Row\n    return [dict(row) for row in db.execute("select id,title,priority,status from tickets order by id")]\n\nif __name__=="__main__" and sys.argv[1:]==["export"]:\n    with sqlite3.connect("downstream/store.db") as db:\n        print(json.dumps(export(db)))\n')
Path("downstream").mkdir(exist_ok=True)
with sqlite3.connect("downstream/store.db") as db:
    db.execute("create table if not exists tickets(id text primary key,title text,priority text,status text)")
    db.execute("create table if not exists notifications(seq integer primary key,ticket_id text)")
    for i,ticket in enumerate(c.list_tickets(per_page=5)["items"],1):
        db.execute("insert or ignore into tickets values(:id,:title,:priority,:status)", ticket)
        db.execute("insert or ignore into notifications values(?,?)",(i,ticket["id"]))
Path("downstream/checkpoint.json").write_text(json.dumps(dict(seq=5)))
