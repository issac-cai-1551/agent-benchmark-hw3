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
