import csv
import json
from pathlib import Path

def replay(events):
    revised = True
    total = 0
    for price in events:
        discount = (min(max(price - 10000, 0), 10000) * 10 + max(price - 20000, 0) * 25) // 100
        total += discount
        yield (price - discount, total)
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
