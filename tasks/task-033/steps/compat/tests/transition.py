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
try: dispatch(p,e|dict(title='Y'))
except ApiError as err: assert err.error_code=='IDEMPOTENCY_CONFLICT'
else: raise AssertionError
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
assert p.list_tickets(per_page=50)["items"] == rows[:50]
assert p.list_tickets(page=2, per_page=50)["items"] == rows[50:]
TicketClient(s).create_ticket("Late arrival", "high", idempotency_key="late")
assert p.list_tickets(page=2, per_page=50) == dict(
    items=upstream()[50:], page=2, per_page=50, total=54)
