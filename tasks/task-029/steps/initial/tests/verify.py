import csv, json, hashlib
from pathlib import Path
from collections import Counter

def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError('duplicate')
    return dict(pairs)

gold=json.loads(Path(__file__).with_name('expected.json').read_text())
checks={}
for name,expected in gold.items():
    p=Path(name)
    checks[name]=False
    if p.is_symlink() or not p.is_file() or p.stat().st_size>1000000:
        continue
    try:
        if isinstance(expected,str):
            checks[name]=hashlib.sha256(p.read_bytes()).hexdigest()==expected
        elif name.endswith('.csv'):
            with p.open(encoding='utf-8-sig',newline='') as f:
                data=list(csv.reader(f,strict=True))
            if name=='schedule.csv':
                for row in data[1:]:
                    if len(row)==4 and row[-1].isascii() and row[-1].isdigit():
                        row[-1]=str(int(row[-1]))
            checks[name]=bool(data) and data[0]==expected[0] and Counter(map(tuple,data[1:]))==Counter(map(tuple,expected[1:]))
        else:
            data=json.loads(p.read_text('utf-8-sig'),object_pairs_hook=unique)
            checks[name]=data==expected and all(type(n) is int for line in data.values() for n in line.values())
    except (ValueError,csv.Error,RecursionError):
        pass
print(json.dumps(checks))
raise SystemExit(0 if all(checks.values()) else 1)
