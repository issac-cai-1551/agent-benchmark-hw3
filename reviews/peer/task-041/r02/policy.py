import json,subprocess,tempfile,shutil
from pathlib import Path
src=Path('results/task-041/run-001/revision/workspace')
for key in ('precedence_order','default_fallback'):
    with tempfile.TemporaryDirectory() as d:
        shutil.copytree(src,d,dirs_exist_ok=True)
        path=Path(d)/'effective_policy.json'
        policy=json.loads(path.read_text())
        assert policy[key]==json.loads((src/'gateway_policy.json').read_text())[key]
        del policy[key]
        path.write_text(json.dumps(policy))
        r=subprocess.run(['python3','-I',Path('tasks/task-041/steps/revision/tests/verify.py').resolve()],cwd=d,text=True,capture_output=True,timeout=30)
        print(key,r.returncode,r.stdout.strip(),r.stderr)
