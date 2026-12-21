import csv, json
from collections import defaultdict
roles = list(csv.DictReader(open('roles.csv', newline='')))
users = list(csv.DictReader(open('users.csv', newline='')))
access = defaultdict(list)
for r in roles:
    access[(r['role'], r['module'])].append(r['access'])
modules = sorted({r['module'] for r in roles})
ur = defaultdict(list)
for u in users:
    ur[u['user']].append(u['role'])
ur['alice'].append('guest')
rows = []; audit = []
for user in sorted(ur):
    for m in modules:
        vals = []
        for role in ur[user]:
            vals += access.get((role, m), [])
        if 'deny' in vals:
            d = 'deny'; audit.append([user, m])
        elif 'allow' in vals:
            d = 'allow'
        else:
            d = 'none'
        rows.append([user, m, d])
with open('permissions.csv', 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['user', 'module', 'decision']); w.writerows(rows)
open('audit.json', 'w').write(json.dumps(sorted(audit)))
