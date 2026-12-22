import csv, json
from collections import defaultdict
from datetime import datetime, timedelta
rows = []; totals = defaultdict(int); cross = []
with open('events.csv', newline='') as f:
    for r in csv.DictReader(f):
        t = datetime.strptime(r['utc_time'], '%Y-%m-%dT%H:%M:%SZ')
        loc = t + timedelta(hours=8)
        shift = 'yes' if loc.date() != t.date() else 'no'
        rows.append([r['id'], loc.strftime('%Y-%m-%d %H:%M'), shift])
        totals[loc.strftime('%Y-%m-%d')] += int(r['value'])
        if shift == 'yes':
            cross.append(r['id'])
with open('local.csv', 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['id', 'local_time', 'day_shift']); w.writerows(rows)
open('report.json', 'w').write(json.dumps({'totals': dict(totals), 'cross_day': sorted(cross)}, sort_keys=True))
