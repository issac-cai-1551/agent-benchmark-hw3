import json
from pathlib import Path

def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate keys")
    return dict(pairs)

p = Path("report.json")
if not p.is_file() or p.is_symlink() or p.stat().st_size > 1000000:
    raise SystemExit(1)
try:
    data = json.loads(p.read_text(encoding="utf-8"), object_pairs_hook=unique)
except ValueError:
    raise SystemExit(1)
ok = data == {"north": 325, "south": 90} and all(type(v) is int for v in data.values())
raise SystemExit(0 if ok else 1)
