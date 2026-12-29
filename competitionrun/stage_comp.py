"""Single-use stages. Parent process performs validation without GPU visibility."""
import hashlib,os,shutil,subprocess,sys,re
from pathlib import Path
import audit_run as ar
from audit_run import (need,read,lines,digest,prep,publish,STEPS,BASE,HERE,ROOT,
                       PANEL,COPY,verify,context,audit,D)

ASSETS=Path('/data/lxy/agent_memory')
WORK=ASSETS/'.local_runs/memory_competition_01'
RESULT=ROOT/'experiment_artifacts/memory_competition_01'

PREVIOUS='09535e7f9be420102bbeaeacd263ae23d4108eaf'
RUNTIME={'competitionrun/'+name for name in ('execute.sh','deliver.sh','stage_comp.py','blind_tri.py')}

def revision(ref,pin,git=prep.git):
    """Accept an audited local runtime patch on top of the published reference."""
    need(all(re.fullmatch('[a-f0-9]{40}',x) for x in (ref,pin)),'REV_ID')
    need(git('rev-parse','HEAD')==pin and git('rev-list','--parents','-n','1',ref)==ref+' '+PREVIOUS,'REF')
    if ref!=pin:
        need(git('merge-base',ref,pin)==ref and not git('rev-list','--merges',ref+'..'+pin),'ANCESTRY')
        paths=set(git('log','--format=','--no-renames','--name-only',ref+'..'+pin).split())
        need(paths<=RUNTIME,'RUNTIME_SCOPE')
    need(set(git('diff','--name-status',BASE,pin).splitlines())==
         {'A\tcompetitionrun/'+k for k in ar.CODE},'CHECKOUT')

def checkout(pin):
    need(ROOT==Path('/data/lxy/agent_memory_competition01')==Path.cwd() and
         not sys.flags.optimize and sys.version_info[:2]==(3,11) and
         os.environ['CUDA_VISIBLE_DEVICES']=='' and os.environ['HF_HUB_OFFLINE']=='1' and
         os.environ['TRANSFORMERS_OFFLINE']=='1' and WORK.resolve()==WORK,'ENV')
    revision(os.environ['REF'],pin)
    need(not prep.git('status','--porcelain'),'DIRTY')
    need(os.environ['TASK_SHA']==digest(HERE/'TASK.md'),'TASK')
    prep.packages()

def select_gpu(spec,previous=None):
    """Use one authorized A100. Query memory only, never processes or utilization."""
    allowed=spec.split(',')
    need(all(re.fullmatch(r'0|[1-9][0-9]*',v) for v in allowed),'G0')
    if previous is not None:
        index=str(previous['device'])
        need(index in allowed,'GPU_CHANGE')
        allowed=[index]
    options=[]
    for index in dict.fromkeys(allowed):
        try:
            raw=subprocess.check_output(['nvidia-smi','-i',index,
                '--query-gpu=uuid,name,memory.free','--format=csv,noheader,nounits'],text=True)
            uid,name,free=map(str.strip,raw.strip().split(','))
            free=int(free)
        except (subprocess.CalledProcessError,ValueError):
            print('GPU_QUERY_FAILED',index,flush=True)
            continue
        if not re.fullmatch(r'GPU-[a-fA-F0-9-]{36}',uid) or 'A100' not in name:
            continue
        if previous is not None:
            need(previous['gpu_hash']==hashlib.sha256(uid.encode()).hexdigest(),'GPU_CHANGE')
        if free>0:
            options.append((free,index,uid))
    need(options,'NO_USABLE_A100')
    free,index,uid=max(options,key=lambda x:x[0])
    print('SHARED_A100',index,'free_MiB',free,flush=True)
    return index,uid

def begin(w,step,pin):
    if step=='plan':
        w.mkdir()
        for name in ('public','public/runs','rows','logs'):(w/name).mkdir()
        (w/'code').write_text(pin+'\n')
    need((w/'code').read_text()==pin+'\n' and not (w/'public'/(step+'.lock')).exists(),'REPEAT')
    with (w/'logs'/(step+'.started')).open('x') as f:f.write(pin+'\n')

def build(d,pin):
    for k in COPY:shutil.copyfile(PANEL/k,d/k)
    publish(d/'context.json',context(pin))

def local_assets():
    need(audit.asset_check(ROOT,ASSETS)==read(D/'assets.json'),'ASSETS')
    from transformers import AutoTokenizer
    tok=AutoTokenizer.from_pretrained(str(ASSETS/'models/iLLaDA-8B-Instruct'),
        local_files_only=True,trust_remote_code=True,use_fast=True)
    need(tok.is_fast,'FAST')
    return tok

def export(d,result,pin):
    verify(d,'rest',pin)
    names=ar.payload([c['id'] for c in read(PANEL/'plan.json')['rows']],2)+[k+'.lock' for k in STEPS]
    result.mkdir()
    (result/'runs').mkdir()
    for k in names:
        shutil.copyfile(d/k,result/k)
        need(digest(d/k)==digest(result/k),'COPY')
    with (result/'MANIFEST.sha256').open('xb') as f:f.write(ar.manifest(result,names))
    return verify(result,'rest',pin,final=True)

def main(step):
    pin=os.environ['DOC']
    w=WORK
    d=w/'public'
    rows=w/'rows'
    need(step in (*STEPS,'export'),'STAGE')
    checkout(pin)
    begin(w,step,pin)
    if step=='plan':
        need(shutil.disk_usage(w).free>=10*2**30,'SPACE')
        # Independent local renderer and enumeration on the fixed, read-only input.
        tok=local_assets()
        ar.source(tok)
        build(d,pin)
    else:
        prev={'pilot':'plan','rest':'pilot','export':'rest'}[step]
        ar.source()
        verify(d,prev,pin)
        tok=local_assets()
        if step=='export':
            verify(d,prev,pin,tok=tok,rows=rows)
            checkout(pin)
            print('EXPORT',export(d,RESULT,pin),digest(RESULT/'MANIFEST.sha256'))
            return
        if step=='rest':
            # Re-check local pilot rows before authorizing any further forward.
            verify(d,'pilot',pin,tok=tok,rows=rows)
        previous=read(d/'pilot.json') if step=='rest' else None
        index,uid=select_gpu(os.environ['G0'],previous)
        fingerprint=hashlib.sha256(uid.encode()).hexdigest()
        checkout(pin)
        with (w/'logs'/(step+'.log')).open('x') as f:
            subprocess.run([sys.executable,'-B','-u',str(HERE/'blind_tri.py'),step,str(w),str(ASSETS)],
                stdout=f,stderr=subprocess.STDOUT,check=True,env=dict(os.environ,
                CUDA_VISIBLE_DEVICES=uid,G0=index,BLIND_SHA=digest(PANEL/'blind.jsonl'),
                PLAN_SHA=digest(PANEL/'plan.json'),PRIOR_LOCK=digest(d/(prev+'.lock'))))
        rec=read(d/(step+'.json'))
        need(rec['gpu_hash']==fingerprint and rec['device']==int(index),'DEVICE')
    checkout(pin)
    counts=verify(d,step,pin,tok=tok,rows=rows,seal=True)
    need(verify(d,step,pin)==counts,'PUBLIC')
    print('PASS',step,'pairs/requests/rounds',counts,'lock',digest(d/(step+'.lock')))

if __name__=='__main__':main(*sys.argv[1:])
