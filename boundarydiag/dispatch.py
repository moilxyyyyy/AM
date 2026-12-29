"""One guarded stage at a time. No interpretation of outcomes."""
import os,sys,shutil,json,subprocess,importlib.metadata
from pathlib import Path
import numpy as np
from history import D,PLAN,ROOT,OLD,read,lines,need,stamp,digest,parent,selections
from audit_boundary import STEPS,verify,manifest,public
BASE='5a24d9a15c7cf039d26b7ba12486727beaa5fc9f'
HERE=Path(__file__).resolve().parent


def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip()


def build(w):
    shutil.copyfile(D/'assets.json',w/'assets.json')
    shutil.copyfile(D/'length/input.jsonl',w/'blind.jsonl')
    shutil.copyfile(PLAN,w/'plan.json')
    states=[]
    for c in read(PLAN)['rows']:
        i=c['id']
        x=c['prefix']+c['headers'][0]+[5]*96
        rounds=read(D/'length/TRI'/(i+'.json'))['natural']['rounds']
        for t in range(48):
            for q,j,_ in rounds[t]['rank'][:2 if t<32 else 1]:
                x[q]=j
        states.append(dict(id=i,slot=x[-96:]))
    (w/'states.json').write_text(json.dumps(states))


def precision(archive):
    out=[]
    for item in selections():
        p=archive/'evidence'/item['arm']/item['id']/'1.f32'
        a=np.fromfile(p,dtype='<f4')
        need(digest(p)==item['row'] and np.isfinite(a).all(),'HIST_ROW')
        s=a[item['letters']].tolist()
        out.append(dict(arm=item['arm'],id=item['id'],row=digest(p),scores=s,ties=s.count(max(s)),
                        gap=sorted(s)[-1]-sorted(s)[-2],aligned=int((a.view('<u4')&65535==0).sum())))
    return out


def guard(w,step,pin):
    need((w/'code').read_text()==pin+'\n','CODE')
    need(not (w/'logs'/(step+'.started')).exists() and not (w/(step+'.lock')).exists(),'REPEAT')
    i=STEPS.index(step)
    if i:verify(w,STEPS[i-1],pin)
    with (w/'logs'/(step+'.started')).open('x') as f:f.write(pin+'\n')


def main(step,directory,models,pin,gpu):
    w,a=Path(directory).resolve(),Path(models).resolve()
    archive=a/'.local_runs/memory_length_evidence_01/rows'
    need(sys.version_info[:2]==(3,11) and not sys.flags.optimize and Path.cwd()==ROOT
         and not w.is_relative_to(ROOT) and archive.is_dir() and gpu.isdigit(),'ENV')
    need(git('rev-parse','HEAD')==pin and git('rev-parse','HEAD^')==BASE and not git('status','--porcelain')
         and all(f.startswith('boundarydiag/') for f in git('diff','--name-only',BASE,pin).splitlines()),'CHECKOUT')
    if step=='plan':
        w.mkdir()
        for x in ['logs','rows','runs']:(w/x).mkdir()
        (w/'code').write_text(pin+'\n')
    guard(w,step,pin)
    env=dict(x.split() for x in (OLD/'proof/packages.txt').read_text().splitlines())
    need(len(env)==6 and all(importlib.metadata.version(k)==v for k,v in env.items()),'PACKAGES')
    if step=='plan':
        parent()
        build(w)
        (w/'precision.json').write_text(json.dumps(precision(archive)))
    else:
        with (w/'logs'/(step+'.log')).open('x') as f:
            subprocess.run([sys.executable,'-B','-u',str(HERE/'worker_gpu.py'),step,str(w),str(a)],
                env=dict(os.environ,CUDA_VISIBLE_DEVICES=gpu),stdout=f,stderr=subprocess.STDOUT,check=True)
    local=verify(w,step,pin,a,archive,True)
    need(local==verify(w,step,pin),'LOCAL_PUBLIC')
    print('PASS',step,local,digest(w/(step+'.lock')))


def export(w,d,pin):
    verify(w,'rest',pin)
    d.mkdir()
    (d/'runs').mkdir()
    with (d/'MANIFEST.sha256').open('x') as f:
        for name in sorted(list(manifest(w,2))+[s+'.lock' for s in STEPS]):
            shutil.copyfile(w/name,d/name)
            f.write(digest(d/name)+'  '+name+'\n')
    print('export',public(d,pin))


if __name__=='__main__':
    if sys.argv[1]=='export':export(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4])
    else:main(*sys.argv[1:])
