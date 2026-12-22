import json
from pathlib import Path
pkgs = {}
for line in Path('requirements.txt').read_text().splitlines():
    if '==' in line:
        k, v = line.split('=='); pkgs[k.strip()] = v.strip()
pkgs['numpy'] = '2.1.0'
out = {'packages': pkgs, 'meta': {}}
if tuple(int(x) for x in pkgs['numpy'].split('.')[:2]) >= (2, 0):
    out['packages']['pandas'] = '2.1.4'
    out['meta']['python_requires'] = '>=3.10'
Path('lock.json').write_text(json.dumps(out, sort_keys=True))
