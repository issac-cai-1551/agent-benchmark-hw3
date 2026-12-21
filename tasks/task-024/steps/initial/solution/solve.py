import csv, json
spec = json.loads(open('spec.json').read())
rows = [['code', 'message', 'severity']]
for c in spec['codes']:
    sev = 'client' if c['code'] // 1000 == 4 else 'server'
    rows.append([str(c['code']), c['message'], sev])
with open('errors.csv', 'w', newline='') as f:
    csv.writer(f).writerows(rows)
