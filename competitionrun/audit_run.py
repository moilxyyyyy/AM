"""Replay fixed public evidence. Never loads a model or assigns fact labels."""
import sys,math,re
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT/'competitiondiag'))
import precheck as prep
from panel import A,D,P,audit,need,read,lines,digest
from score_core import verify_trace
from run_local import publish,stamp

BASE='9176be466e5aba012090168f70ceec3b8770e26f'
PREP='e95dd57c2af888bfcea770049bde74026cfbb633'
PANEL=A/'memory_competition_01_prep3'
MAN='773b0cd32c98ee37f798056860d8d18bb64952709beced8007f7a589988fded5'
STEPS=('plan','pilot','rest')
LIMIT=(0,16,96)
COPY=('blind.jsonl','plan.json')
MOUNT=audit.MOUNTS['TRI']
CODE=('TASK.md','audit_run.py','stage_comp.py','blind_tri.py','execute.sh','deliver.sh','tests.py','CPU_TESTS.txt')

def source(tok=None):
    need(digest(PANEL/'MANIFEST.sha256')==MAN,'PIN_PANEL')
    prep.prior()
    need(prep.replay(PANEL,PREP,tok)=='WAIT_TEXT_REVIEW','PREP3')
    pairs=read(PANEL/'pairs.json')
    plan=read(PANEL/'plan.json')
    ids=[r['id'] for r in plan['rows']]
    need(len(set(ids))==len(ids)==96 and len(pairs)==48,'COVER')
    need([p['seq'] for p in pairs]==[s for s in (4,7,12,14,20,23,25,33,35,42,45,50) for _ in range(4)],'SOURCES')
    positions=read(PANEL/'positions.json')['rows']
    slices={}
    for n,(p,pos) in enumerate(zip(pairs,positions,strict=True)):
        i=p['id']
        need(set(ids[2*n:2*n+2])=={i,p['neutral']} and pos['exact'],'PAIRS')
        for c in plan['rows'][2*n:2*n+2]:
            ctrl=c['id']==i
            for k,(lo,hi) in zip(p['edits'],pos['ranges'][int(not ctrl)],strict=True):
                v=c['prefix'][lo:hi]
                need(slices.setdefault((ctrl,k),v)==v,'PLACEMENT')
            if ctrl:
                ref=read(P/'TRI'/(i+'.json'))
                verify_trace(ref,c,tok=tok)
                nat=read(D/'runs'/(i+'.json'))['natural']
                need((ref['tokens'][0],ref['texts'][0])==(nat['tokens'],nat['text']),'HISTORY')
    need(len(slices)==102,'SEGMENTS')
    return plan

def context(pin):
    need(re.fullmatch('[a-f0-9]{40}',pin) and pin!=BASE,'DOC')
    return dict(doc=pin,base=BASE,prep=PREP,manifest=MAN,
        code={k:digest(HERE/k) for k in CODE},
        packages=read(PANEL/'report.json')['packages'],assets=digest(D/'assets.json'),
        pairs=digest(PANEL/'pairs.json'),pilot=[4,7],counts=list(LIMIT),
        semantic='NOT_ASSESSED',natural_single='NOT_ESTIMABLE')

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
    plan=read(PANEL/'plan.json')
    ids=[c['id'] for c in plan['rows']]
    names=payload(ids,j)+[s+'.lock' for s in STEPS[:j+1-int(seal)]]
    exact_files(d,names+(['MANIFEST.sha256'] if final else []))
    if final:need((d/'MANIFEST.sha256').read_bytes()==manifest(d,names),'MANIFEST')
    need(all(digest(d/k)==digest(PANEL/k) for k in COPY),'INPUT')
    need(read(d/'context.json')==context(pin),'CONTEXT')
    if rows is not None:
        need(not rows.is_symlink() and {x.name for x in rows.iterdir()}==set(ids[:LIMIT[j]]) and
             all(x.is_dir() and not x.is_symlink() for x in rows.iterdir()),'PRIVATE')
    if tok is not None:
        audit.validate_plan(plan,'TRI',{b['id']:(b,) for b in lines(d/'blind.jsonl')},tok)
    ctrl={p['id'] for p in read(PANEL/'pairs.json')}
    last=None
    texts={}
    for h in range(1,j+1):
        s=read(d/(STEPS[h]+'.json'))
        session(s,STEPS[h],ids[LIMIT[h-1]:LIMIT[h]],last)
        last=s
    for c in plan['rows'][:LIMIT[j]]:
        i=c['id']
        r=read(d/'runs'/(i+'.json'))
        ref=read(P/'TRI'/(i+'.json')) if i in ctrl else None
        verify_trace(r,c,ref,tok,rows/i if rows is not None else None)
        y=r['tokens'][0]
        prefix=tuple(y[:(y+[2]).index(2)])
        need((prefix or r['texts'][0]=='') and texts.setdefault(prefix,r['texts'][0])==r['texts'][0],'TEXT_CONFLICT')
    for h in range(j+1):
        f=d/(STEPS[h]+'.lock')
        value=lock(d,ids,h,pin)
        if seal and h==j:publish(f,value)
        need(read(f)==value,'LOCK')
    return [LIMIT[j]//2,LIMIT[j],64*LIMIT[j]]

def public(d,pin):
    source()
    return verify(d,'rest',pin,final=True)

if __name__=='__main__':
    need(not sys.flags.optimize and len(sys.argv)==3,'ARGS')
    print('PUBLIC pairs/requests/rounds',public(Path(sys.argv[1]),sys.argv[2]))
