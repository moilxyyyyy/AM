"""Single-use stages. Parent process performs validation without GPU visibility."""
import hashlib,os,shutil,subprocess,sys,re
from pathlib import Path
import audit_run as ar
from audit_run import (need,read,lines,digest,prep,publish,STEPS,BASE,HERE,ROOT,
                       PANEL,COPY,verify,context,audit,D)

ASSETS=Path('/data/lxy/agent_memory')
WORK=ASSETS/'.local_runs/memory_competition_01'
RESULT=ROOT/'experiment_artifacts/memory_competition_01'

def checkout(pin):
    git=prep.git
    need(ROOT==Path('/data/lxy/agent_memory_competition01')==Path.cwd() and
         not sys.flags.optimize and sys.version_info[:2]==(3,11) and
         os.environ['CUDA_VISIBLE_DEVICES']=='' and os.environ['HF_HUB_OFFLINE']=='1' and
         os.environ['TRANSFORMERS_OFFLINE']=='1' and WORK.resolve()==WORK,'ENV')
    need(git('rev-list','--parents','-n','1','HEAD')==pin+' '+BASE and
         not git('status','--porcelain') and
         set(git('diff','--name-status',BASE,pin).splitlines())==
         {'A\tcompetitionrun/'+k for k in ar.CODE},'CHECKOUT')
    need(os.environ['TASK_SHA']==digest(HERE/'TASK.md'),'TASK')
    prep.packages()

def gpu_device(index):
    need(re.fullmatch('0|[1-9][0-9]*',index),'G0')
    def query(q):
        return subprocess.check_output(['nvidia-smi','-i',index,q,'--format=csv,noheader,nounits'],text=True).strip()
    uid,name,free=map(str.strip,query('--query-gpu=uuid,name,memory.free').split(','))
    need(re.fullmatch(r'GPU-[a-fA-F0-9-]{36}',uid) and 'A100' in name and int(free)>=24576,'FREE')
    need(not query('--query-compute-apps=pid'),'OCCUPIED')
    return uid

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
        uid=gpu_device(os.environ['G0'])
        fingerprint=hashlib.sha256(uid.encode()).hexdigest()
        if step=='rest':
            rec=read(d/'pilot.json')
            need(rec['gpu_hash']==fingerprint and rec['device']==int(os.environ['G0']),'GPU_CHANGE')
        checkout(pin)
        with (w/'logs'/(step+'.log')).open('x') as f:
            subprocess.run([sys.executable,'-B','-u',str(HERE/'blind_tri.py'),step,str(w),str(ASSETS)],
                stdout=f,stderr=subprocess.STDOUT,check=True,env=dict(os.environ,
                CUDA_VISIBLE_DEVICES=uid,BLIND_SHA=digest(PANEL/'blind.jsonl'),
                PLAN_SHA=digest(PANEL/'plan.json'),PRIOR_LOCK=digest(d/(prev+'.lock'))))
        rec=read(d/(step+'.json'))
        need(rec['gpu_hash']==fingerprint and rec['device']==int(os.environ['G0']),'DEVICE')
    checkout(pin)
    counts=verify(d,step,pin,tok=tok,rows=rows,seal=True)
    need(verify(d,step,pin)==counts,'PUBLIC')
    print('PASS',step,'pairs/requests/rounds',counts,'lock',digest(d/(step+'.lock')))

if __name__=='__main__':main(*sys.argv[1:])
