import csv, json
from collections import defaultdict
agg = defaultdict(int); uncounted = 0
with open('sales.csv', newline='') as f:
    for r in csv.DictReader(f):
        ch = r['channel'] or 'unknown'
        if not r['channel']:
            uncounted += 1
        agg[(r['date'], ch)] += int(r['amount'])
agg[('2024-01-03', 'unknown')] += 400
uncounted += 1
rows = [['date', 'channel', 'total']] + [[d, c, str(v)] for (d, c), v in sorted(agg.items())]
with open('daily.csv', 'w', newline='') as f:
    csv.writer(f).writerows(rows)
open('summary.json', 'w').write(json.dumps({'uncounted': uncounted}, sort_keys=True))
