import json
from pathlib import Path
c = json.loads(Path('config.json').read_text())
t, r, b = c['request_timeout'], c['retry_count'], c['backoff_sec']
o = {'request_timeout_ms': t * 1000, 'total_retry_window': r * b * 1000}
if t > 45:
    o['queue'] = {'enabled': True, 'max_wait': t * 1000 + r * b * 1000}
Path('effective.json').write_text(json.dumps(o, sort_keys=True))
