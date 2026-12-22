import csv
import json
from pathlib import Path

def replay(events):
    revised = True
    t = 0
    done = {''}
    waiting = events.copy()
    while waiting:
        t = max(t, min((x[1] for x in waiting if x[4] in done)))
        job = min((x for x in waiting if x[1] <= t and x[4] in done), key=lambda x: (-x[3], x[1], x[0]))
        waiting.remove(job)
        done.add(job[0])
        t += job[2]
        yield (job[0], t)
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
