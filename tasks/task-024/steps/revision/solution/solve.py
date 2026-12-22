import csv, json
spec = json.loads(open('spec.json').read())
spec['codes'].append({'code': 4002, 'message': 'invalid parameter'})
rows = [['code', 'message', 'severity']]
for c in spec['codes']:
    sev = 'client' if c['code'] // 1000 == 4 else 'server'
    rows.append([str(c['code']), c['message'], sev])
with open('errors.csv', 'w', newline='') as f:
    csv.writer(f).writerows(rows)
src = open('client.py').read()
if '4002' not in src:
    src = src.replace('}', ", 4002: 'InvalidParameter'}", 1)
open('client.py', 'w').write(src)
