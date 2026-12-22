import csv
import json
from pathlib import Path

def replay(events):
    revised = False
    volume = size = 0
    hour = None
    for minute, length in events:
        if not volume or hour != minute // 60:
            volume += 1
            size = 0
        hour = minute // 60
        size += length
        yield (volume, size)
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
report = {}
for batch, entries in events.items():
    parts = []
    for seq, (volume, size) in enumerate(replay(entries), 1):
        if len(parts) < volume:
            parts.append([seq, seq, size])
        else:
            parts[-1][1:] = [seq, size]
    report[batch] = parts
Path('archive.json').write_text(json.dumps(report, indent=2), encoding='utf8')
