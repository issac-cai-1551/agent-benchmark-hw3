def reconcile(orders, events):
    used, seen, out = {}, set(), []
    for key, seq, oid, qty in sorted(events,key=lambda x:x[1]):
        if key in seen: continue
        seen.add(key)
        order = orders.get(oid)
        n = used.get(oid,0)
        amount = 0
        if not order: status = "missing"
        elif n+qty>order["units"]: status = "excess"
        else:
            status = "ok"
            total, units = order["total_cents"],order["units"]
            amount = total*(n+qty)//units-total*n//units
            used[oid] = n+qty
        out.append([key,oid,status,amount])
    return out
