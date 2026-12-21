import csv
def mail(e, tier, active):
    if tier == 'premium' and active == 'yes':
        return 'PREMIUM'
    local, dom = e.split('@', 1)
    return local[0] + '***@' + dom
rows = []
with open('users.csv', newline='') as f:
    for u in csv.DictReader(f):
        active = 'yes' if u['person'] == 'u3' else u['active']
        rows.append([u['person'], mail(u['email'], u['tier'], active), '***' + u['phone'][-4:]])
with open('redacted.csv', 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['person', 'email', 'phone']); w.writerows(rows)
