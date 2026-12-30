"""One local run. No continuation decoder, training or automatic retry."""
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
import numpy as np
from panel import (ROOT, BASE, ASSETS, MOUNT, WIDTH, BAN, STAGES, digest, need, sha,
                   encode, stamp, inputs, jobs)
from check import (BIND, LIMIT, reference, record, verify, lock, manifest)

sys.path[:0]=[str(ROOT/'basediag'),str(ROOT/'gmem_research/src')]
from run_local import canvas
OUT=ROOT/'experiment_artifacts/memory_opening_01'
FILES={'panel.py','check.py','runtime.py','review.py','tests.py','TASK.md','CPU_TESTS.txt','site.sh'}
ADAPT={'opening/runtime.py','opening/site.sh'}


def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip()


def revision(ref,doc,task):
    need(all(re.fullmatch('[a-f0-9]{40}',v) for v in (ref,doc)) and
         git('rev-list','--parents','-n','1',ref)==ref+' '+BASE,'PARENT')
    need(git('rev-parse','HEAD')==doc and not git('status','--porcelain') and
         digest(HERE/'TASK.md')==task,'CHECKOUT')
    if doc!=ref:
        need(git('merge-base',ref,doc)==ref and not git('rev-list','--merges',ref+'..'+doc) and
             set(git('log','--format=','--no-renames','--name-only',ref+'..'+doc).splitlines())<=ADAPT,'ADAPT')
    need(set(git('diff','--no-renames','--name-status',BASE,doc).splitlines())==
         {'A\topening/'+s for s in FILES}, 'SCOPE')
    need({p.name for p in HERE.iterdir()}==FILES and all(p.is_file() and not p.is_symlink() for p in HERE.iterdir()),'EXTRA')


def select(spec,query=subprocess.check_output):
    ids=spec.split(',')
    need(all(re.fullmatch(r'0|[1-9][0-9]*',i) for i in ids),'ASSIGNMENT')
    eligible=[]
    for i in dict.fromkeys(ids):
        try:
            s=query(['nvidia-smi','-i',i,'--query-gpu=uuid,name,memory.free',
                     '--format=csv,noheader,nounits'],text=True)
            uid,name,free=map(str.strip,s.strip().split(','))
            if re.fullmatch('GPU-[0-9a-fA-F-]{36}',uid) and 'A100' in name and int(free)>0:
                eligible.append((int(free),int(i),uid))
        except (subprocess.CalledProcessError,ValueError):
            print('GPU_QUERY_FAILED',i,flush=True)
    need(eligible,'NO_ASSIGNED_A100')
    return max(eligible,key=lambda a:a[0])


def local_files(a):
    base=a/'models/iLLaDA-8B-Instruct'
    adapter=a/'.local_runs/fixv3_mix_value_only_01/train/TRI/adapter'
    need(a.is_absolute() and adapter.is_absolute(),'ABSOLUTE')
    assets=json.loads(ASSETS.read_bytes())
    known={k.split('/',1)[1]:v for k,v in assets.items() if k.startswith('illada/')}
    need({p.name for p in base.glob('*.safetensors')}=={k for k in known if k.endswith('.safetensors')},'SHARDS')
    for name,h in known.items():
        need(digest(base/name)==h,'ASSET '+name)
    need([digest(adapter/'adapter_model.safetensors'),MOUNT,digest(adapter/'adapter_config.json')]==assets['TRI'],'ADAPTER')
    return base,adapter


def publish(path,b):
    with path.open('xb') as f:
        f.write(b)
        f.flush()
        os.fsync(f.fileno())


def snapshot(a,q,h,w):
    z=np.array(a,dtype='<f4',copy=True)
    need(z.shape==(WIDTH,) and np.isfinite(z).all(),'LOGITS')
    raw=z.tobytes()
    e=float(z[2])
    z[list(BAN|{2})]=-np.inf
    j=int(z.argmax())
    return [q,w,h.hex(),sha(raw),e,j,float(z[j])],raw


