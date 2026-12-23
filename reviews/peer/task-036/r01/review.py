"""Run only in an isolated, read-only checkout with writable /tmp."""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

# Output file, path, wrong value, immutable input, key to remove
cases = {
    36: ('decisions', 'T03.status', 'APPLIED', 'security_policy', 'p0_redlines.0.blocked_public_ports'),
    37: ('promo_audit', 'SKU-001.final_price', 751, 'pricing_policy', 'rules'),
    38: ('change_audit', 'CR-02.prod.reasons', [], 'precedence_policy', 'security_hotfix_exception'),
    39: ('request_decisions', 'REQ-1.reasons', [], 'scheduling_rules', 'constraints'),
    40: ('compliance_audit', 'request_decisions.DR-2.status', 'APPROVED', 'privacy_policy', 'banned_fields'),
    41: ('conflict_report', 'Q15.winner', 'R10', 'gateway_policy', 'region_caps'),
    42: ('policy_overrides', 'M2_PREEMPT_LOADED.status', 'APPROVED', 'dispatch_policy', 'order_tier_rank'),
}

def read(p):
    return json.loads(p.read_bytes())

def grade(mode):
    proc = subprocess.run([sys.executable, '-I', verifier], cwd=work,
                          capture_output=True, text=True, timeout=30)
    print(json.dumps(dict(task=name, stage=stage, mode=mode, rc=proc.returncode,
                          checks=json.loads(proc.stdout), stderr=proc.stderr, **details)))
    assert not proc.stderr and proc.returncode in (0, 1)
    return proc.returncode

def replace(path, key, value=None):
    obj = read(path)
    parent = obj
    *keys, leaf = key.split('.')
    for k in keys:
        parent = parent[int(k) if k.isdigit() else k]
    if value is None:
        del parent[leaf]
    else:
        assert parent[leaf] != value or type(parent[leaf]) is not type(value)
        parent[leaf] = value
    path.write_text(json.dumps(obj, ensure_ascii=False))

for n, (output, key, bad, policy, removed) in cases.items():
    name = f'task-{n:03}'
    task = Path('tasks') / name
    run = Path('results') / name / 'run-001'
    result = read(run/'result.json')
    meta = read(task/'validation/metadata.json')
    config = read(run/'config.json')
    trace = [json.loads(line) for line in (run/'trace.jsonl').read_text().splitlines()]
    steps = tomllib.loads((task/'task.toml').read_text())['steps']
    assert [s['name'] for s in steps] == [s['name'] for s in result['stages']]
    for step, s in zip(steps, result['stages']):
        stage = step['name']
        verifier = (task/'steps'/stage/'tests/verify.py').resolve()
        src = run/stage/'workspace'
        snap = read(run/s['snapshot_path'])
        assert snap == {str(p.relative_to(src)): hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in src.rglob('*') if p.is_file()}
        for p in (task/'environment/workspace').iterdir():
            if p.name != 'gateway_engine.py':
                assert (src/p.name).read_bytes() == p.read_bytes()
        budget = config['budgets'][stage]
        assert budget['max_steps'] == meta['budgets'][stage]['max_steps'] >= s['calls']
        assert budget['timeout_sec'] == step['agent']['timeout_sec'] >= s['duration_sec']
        lines = [i for i, row in enumerate(trace, 1) if row['stage'] == stage]
        messages = [trace[i-1]['message'] for i in lines]
        instruction = (task/'steps'/stage/'instruction.md').read_text().strip()
        assert any(instruction in str(m.get('content')) for m in messages if m['role']=='user')
        assert sum(m['role']=='assistant' for m in messages) == s['calls']
        details = dict(files=len(snap), lines=[min(lines), max(lines)], calls=s['calls'],
                       seconds=s['duration_sec'], budget=budget, original=s['status'])
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)/'work'
            shutil.copytree(src, work)
            assert grade('replay') == 0
            if stage == steps[-1]['name']:
                path = work/(output+'.json')
                obj = read(path)
                path.write_text(json.dumps(dict(reversed(list(obj.items()))), separators=(',', ':')))
                assert grade('equivalent') == 0
                replace(path, key, bad)
                assert grade('wrong_decision') == 1
                shutil.copyfile(src/path.name, path)
                types = {38: ('effective_deployments', 'dev.checkout.frozen', 0),
                         39: ('hours_summary', 'D01.night_shifts', True),
                         42: ('route_utilization', 'R1.remaining_units', False)}
                if n in types:
                    file, field, value = types[n]
                    target = work/(file+'.json')
                    replace(target, field, value)
                    grade('wrong_type')
                    shutil.copyfile(src/target.name, target)
            replace(work/(policy+'.json'), removed)
            grade('source_deleted')
