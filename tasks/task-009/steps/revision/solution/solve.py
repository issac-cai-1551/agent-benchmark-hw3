import csv
import json
from pathlib import Path

def replay(events):
    revised = True
    passed = 0
    for marks in events:
        scores = [x or 0 for x in marks]
        score = 0 if marks.count(None) >= 2 else (sum(scores) - min(scores)) // 3
        passed += score >= 60
        yield (score, passed)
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