def measure(r,tag,slot,z,choose,private):
    off=len(r['prefix'])
    need(tuple(z.shape)==(off+96,WIDTH),'SHAPE')
    order=[]
    for q,w in enumerate(slot):
        if w==5:
            ent,word=choose(z[off+q],BAN,2)
            order.append((ent,q,word))
    rank=[]
    with (private/(r['id']+'-'+tag+'.f32')).open('xb') as f:
        for h,q,w in sorted(order):
            item,raw=snapshot(z[off+q].detach().float().cpu().numpy(),q,h,w)
            f.write(raw)
            rank.append(item)
    return dict(id=r['id'],tag=tag,state=stamp(r['prefix']+slot),rank=rank)


def once(log,n,i,tag,x,spec,forward):
    need(1<=n<=210 and (i,tag,x)==(spec[0]['id'],spec[1],spec[0]['prefix']+spec[2]),'BEFORE')
    publish(log/('%03d'%n),encode([i,tag,stamp(x)]))
    return forward(x)


def main():
    a,w=map(lambda k:Path(os.environ[k]),('A','W'))
    ref,doc,task=[os.environ[k] for k in ('REF','DOC','TASK_SHA')]
    need(not sys.flags.optimize and sys.version_info[:2]==(3,11) and os.environ['CUDA_VISIBLE_DEVICES']==''
         and os.environ['HF_HUB_OFFLINE']=='1' and os.environ['TRANSFORMERS_OFFLINE']=='1','ENV')
    need(ROOT==Path.cwd()==Path(os.environ['R']) and a.is_absolute() and
         w==a/'.local_runs/memory_opening_01' and w.resolve()==w and not OUT.exists() and
         not OUT.is_symlink() and not w.is_symlink(),'PATH')
    revision(ref,doc,task)
    rows,versions=inputs()
    need(all(importlib.metadata.version(k)==v for k,v in versions.items()),'PACKAGES')
    plan=jobs(rows)
    specs=reference(rows)
    need(stamp([[r['id'],tag,stamp(r['prefix']+s)] for batch in plan for r,tag,s in batch])==BIND,'PLAN')
    w.mkdir()
    pub,private,log=[w/k for k in ('public','rows','started')]
    for p in (pub,private,log):
        p.mkdir()
    publish(w/'code',encode([ref,doc,task,BIND]))
    need(shutil.disk_usage(w).free>=4*2**30,'SPACE')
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
    words={s[0] for _,tag,s,_ in specs if tag=='F'}
    publish(w/'decoded.private',encode({i:tok.decode([i],skip_special_tokens=False,
                  clean_up_tokenization_spaces=False) for i in sorted(words)}))
    def forward(x):
        return backend.raw_logits(torch.tensor(x,dtype=torch.long,device=backend.device))
    n=0
    with torch.inference_mode():
        for k,(stage,batch) in enumerate(zip(STAGES,plan,strict=True)):
            revision(ref,doc,task)
            if k:
                verify(pub,ref,doc,specs,k-1,final=False)
            mount=mounted()
            records=[]
            for r,tag,slot in batch:
                x=r['prefix']+slot
                z=once(log,n+1,r['id'],tag,x,specs[n],forward)
                item=measure(r,tag,slot,z,_choose,private)
                del z
                record(item,specs[n])
                records.append(item)
                n+=1
            need(n==LIMIT[k],'BUDGET')
            obj=dict(stage=stage,gpu=sha(uid.encode()),device=index,name=name,mount=mount,
                     exit_mount=mounted(),layers=224,peak=int(torch.cuda.max_memory_allocated()),
                     forwards=len(records),records=records)
            publish(pub/(stage+'.json'),encode(obj)+b'\n')
            publish(pub/(stage+'.lock'),encode(lock(pub,k,ref,doc))+b'\n')
            verify(pub,ref,doc,specs,k,private,False)
            print('CHECKED',stage,n,flush=True)
    revision(ref,doc,task)
    need(len(list(log.iterdir()))==n==210,'LEDGER')
    publish(pub/'MANIFEST.sha256',manifest(pub,[p.name for p in pub.iterdir()]))
    verify(pub,ref,doc,specs,private=private)
    shutil.copytree(pub,OUT)
    verify(OUT,ref,doc,specs)
    publish(w/'verified',(digest(OUT/'MANIFEST.sha256')+'\n').encode())
    print('LOCAL_VERIFIED',n,'WAIT_INDEPENDENT_REVIEW')


if __name__=='__main__':
    main()
