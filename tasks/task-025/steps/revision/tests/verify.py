import ast, csv, hashlib, json
from pathlib import Path

def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError('duplicate key')
    return dict(pairs)

def strict_equal(a, b):
    """严格类型相等：区分 bool 与 int（修复 1 == True 误判）。"""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(strict_equal(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(strict_equal(x, y) for x, y in zip(a, b))
    return a == b

def py_literal_dict(src, var):
    """安全解析 .py 顶层 `VAR = {...}` 字面量赋值，不执行代码。"""
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == var:
                    val = ast.literal_eval(node.value)
                    if isinstance(val, dict):
                        return {str(k): v for k, v in val.items()}
    raise ValueError('assignment not found')

gold = json.loads(Path(__file__).with_name('expected.json').read_text('utf-8-sig'))
checks = {}
for name, expected in gold.items():
    p = Path(name)
    checks[name] = False
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 1000000:
        continue
    try:
        if isinstance(expected, str):
            # 只读输入：按原始字节 SHA256 严格校验（拒绝倒排/任何改写）
            checks[name] = hashlib.sha256(p.read_bytes()).hexdigest() == expected
        elif isinstance(expected, dict) and '__py_dict__' in expected:
            # Python 字面量字典：按内容验收，等价引号通过、错误映射拒绝
            spec = expected['__py_dict__']
            got = py_literal_dict(p.read_text('utf-8-sig'), spec['var'])
            checks[name] = strict_equal(got, spec['value'])
        elif isinstance(expected, dict) and '__allow_empty_meta__' in expected:
            # 允许省略 meta 或 meta 为空对象，其余严格
            data = json.loads(p.read_text('utf-8-sig'), object_pairs_hook=unique)
            m = data.get('meta', {}) if isinstance(data, dict) else None
            if isinstance(m, dict) and not m:
                data = {k: v for k, v in data.items() if k != 'meta'}
            checks[name] = strict_equal(data, expected['__allow_empty_meta__'])
        elif name.endswith('.csv'):
            # 输出 CSV：无序行比较（允许等价行序）
            with p.open(encoding='utf-8-sig', newline='') as f:
                data = list(csv.reader(f, strict=True))
            checks[name] = (bool(data) and data[0] == expected[0] and
                            sorted(map(tuple, data[1:])) == sorted(map(tuple, expected[1:])))
        else:
            # 输出 JSON：严格类型相等
            data = json.loads(p.read_text('utf-8-sig'), object_pairs_hook=unique)
            checks[name] = strict_equal(data, expected)
    except (ValueError, csv.Error, RecursionError, OSError, SyntaxError,
            TypeError, KeyError, MemoryError):
        pass
print(json.dumps(checks, sort_keys=True))
raise SystemExit(0 if all(checks.values()) else 1)
