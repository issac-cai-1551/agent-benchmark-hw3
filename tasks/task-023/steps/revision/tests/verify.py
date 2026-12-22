import json, hashlib, csv
from pathlib import Path

def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError('duplicate key')
    return dict(pairs)

gold = json.loads(Path(__file__).with_name('expected.json').read_text('utf-8-sig'))
checks = {}
for name, expected in gold.items():
    p = Path(name)
    checks[name] = False
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 1000000:
        continue
    try:
        if isinstance(expected, str):
            checks[name] = hashlib.sha256(p.read_bytes()).hexdigest() == expected
        elif name.endswith('.csv'):
            with p.open(encoding='utf-8-sig', newline='') as f:
                data = list(csv.reader(f, strict=True))
            checks[name] = (bool(data) and data[0] == expected[0] and
                            sorted(map(tuple, data[1:])) == sorted(map(tuple, expected[1:])))
        else:
            data = json.loads(p.read_text('utf-8-sig'), object_pairs_hook=unique)
            checks[name] = data == expected
    except (ValueError, csv.Error, RecursionError, OSError):
        pass
print(json.dumps(checks, sort_keys=True))
raise SystemExit(0 if all(checks.values()) else 1)
