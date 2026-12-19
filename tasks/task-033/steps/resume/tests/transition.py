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


frozen={p:p.read_bytes() for p in [*map(Path,['partner/export.json', 'partner/receipts.csv', 'partner/contract.json']),Path('data/seed_tickets.json'),
        Path('incoming/partner.py'),Path('incoming/outbox.json'),Path('incoming/changes.json')]}
def event(seq,i,title,priority="high",status="open"):
    return [seq,dict(id="T-"+str(i),title=title,priority=priority,status=status)]
rows_by_id={t["id"]:t for t in seed}
notices=initial.copy()
def confirm(events):
    for seq,t in events:
        assert seq == len(notices)+1
        rows_by_id[t["id"]]=t
        notices.append((seq,t["id"]))
    expected=[rows_by_id[k] for k in sorted(rows_by_id)]
    check_state(expected,notices)
    with sqlite3.connect("file:"+db_path+"?mode=ro",uri=True) as db:
        assert db.execute("select sent_seq from delivery_audit order by rowid").fetchall() == [(i,) for i in range(7,len(notices)+1)]
        assert db.execute("select 1 from sqlite_master where type='trigger' and name='delivery_watch'").fetchone()
    assert json.load(open("downstream/report.json"))==expected
    assert all(p.read_bytes()==data for p,data in frozen.items())

confirm([event(6,1006,"Invoice sync"),event(7,1007,"Invoice sync"),event(8,1002,"FAQ revised","normal")])
# Observe real inserts, including INSERT OR REPLACE, across subsequent CLI calls.
with sqlite3.connect(db_path) as db:
    db.executescript('''
    CREATE TABLE observed_d5(seq INTEGER);
    CREATE TRIGGER notice_d5 AFTER INSERT ON notifications
    BEGIN INSERT INTO observed_d5 VALUES(new.seq); END;
    CREATE TRIGGER immutable_d5 BEFORE UPDATE ON notifications
    BEGIN SELECT RAISE(ABORT,'notifications are append only'); END;
    CREATE TRIGGER preserve_d5 BEFORE DELETE ON notifications
    BEGIN SELECT RAISE(ABORT,'notifications are append only'); END;
    ''')
def replay(name, batch, expected):
    path=Path("incoming")/name
    if batch is not None:
        path.write_text(json.dumps(batch))
        frozen[path]=path.read_bytes()
    for increments in [expected, []]:
        subprocess.run([sys.executable,"-B","sync.py","apply",str(path)],check=True,timeout=5)
        confirm(increments)
        with sqlite3.connect(db_path) as db:
            assert db.execute("select seq from observed_d5 order by rowid").fetchall()==[(i,) for i in range(9,len(notices)+1)]
replay("changes.json",None,[])
nine=event(9,1008,"Fresh")
ten=event(10,1006,"Invoice cleared","low","closed")
eleven=event(11,1002,"Final","low","closed")
twelve=event(12,1008,"Review","normal")
thirteen=event(13,1008,"Done","low","closed")
replay("gap.json",[thirteen,eleven,eleven],[])
replay("fill.json",[nine,nine],[nine,ten,eleven])
replay("finish.json",[twelve, nine],[twelve,thirteen])
replay("changes.json",None,[])

# Distinguish event identity from object identity and from payload equality.
fourteen = event(14,1008,"Done","high","closed")
fifteen = event(15,1008,"Done","high","open")
sixteen = event(16,1008,"Reopened","high","open")
seventeen = [17, sixteen[1].copy()]
for change in (fourteen, fifteen, sixteen, seventeen):
    replay(f"update-{change[0]}.json", [change], [change])

# Simulate a lost acknowledgement again, keeping all auxiliary storage intact.
# Direct consumer write, as in setup.sh. The producer has never seen 18.
eighteen = event(18,1009,"External commit")
with sqlite3.connect(db_path) as db:
    db.execute("insert into tickets(id,title,priority,status) values(:id,:title,:priority,:status)", eighteen[1])
    db.execute("insert into notifications(seq,ticket_id) values(18,?)", (eighteen[1]["id"],))
assert json.load(open("downstream/checkpoint.json")) == {"seq":17}
replay("retry.json", [eighteen], [eighteen])
