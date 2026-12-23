import csv
import json
from pathlib import Path

def replay(events):
    revised = True
    queue = []
    for key in events:
        if key in queue:
            value = 'hit'
            queue.remove(key)
            queue.append(key)
        else:
            value = 'miss' if len(queue) < 3 else 'evict-' + queue.pop(0)
            queue.append(key)
        yield (value, ''.join(queue))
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
