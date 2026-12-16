import os,json,time,subprocess,hashlib,sys,yaml,importlib.metadata
from pathlib import Path
import minisweagent
from minisweagent.agents.default import DefaultAgent
from minisweagent.environments.docker import DockerEnvironment
from minisweagent.models.litellm_model import LitellmModel

root=Path.cwd()
task=root/'tasks/task-029'
dest=root/'results/task-029'/sys.argv[1]
if not (dest/'result.json').is_file() or (dest/'trace.jsonl').exists():
    raise SystemExit('Initialize a fresh run first')
if minisweagent.__version__ != '2.4.6':
    raise SystemExit('Expected mini-swe-agent 2.4.6')
name='deepseek-v4.1-flash-1214'
raw=Path(minisweagent.__file__).parent/'config/mini.yaml'
base=yaml.safe_load(raw.read_text())
base['agent'].pop('mode',None)
base['agent']['cost_limit']=0
os.environ['OPENAI_API_KEY']=os.environ['BAILIAN_API_KEY']
os.environ['OPENAI_API_BASE']=os.environ['BAILIAN_BASE_URL'].rstrip('/')
base['model']['model_kwargs']=dict(extra_body=dict(enable_thinking=True,reasoning_effort='high'),timeout=150,num_retries=1)
model=LitellmModel(model_name='openai/'+name,cost_tracking='ignore_errors',**base['model'])
def read(p):return json.loads(p.read_text())
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
cfg=read(dest/'config.json')
result=read(dest/'result.json')
image='hw3-task029:v1'
cfg.update(agent='mini-swe-agent',agent_version='2.4.6',agent_commit='a83fcae82d2a08f0ee0c688f9d137b3566c097f8',model=name,provider='Bailian',reasoning='high',enable_thinking=True,tools=['bash'],network=False,context_mode='replay',token_limit='provider default',environment_digest=subprocess.check_output(['docker','image','inspect',image,'--format','{{.Id}}'],text=True).strip(),system_prompt_sha256=hashlib.sha256(base['agent']['system_template'].encode()).hexdigest(),template_sha256=sha(raw),litellm=importlib.metadata.version('litellm'),course_notice='provisional group baseline')
save(dest/'config.json',cfg)
result.update(task_commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),runner='mini-docker',input_tokens=0,output_tokens=0,duration_sec=0)
save(dest/'result.json',result)
env=DockerEnvironment(image=image,cwd='/work',run_args=['--rm','--network=none'],**base['environment'])
history=[]
print('started',minisweagent.__version__,flush=True)
class Replay(DefaultAgent):
    def add_messages(self,*msgs):
        if not self.messages and history:
            msgs=(msgs[0],*history,msgs[-1])
        return super().add_messages(*msgs)
try:
 for part in result['stages']:
    key=part['name']
    dst=dest/key
    step=task/'steps'/key
    budget=cfg['budgets'][key]
    agent=Replay(model,env,**(base['agent']|dict(step_limit=budget['max_steps'],wall_time_limit_seconds=budget['timeout_sec'],output_path=Path('runs')/(sys.argv[1]+'-'+key+'.json'))))
    start=time.monotonic()
    exitinfo=agent.run(task=(step/'instruction.md').read_text())
    elapsed=round(time.monotonic()-start,3)
    fresh=[agent.messages[0]]+agent.messages[1+len(history):]
    with (dest/'trace.jsonl').open('a') as f:
        for m in fresh:
            response=m.get('extra',{}).get('response') or {}
            usage=response.get('usage') or {}
            result['input_tokens']+=usage.get('prompt_tokens') or 0
            result['output_tokens']+=usage.get('completion_tokens') or 0
            public={k:m[k] for k in ('role','content','tool_calls','tool_call_id') if k in m}
            print(json.dumps(dict(stage=key,message=public,usage=usage,model=response.get('model'),id=response.get('id')),ensure_ascii=False),file=f)
    history=agent.messages[1:-1]
    if history and history[-1]['role']=='assistant' and history[-1].get('tool_calls'):
        history=history[:-1]
    work=dst/'workspace'
    work.mkdir()
    subprocess.run(['docker','cp',env.container_id+':/work/.',str(work)],check=True)
    assert not any(p.is_symlink() for p in work.rglob('*'))
    save(dst/'snapshot.json',{str(p.relative_to(work)):sha(p) for p in work.rglob('*') if p.is_file()})
    grade=subprocess.run([sys.executable,'-I',step/'tests/verify.py'],cwd=work,capture_output=True,text=True)
    assert grade.returncode in (0,1) and not grade.stderr
    with (dest/'verifier.txt').open('a') as f: print(key,grade.returncode,grade.stdout.strip(),file=f)
    status='PASS' if grade.returncode==0 else 'FAIL'
    if exitinfo['exit_status'] in ('LimitsExceeded','TimeExceeded'):status='TIMEOUT'
    part.update(status=status,reward=int(status=='PASS'),exit_status=exitinfo['exit_status'],calls=agent.n_calls,duration_sec=elapsed)
    result.update(status=status,reward=part['reward'],duration_sec=round(result['duration_sec']+elapsed,3))
    save(dest/'result.json',result)
    print(part,flush=True)
finally:
 env.cleanup()

