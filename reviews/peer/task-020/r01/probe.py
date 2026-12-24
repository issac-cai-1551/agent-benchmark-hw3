from pathlib import Path as P
import subprocess as sp, sys, shutil, json, hashlib, tempfile

def run(*args, cwd=None):
    r = sp.run([sys.executable, '-I', *args], cwd=cwd, capture_output=True, text=True, timeout=160)
    return (r.returncode, r.stdout, r.stderr)

def load(p):
    return json.loads(p.read_bytes())

def audit(i):
    t = 'task-%03d' % i
    base = P('tasks', t)
    print(t, flush=True)
    for d in sorted(P('results', t).glob('run-*')):
        r = load(d / 'result.json')
        for st in r['stages']:
            k = st['name']
            w = d / k / 'workspace'
            test = (base / 'steps' / k / 'tests/verify.py').resolve()
            assert load(d / k / 'snapshot.json') == {p.relative_to(w).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in w.rglob('*') if p.is_file()}, w
            with tempfile.TemporaryDirectory() as td:
                shutil.copytree(w, td, dirs_exist_ok=True)
                rc, o, e = run(test, cwd=td)
                print(d.name, k, st['status'], rc, len(e), o[:48])
    step = test.parents[1]
    a, b, c = ('warehouse or "~"', '"~" if warehouse is None else warehouse', 'warehouse or ""')
    with tempfile.TemporaryDirectory() as td:
        assert run(step / 'solution/solve.py', cwd=td)[0] == 0
        f = next(P(td).glob('*.py'))
        src = f.read_text()
        assert a in src, a
        for label, x in [('valid', b), ('wrong', c)]:
            f.write_text(src.replace(a, x))
            rc, o, e = run(test, cwd=td)
            print(label, rc, len(e), next((l[:130] for l in o.splitlines() if 'OK' not in l), o[:35]))
            if i == 20:
                data = dict(warehouses=[dict(id='A', stock={'s': 1})], orders=[dict(id=z, home='A', items={'s': 1}, value=3, alternates=[]) for z in ('z', 'a')])
                P(td, 'tie.json').write_text(json.dumps(data))
                for script in [f, (d / k / 'workspace' / f.name).resolve()]:
                    print(label, script.parent.name, run(script, 'tie.json', cwd=td)[1])
audit(20)
