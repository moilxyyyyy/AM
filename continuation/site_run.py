"""One local run. Continuation only. No training or automatic retry."""
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
from source import (BASE,ROOT,load,STAGES,CAP,ROWS,MOUNT,stamp,need,sha,digest,encode,FROZEN,visible)
from verify import verify,manifest,lock,replay
from engine import produce
from runtime import select,local_files,publish,measure,canvas,git
from check import record
OUT=ROOT/'experiment_artifacts/memory_opening_02'
FILES={'source.py','verify.py','engine.py','site_run.py','score.py','tests.py','TASK.md','CPU_TESTS.txt','site.sh'}
ADAPT={'continuation/site_run.py','continuation/site.sh'}


def revision(ref,doc,task):
    need(all(re.fullmatch('[a-f0-9]{40}',v) for v in (ref,doc)) and
         git('rev-list','--parents','-n','1',ref)==ref+' '+BASE,'PARENT')
    need(git('rev-parse','HEAD')==doc and not git('status','--porcelain') and
         digest(HERE/'TASK.md')==task,'CHECKOUT')
    if doc!=ref:
        need(git('merge-base',ref,doc)==ref and not git('rev-list','--merges',ref+'..'+doc) and
             set(git('log','--format=','--no-renames','--name-only',ref+'..'+doc).splitlines())<=ADAPT,'ADAPT')
    need(set(git('diff','--no-renames','--name-status',BASE,doc).splitlines())==
         {'A\tcontinuation/'+s for s in FILES}, 'SCOPE')
    need({p.name for p in HERE.iterdir()}==FILES and all(p.is_file() and not p.is_symlink() for p in HERE.iterdir()),'EXTRA')


class Budget:
    def __init__(self,log,private,forward,choose):
        self.log,self.private,self.forward,self.choose=log,private,forward,choose
        self.seen=set()
        self.rows=0
        self.stage=0

    def __call__(self,r,tag,slot):
        i=r['id']
        t=int(tag[1:])
        n=len(self.seen)+1
        size=slot.count(5)
        need(n<=CAP[self.stage] and self.rows+size<=ROWS[self.stage],'BUDGET')
        need(42<=t<=64 and size==65-t and len(slot)==96 and slot[0]==int(r['key']['f']) and
             slot[25:]==[2]*71 and (tag[0]=='E' or (tag[0]=='T' and t>=43 and
             r['key']['merge42']=='0' and r['key']['T41_same']=='1')),'LIVE')
        x=r['prefix']+slot
        h=stamp(x)
        need(h not in self.seen and all(y!=slot for y,_ in r['cache'].values()),'REDUNDANT')
        publish(self.log/('%03d'%n),encode([i,tag,h]))
        self.seen.add(h)
        self.rows+=size
        z=self.forward(x)
        item=measure(r,tag,slot,z,self.choose,self.private)
        record(item,(r,tag,slot,None))
        return item


def ledger(log,items):
    expected=[encode([r['id'],m['tag'],m['state']]) for r in items for m in r['fresh']]
    paths=[log/('%03d'%n) for n in range(1,len(expected)+1)]
    need(set(log.iterdir())==set(paths) and all(p.is_file() and not p.is_symlink()
         and p.read_bytes()==b for p,b in zip(paths,expected)),'LEDGER')


