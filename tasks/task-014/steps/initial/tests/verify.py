import csv
import json
from pathlib import Path
from collections import Counter


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError('duplicate JSON key')
    return dict(pairs)


def check():
    expected = json.loads(Path(__file__).with_name('expected.json').read_text(encoding='utf8'))
    try:
        for name in ['events.json', 'ledger.csv', 'close.json', 'settlement.json']:
            p = Path(name)
            if p.is_symlink() or not p.is_file() or p.stat().st_size > 1000000:
                return 'missing or invalid ' + name
        for name in ['events','close','settlement']:
            data = json.loads(Path(name+'.json').read_text(encoding='utf-8-sig'), object_pairs_hook=unique)
            if json.dumps(data, sort_keys=True) != json.dumps(expected[name], sort_keys=True):
                return name + ' content mismatch'
        with open('ledger.csv', encoding='utf-8-sig', newline='') as f:
            rows = csv.reader(f, strict=True)
            if next(rows,None) != ['batch','seq','value','state']:
                return 'invalid header'
            actual = Counter(tuple(r) for r in rows if r)
        target = Counter(map(tuple,expected['rows']))
        if target != actual:
            return f'ledger missing {(target-actual).total()}, unexpected {(actual-target).total()}'
    except (ValueError, OSError, csv.Error, RecursionError) as exc:
        return str(exc)


if __name__ == '__main__':
    try:
        error = check()
    except Exception as exc:
        print('verifier error', exc)
        raise SystemExit(2)
    print(error or 'OK')
    raise SystemExit(int(error is not None))
