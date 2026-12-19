import csv, json, sqlite3, sys
from pathlib import Path

with sqlite3.connect('file:db/billing.db?mode=ro',uri=True) as db:
    orders={i:(t,u,c) for i,t,u,c in db.execute('select order_id, tenant_id, units, total_cents from orders')}
with sqlite3.connect('close/book.db') as db:
    db.execute('create table if not exists voids(target text primary key)')
    void={x[0] for x in db.execute('select target from voids')}
    rows=db.execute('select pos,event,order_id,units,status,cents from entries order by pos').fetchall()
    seen={x[1] for x in rows}
    active={e:(o,q) for _,e,o,q,s,_ in rows if s=='ok' and e not in void}
    if sys.argv[1]=='apply':
        for e,seq,o,q,target in sorted(json.load(open(sys.argv[2])),key=lambda x:x[1]):
            if e in seen: continue
            seen.add(e)
            n=sum(z for i,z in active.values() if i==o)
            delta=0
            if target is not None:
                status='invalid'
                if target in active and active[target][0]==o:
                    delta=-active.pop(target)[1]
                    db.execute('insert into voids values(?)',(target,))
                    status='reversed'
            elif o not in orders: status='missing'
            elif n+q>orders[o][1]: status='excess'
            else:
                status='ok'
                active[e]=(o,q)
                delta=q
            amount=0
            if delta:
                _,units,total=orders[o]
                amount=(n+delta)*total//units-n*total//units
            row=(len(rows)+1,e,o,q,status,amount)
            db.execute('insert into entries values(?,?,?,?,?,?)',row)
            rows.append(row)
balance={r['tenant_id']:int(r['grand_total_cents']) for r in csv.DictReader(open('reports/tenant_summary.csv'))}
for _,_,o,_,_,amount in rows:
    if amount: balance[orders[o][0]]-=amount
if sys.argv[1]=='balances':
    print(json.dumps(balance))
else:
    Path('live').mkdir(exist_ok=True)
    with open('live/ledger.csv','w') as f:
        out=csv.writer(f,lineterminator=chr(10))
        out.writerow(['pos','event','order_id','units','status','cents'])
        out.writerows(rows)
    Path('live/balances.json').write_text(json.dumps(balance))
