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
    a, b, c = ('old["version"] >= event["version"]', 'event["version"] <= old["version"]', 'old["version"] > event["version"]')
    with tempfile.TemporaryDirectory() as td:
        assert run(step / 'solution/solve.py', cwd=td)[0] == 0
        f = next(P(td).glob('*.py'))
        src = f.read_text()
        assert a in src, a
        for label, x in [('valid', b), ('wrong', c)]:
            f.write_text(src.replace(a, x))
            rc, o, e = run(test, cwd=td)
            print(label, rc, len(e), next((l[:130] for l in o.splitlines() if 'OK' not in l), o[:35]))
        if i == 18:
            f.write_text(src.replace('print(json.dumps({"entries"', 'for row in state["entries"]:\n            if row["delta_cents"] == 0: row["delta_cents"] = False\n        print(json.dumps({"entries"'))
            print('boolean', run(test, cwd=td))
            P(td, 'zero.json').write_text('[{"type":"cancel","event_id":"e","booking_id":"b","venue":"v","starts_at":"2026-12-20T12:00:00Z","ends_at":"2026-12-20T13:00:00Z","cancelled_at":"2026-12-19T12:00:00Z"}]')
            for j, script in enumerate([f, (d / k / 'workspace' / f.name).resolve()]):
                assert run(script, 'apply', str(j), 'zero.json', cwd=td)[0] == 0
                print('zero', j, run(script, 'report', str(j), cwd=td)[1])
            for stage in ('initial', 'revision', 'reconcile'):
                assert run((base / 'steps' / stage / 'solution/solve.py').resolve(), cwd=td)[0] == 0
                f.write_text(f.read_text().replace('output.write_text(json.dumps(state)', 'output.write_text(json.dumps(dict(state, cancellations={}))'))
                print('drop raw', stage, run((base / 'steps' / stage / 'tests/verify.py').resolve(), cwd=td)[0])
audit(18)
