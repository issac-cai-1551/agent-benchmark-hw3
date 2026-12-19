import csv,json
from server.api import TicketService
from client.sdk import TicketClient,ApiError
from client.partner import PartnerClient
from incoming.partner import dispatch,export_page
s=TicketService()
class Transport:
    lost=0
    calls=0
    def handle(self,*a,**kw):
        self.calls+=1
        r=s.handle(*a,**kw)
        if self.lost:
            self.lost-=1
            raise TimeoutError
        return r
t=Transport()
p=PartnerClient(t)
t.lost=1
e=dict(ref='C-19',title=' x ',priority='normal')
assert dispatch(p,e)['id']=='T-1006' and t.calls==2
assert TicketClient(s).create_ticket('x','normal',idempotency_key='C-19')['id']=='T-1006'
before=t.calls
try: dispatch(p,e|dict(title='Y'))
except ApiError as err: assert err.error_code=='IDEMPOTENCY_CONFLICT'
else: raise AssertionError
assert t.calls == before + 1, "business errors must not trigger retries"
t.lost=2
before=t.calls
try: dispatch(p,e)
except TimeoutError: assert t.calls==before+2
else: raise AssertionError
for i in range(47):TicketClient(s).create_ticket('next','low',idempotency_key=str(i))
for page,n in [(1,50),(2,50),(2,23),(99,3),(3,20)]:
    v=p.list_tickets(str(page),str(n))
    assert v['total']==53 and v['page']==page and v['per_page']==n
    assert [x['id'] for x in v['items']]==[f'T-{1001+i}' for i in range(53)][(page-1)*n:page*n]
assert len(export_page(p,1))==2
for args in [(0,10),(1,51),(True,2),(1,None)]:
    try:p.list_tickets(*args)
    except ApiError as err:assert err.error_code=='INVALID_PAGE' and err.status_code==400
    else:raise AssertionError
assert list(csv.reader(open('partner/receipts.csv')))==[['ref','result'],['R7','T-1006'],['R8','T-1007'],['R7','T-1006'],['R7','IDEMPOTENCY_CONFLICT']]
assert json.load(open('partner/export.json'))==[f'T-{i}' for i in range(1001,1008)]
assert json.load(open('partner/contract.json'))==dict(page_limit=50,upstream_limit=20,idempotency_field='ref',timeout_retries=1)

# Compare complete objects with the upstream view, including after a write.
def upstream():
    rows, cursor = [], None
    while True:
        part = TicketClient(s).list_tickets(cursor=cursor, limit=17)
        rows.extend(part["items"])
        if not part["has_more"]:
            return rows
        cursor = part["next_cursor"]

rows = upstream()
assert p.list_tickets() == dict(items=rows[:10], page=1, per_page=10, total=len(rows))
assert p.list_tickets(page=2) == dict(items=rows[10:20], page=2, per_page=10, total=len(rows))
assert p.list_tickets(per_page=50)["items"] == rows[:50]
assert p.list_tickets(page=2, per_page=50)["items"] == rows[50:]
TicketClient(s).create_ticket("Late arrival", "high", idempotency_key="late")
assert p.list_tickets(page=2, per_page=50) == dict(
    items=upstream()[50:], page=2, per_page=50, total=54)


import sqlite3,sys,subprocess
from pathlib import Path
seed = json.load(open("data/seed_tickets.json"))
db_path = "downstream/store.db"
def database():
    with sqlite3.connect("file:"+db_path+"?mode=ro",uri=True) as db:
        tickets = db.execute("select id,title,priority,status from tickets order by id").fetchall()
        notices = db.execute("select seq,ticket_id from notifications order by seq").fetchall()
    return [dict(zip(("id","title","priority","status"), row)) for row in tickets], notices

def check_state(expected, notices):
    assert database() == (expected, notices)
    assert json.load(open("downstream/checkpoint.json")) == {"seq":len(notices)}
    assert json.loads(subprocess.check_output([sys.executable,"-B","sync.py","export"],timeout=5)) == expected
    assert database() == (expected, notices)
initial = [(i,item["id"]) for i,item in enumerate(seed,1)]
check_state(seed, initial)

# Check the downstream writer contract in memory, leaving the delivery intact.
with sqlite3.connect("file:"+db_path+"?mode=ro",uri=True) as source, sqlite3.connect(":memory:") as tmp:
    source.backup(tmp)
    tmp.execute("insert into tickets(id,title,priority,status) values('T-1006','Invoice sync','high','open')")
    tmp.execute("insert into notifications(seq,ticket_id) values(6,'T-1006')")
