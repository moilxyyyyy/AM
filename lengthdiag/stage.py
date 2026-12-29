"""Run in a dedicated clean checkout. Each invocation advances exactly one state."""
import os,sys,subprocess,importlib.metadata
from pathlib import Path
import json
from inspect_run import validate as verify,v,ROOT,STEPS,HERE,MOUNTS,OLD,need,read,digest,stimuli

BASE='929535c60005fcaac786c6f4fa2d8371fe045306'

def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip()

def dispatch(phase,step,w,assets,cards):
    def worker(arm,device):
        name=phase+'-'+step+'-'+arm
        with (w/'logs'/(name+'.log')).open('x') as f:
            return subprocess.Popen([sys.executable,'-B','-u',str(HERE/'produce.py'),phase,step,arm,str(w),str(assets)],
                                    stdout=f,stderr=subprocess.STDOUT,env=dict(os.environ,CUDA_VISIBLE_DEVICES=device))
    x,y=cards if step!='plan' else ('','')
    if step!='plan':need(x.isdigit() and y.isdigit(),'DEVICE')
    schedule=[[('TRI',x)]]
    if phase=='evidence':
        if x==y:schedule.append([('AR',y)])
        else:schedule[0].append(('AR',y))
    for batch in schedule:
        ps=[worker(arm,dev) for arm,dev in batch]
        codes=[p.wait() for p in ps]
        need(not any(codes),'WORKER:'+str(codes))

def guard_next(w,step,commit):
    n=STEPS.index(step)
    need((w/'code').read_text().strip()==commit,'PIN')
    need(not (w/'logs'/(step+'.started')).exists() and not (w/(step+'.lock')).exists(),'REPEATED_STAGE')
    if n:
        verify(w,STEPS[n-1])
    if step.startswith('length-'):
        need(not (w/'evidence').exists(),'EARLY_CHOICE')

def main(step,directory,models,commit,gpu0='0',gpu1='1'):
    w,a=Path(directory).resolve(),Path(models).resolve()
    need(sys.version_info[:2]==(3,11) and sys.flags.optimize==0,'PYTHON')
    need(Path.cwd()==ROOT and not w.is_relative_to(ROOT) and a.is_dir(),'ROOT')
    need(git('rev-parse','HEAD')==commit and git('status','--porcelain')=='','CHECKOUT')
    git('merge-base','--is-ancestor',BASE,commit)
    files=git('diff','--name-only',BASE,commit).splitlines()
    need(files and all(p.startswith('lengthdiag/') for p in files),'SCOPE')
    os.environ.update(PYTHONPATH=str(ROOT/'gmem_research/src'),CUDA_VISIBLE_DEVICES='',PYTHONDONTWRITEBYTECODE='1',
                      HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false',
                      OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='2',WANDB_DISABLED='true',SWANLAB_MODE='disabled')
    sys.path.insert(0,str(ROOT/'gmem_research/src'))
    n=STEPS.index(step)
    phase,state=step.split('-')
    if n==0:
        w.mkdir()
        (w/'logs').mkdir()
        (w/'code').write_text(commit+'\n')
        env={name:importlib.metadata.version(name) for name in ['torch','peft','transformers','tokenizers','numpy','safetensors']}
        (w/'logs/packages.json').write_text(json.dumps(env))
        need(env==dict(x.split() for x in (OLD/'proof/packages.txt').read_text().splitlines()),'ENV')
        inv=v.asset_check(ROOT,a)
        need(inv==read(OLD/'proof/assets.json')['verified_assets'],'ASSETS')
        (w/'assets.json').write_text(json.dumps(inv))
    guard_next(w,step,commit)
    with (w/'logs'/(step+'.started')).open('x') as f:
        f.write(commit+'\n')
    if state=='plan':
        if phase=='evidence':
            need(v.asset_check(ROOT,a)==read(w/'assets.json'),'ASSETS_BEFORE_CHOICE')
        from material import build
        build(w,phase)
        stimuli(w/phase,phase)
    dispatch(phase,state,w,a,(gpu0,gpu1))
    verify(w,step,a,seal=True)
    verify(w,step)
    print('PASS',step)

if __name__=='__main__':
    main(*sys.argv[1:])
