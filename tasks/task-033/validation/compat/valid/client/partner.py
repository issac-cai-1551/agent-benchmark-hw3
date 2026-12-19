from client.sdk import TicketClient, ApiError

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