def main():
    a,w=map(lambda k:Path(os.environ[k]),('A','W'))
    ref,doc,task=[os.environ[k] for k in ('REF','DOC','TASK_SHA')]
    need(not sys.flags.optimize and sys.version_info[:2]==(3,11) and os.environ['CUDA_VISIBLE_DEVICES']==''
         and os.environ['HF_HUB_OFFLINE']=='1' and os.environ['TRANSFORMERS_OFFLINE']=='1','ENV')
    need(ROOT==Path.cwd()==Path(os.environ['R']) and a.is_absolute() and
         w==a/'.local_runs/memory_opening_02' and w.resolve()==w and not OUT.exists() and
         not OUT.is_symlink() and not w.is_symlink(),'PATH')
    revision(ref,doc,task)
    rows,versions=load()
    need(all(importlib.metadata.version(k)==v for k,v in versions.items()),'PACKAGES')
    w.mkdir()
    pub,private,log=[w/k for k in ('public','rows','started')]
    for p in (pub,private,log):
        p.mkdir()
    publish(w/'code',encode([ref,doc,task,FROZEN]))
    need(shutil.disk_usage(w).free>=6*2**30,'SPACE')
    base,adapter=local_files(a)
    free,index,uid=select(os.environ['G0'])
    print('SHARED_A100',index,'free_MiB',free,'OOM possible',flush=True)
    os.environ['CUDA_VISIBLE_DEVICES']=uid
    import torch
    from peft import PeftModel
    from peft.utils import get_peft_model_state_dict
    from gmem.models.adapters import Backend
    from gmem.ab_b13.train import state_digest
    from gmem.experiment.h_explore_eval_generate import _choose
    need(torch.cuda.device_count()==1 and torch.cuda.get_device_capability(0)==(8,0),'GPU')
    name=torch.cuda.get_device_name(0)
    need('A100' in name,'DEVICE')
    backend=Backend('illada',str(base),'cuda:0').load()
    model=PeftModel.from_pretrained(backend.model,str(adapter),is_trainable=False,local_files_only=True)
    backend.model=model
    model.eval()
    def mounted():
        layers=[m for m in model.modules() if hasattr(m,'lora_A') and 'default' in m.lora_A]
        need(not model.training and len(layers)==224 and all(not m.disable_adapters and
             not m.merged and 'default' in m.active_adapters for m in layers),'ACTIVE')
        value=state_digest(get_peft_model_state_dict(model).items())
        need(value==MOUNT,'MOUNT')
        return value
    tok=backend.tokenizer
    need(tok.is_fast and backend.mask_id==5 and backend.eos_id==2 and
         set(tok.all_special_ids)=={0,1,2,6},'CONFIG')
    for r in rows:
        need(canvas(tok,r['blind'],False)==r['plan'],'TOKENIZER')
    def decode(ids):
        return tok.decode(ids,skip_special_tokens=False,clean_up_tokenization_spaces=False)
    for r in rows:
        need(decode(visible(r['N'][0]))==r['N'][1],'N_TEXT')
    def forward(x):
        return backend.raw_logits(torch.tensor(x,dtype=torch.long,device=backend.device))
    budget=Budget(log,private,forward,_choose)
    all_items=[]
    with torch.inference_mode():
        for k,stage in enumerate(STAGES):
            revision(ref,doc,task)
            if k:
                verify(pub,ref,doc,rows,0,decode,private,False)
            budget.stage=k
            before=len(budget.seen)
            mount=mounted()
            records=[]
            for r in (rows[:4] if not k else rows[4:]):
                obj=produce(r,budget,decode)
                replay(r,obj,decode)
                records.append(obj)
            all_items.extend(records)
            obj=dict(stage=stage,gpu=sha(uid.encode()),device=index,name=name,mount=mount,
                     exit_mount=mounted(),layers=224,peak=int(torch.cuda.max_memory_allocated()),
                     forwards=len(budget.seen)-before,records=records)
            publish(pub/(stage+'.json'),encode(obj)+b'\n')
            meta=lock(pub,k,ref,doc,all_items)
            need(meta['forwards']==len(budget.seen) and meta['rows']==budget.rows,'ACCOUNT')
            ledger(log,all_items)
            publish(pub/(stage+'.lock'),encode(meta)+b'\n')
            verify(pub,ref,doc,rows,k,decode,private,False)
            print('CHECKED',stage,len(budget.seen),budget.rows,flush=True)
    revision(ref,doc,task)
    ledger(log,all_items)
    publish(pub/'MANIFEST.sha256',manifest(pub))
    verify(pub,ref,doc,rows,decode=decode,private=private)
    shutil.copytree(pub,OUT)
    verify(OUT,ref,doc,rows)
    publish(w/'verified',(digest(OUT/'MANIFEST.sha256')+'\n').encode())
    print('LOCAL_VERIFIED',len(budget.seen),budget.rows,'WAIT_INDEPENDENT_REVIEW')


if __name__=='__main__':
    main()
