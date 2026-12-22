import csv
import json
from pathlib import Path

def replay(events):
    revised = False
    total = units = paid = 0
    day = None
    for date, seconds, usage in events:
        if day != date:
            units = paid = 0
            day = date
        units += usage
        due = (3 * min(100, max(0, units - 100)) + max(0, units - 200) + 1) // 2
        charge = (seconds + 59) // 60 * 7
        paid = due
        total += charge
        yield (charge, total)
events = json.loads(Path('events.json').read_text(encoding='utf-8-sig'))
close = {}
with open('ledger.csv', 'w', newline='', encoding='utf8') as f:
    writer = csv.writer(f, lineterminator='\n')
    writer.writerow(['batch', 'seq', 'value', 'state'])
    for batch, entries in events.items():
        for seq, (value, state) in enumerate(replay(entries), 1):
            writer.writerow([batch, seq, value, state])
            close[batch] = str(state)
Path('close.json').write_text(json.dumps(close, indent=2) + '\n', encoding='utf8')
revised = False
refunds = {'A': [[2, 1], [2, 3], [3, 9], [3, 10]], 'B': [[2, 1], [2, 8], [3, 9], [3, 12]]}
report = {}
for batch, entries in events.items():
    monthly = [[0, 0] for _ in range(3)]
    for entry, (amount, _) in zip(entries, replay(entries)):
        monthly[(entry[0] - 1) // 30][0] += amount
    active = dict(enumerate(entries, 1))
    credits = []

    def total():
        return sum((x for x, _ in replay(list(active.values()))))
    for month, seq in refunds[batch]:
        before = total()
        del active[seq]
        credit = before - total()
        credits.append(credit)
        monthly[month - 1][1] += credit
    balance = 0
    rows = []
    for gross, credit in monthly:
        balance += gross - credit
        rows.append([gross, credit, gross - credit, balance])
    report[batch] = dict(refunds=credits, months=rows)
Path('settlement.json').write_text(json.dumps(report, indent=2), encoding='utf8')
