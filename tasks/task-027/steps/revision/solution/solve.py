import csv, json
from collections import defaultdict
from datetime import datetime, timedelta
rows = []; totals = defaultdict(int); cross = []
extra = [('e9', '2024-01-05T20:00:00Z', '100')]
with open('events.csv', newline='') as f:
    items = [(r['id'], r['utc_time'], r['value']) for r in csv.DictReader(f)]
items += extra
for i, utc, val in items:
    t = datetime.strptime(utc, '%Y-%m-%dT%H:%M:%SZ')
    loc = t + timedelta(hours=8)
    shift = 'yes' if loc.date() != t.date() else 'no'
    rows.append([i, loc.strftime('%Y-%m-%d %H:%M'), shift])
    totals[loc.strftime('%Y-%m-%d')] += int(val)
    if shift == 'yes':
        cross.append(i)
with open('local.csv', 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['id', 'local_time', 'day_shift']); w.writerows(rows)
open('report.json', 'w').write(json.dumps({'totals': dict(totals), 'cross_day': sorted(cross)}, sort_keys=True))
