import csv
import json
from pathlib import Path

def replay(events):
    revised = True
    winners = {}
    for i, (name, email, t, order) in enumerate(events, 1):
        key = email.strip().lower() or i
        if key not in winners or (revised and (t, i) > winners[key]):
            winners[key] = (t, i)
        yield (winners[key][1], ','.join(map(str, sorted((v[1] for v in winners.values())))))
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
revised = True
report = {}
for batch, entries in events.items():
    histories = {}
    groups = {}
    for seq, ((name, email, t, order), (winner, _)) in enumerate(zip(entries, replay(entries)), 1):
        key = email.strip().lower() or seq
        histories[order] = []
        groups.setdefault(key, []).append(order)
        for oid in groups[key]:
            history = histories[oid]
            if not history or history[-1][1] != winner:
                history.append([seq, winner])
    report[batch] = histories
Path('migration.json').write_text(json.dumps(report, indent=2), encoding='utf8')
