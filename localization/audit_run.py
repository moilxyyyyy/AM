"""Replay fixed public evidence. Never loads a model or assigns fact labels."""
import sys,math,re
from pathlib import Path

import subprocess,importlib.metadata
from design import (A,D,BASE,SENT,HERE,ROOT,PREV,read,need,lines,digest,stamp,audit,panel,positions,make_plan,compact)
sys.path.insert(0,str(ROOT/'competitiondiag'))
from score_core import verify_trace
from run_local import publish

STEPS=('plan','pilot','rest')
LIMIT=(0,26,242)
COPY=('blind.jsonl','plan.json','positions.json')
MOUNT=audit.MOUNTS['TRI']
CODE=('TASK.md','design.py','evidence.tsv','audit_run.py','stage_comp.py','blind_tri.py','execute.sh','deliver.sh',
      'score.py','second.py','tests.py','CPU_TESTS.txt')
PANEL_SHA='08b70ff19c8c3c636640c33be5ff417c10a502628a1e6e959de3d33d013fe696'

def source():
    jobs,keys=panel()
    need(stamp([jobs,keys])==PANEL_SHA,'DESIGN_DIGEST')
    return jobs,keys

def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip()

def packages(check=True):
    data=dict(x.split() for x in (A/'memory_layers_01/proof/packages.txt').read_text().splitlines())
    if check:need(len(data)==6 and all(importlib.metadata.version(k)==v for k,v in data.items()),'PACKAGES')
    return data

def context(pin):
    need(re.fullmatch('[a-f0-9]{40}',pin) and pin!=BASE,'DOC')
    return dict(doc=pin,base=BASE,panel=PANEL_SHA,code={k:digest(HERE/k) for k in CODE},
        packages=packages(False),assets=digest(D/'assets.json'),pilot=[1,5],sentinels=SENT,counts=list(LIMIT),
        semantic='NOT_ASSESSED',natural_single='NOT_ESTIMABLE')

def materialize(d,pin,tok):
    jobs,keys=source()
    plan=make_plan(tok,jobs)
    rows=positions(jobs,keys,plan,tok)
    with (d/'blind.jsonl').open('xb') as f:
        for r in jobs:f.write((compact(r)+'\n').encode())
    publish(d/'plan.json',plan)
    publish(d/'positions.json',rows)
    publish(d/'context.json',context(pin))

def payload(ids,j):
    return [*COPY,'context.json']+[s+'.json' for s in STEPS[1:j+1]]+[
        'runs/'+i+'.json' for i in ids[:LIMIT[j]]]

def lock(d,ids,j,pin):
    return dict(doc=pin,stage=STEPS[j],ids=ids[:LIMIT[j]],forwards=64*LIMIT[j],
        private_rows=64*LIMIT[j],previous=digest(d/(STEPS[j-1]+'.lock')) if j else None,
        files={k:digest(d/k) for k in sorted(payload(ids,j))})

def session(s,step,ids,last):
    need(set(s)==set('stage ids mount exit_mount layers device name gpu_hash start end peak forwards'.split()),'SESSION')
    need(s['stage']==step and s['ids']==ids and s['forwards']==len(ids)*64,'SESSION_IDS')
    need(s['mount']==s['exit_mount']==MOUNT and s['layers']==224,'SESSION_MOUNT')
    need(audit.natural(s['device']) and audit.sha(s['gpu_hash']) and
         re.fullmatch(r'NVIDIA A100[A-Za-z0-9. -]*',s['name']) and
         audit.natural(s['peak']) and s['peak']>0,'DEVICE')
    need(all(type(s[t]) in (float,int) and math.isfinite(s[t]) for t in ('start','end'))
         and 0<s['start']<s['end'],'CLOCK')
    if last:
        need(all(s[k]==last[k] for k in ['device','name','gpu_hash']) and s['start']>=last['end'],'GPU_CHANGE')

def exact_files(d,expected):
    need(d.is_dir() and not d.is_symlink(),'DIR')
    paths=list(d.rglob('*'))
    need(all(not p.is_symlink() and (p.is_file() or p.is_dir()) for p in paths),'LINK')
    need({p.relative_to(d).as_posix() for p in paths}==set(expected)|{'runs'},'SCOPE')

def manifest(d,names):
    return ''.join(digest(d/k)+'  '+k+'\n' for k in sorted(names)).encode()

def verify(d,step,pin,*,tok=None,rows=None,seal=False,final=False):
    # The caller verifies source() first. Sealing is allowed only on private evidence.
    j=STEPS.index(step)
    need(not (final and (j!=2 or seal)) and (not seal or (tok is not None and rows is not None)),'MODE')
    plan=read(d/'plan.json')
    ids=[c['id'] for c in plan['rows']]
    names=payload(ids,j)+[s+'.lock' for s in STEPS[:j+1-int(seal)]]
    exact_files(d,names+(['MANIFEST.sha256'] if final else []))
    if final:need((d/'MANIFEST.sha256').read_bytes()==manifest(d,names),'MANIFEST')
    jobs,keys=source()
    need((d/'blind.jsonl').read_bytes()==''.join(compact(z)+'\n' for z in jobs).encode(),'INPUT')
    need(read(d/'positions.json')==positions(jobs,keys,plan,tok),'POSITION')
    need(read(d/'context.json')==context(pin),'CONTEXT')
    if rows is not None:
        need(not rows.is_symlink() and {x.name for x in rows.iterdir()}==set(ids[:LIMIT[j]]) and
             all(x.is_dir() and not x.is_symlink() for x in rows.iterdir()),'PRIVATE')
    ctrl=set(SENT)
    last=None
    texts={}
    for h in range(1,j+1):
        s=read(d/(STEPS[h]+'.json'))
        session(s,STEPS[h],ids[LIMIT[h-1]:LIMIT[h]],last)
        last=s
    for c in plan['rows'][:LIMIT[j]]:
        i=c['id']
        r=read(d/'runs'/(i+'.json'))
        ref=read(PREV/'runs'/(i+'.json')) if i in ctrl else None
        verify_trace(r,c,ref,tok,rows/i if rows is not None else None)
        y=r['tokens'][0]
        prefix=tuple(y[:(y+[2]).index(2)])
        need((prefix or r['texts'][0]=='') and texts.setdefault(prefix,r['texts'][0])==r['texts'][0],'TEXT_CONFLICT')
    for h in range(j+1):
        f=d/(STEPS[h]+'.lock')
        value=lock(d,ids,h,pin)
        if seal and h==j:publish(f,value)
        need(read(f)==value,'LOCK')
    return [max(0,LIMIT[j]-2)//3,LIMIT[j],64*LIMIT[j]]

def public(d,pin):
    source()
    return verify(d,'rest',pin,final=True)

if __name__=='__main__':
    need(not sys.flags.optimize and len(sys.argv)==3,'ARGS')
    print('PUBLIC triples/requests/rounds',public(Path(sys.argv[1]),sys.argv[2]))
