"""One new arm. Hardware/model entry is only in the explicit user-handoff run."""
import sys,os,time,gc,math,platform,random,secrets,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paired import *
import field_run as H
from field_run import load_base,attach,state_hash,snapshot,append,backward_logits
from contract import lr,corrupt

def check_pair(before,after,old,new):
    C.verify_ids(old,before)
    C.verify_ids(new,after)
    need(old['p']==new['p'] and before[:old['p']]==after[:new['p']],'PROMPT_IDS')

def inputs(model,plan):
    old,docs,_,targets,hist=plan
    selected=os.environ['CUDA_VISIBLE_DEVICES']
    tok,old_ids,dev=H.inputs(model,old)
    need(os.environ.get('CUDA_VISIBLE_DEVICES')==selected and os.environ.get('USE_TORCH')=='1','VISIBLE')
    import field
    need(Path(field.__file__).resolve()==R/'native_h0/field.py','FIELD')
    d=field.read()
    original=field.check(d)['fit']
    fit=[]
    for i,(r,t,v,m) in enumerate(zip(original,targets,docs,old_ids,strict=True)):
        need(r['uid']==v['uid']==t['uid'] and M.dig(r['y'])==t['original'],'SOURCE_ID')
        a,b=field.material(dict(r,y=t['target']),d,tok)
        a['part']='fit'
        need(a==v,'RETOKENIZE')
        check_pair(m,b,old[i],v)
        fit.append(b)
    for j,(p,x) in enumerate(zip(dev,hist,strict=True)):
        need(dig(p)==x['prefix'] and len(p)==old[309+j]['p'],'DEV')
    return tok,fit,dev

class Budget(H.Meter):
    def __init__(self,w,plan):
        super().__init__(w)
        self.keys=[(s['t'],i) for s,ms in plan[2] for i,q,m in ms]
        self.lengths=[a['p'] for a in plan[0][309:]]
        self.cost=0
        self.request=1
        self.blockcalls=0
    def change(self):
        super().change()
        self.limit=EVAL_LIMIT
    def call(self,key):
        if self.phase=='train':
            need(self.n<len(self.keys) and tuple(key)==self.keys[self.n],'MICRO')
        else:
            need(self.n<EVAL_MAX and self.request<=57 and key==[ARM,self.request,self.blockcalls+1]
                 and self.blockcalls<640,'CALL_ORDER')
            self.cost+=self.lengths[self.request-1]+32*(1+self.blockcalls//32)
            self.blockcalls+=1
            need(self.cost<=POSITIONS,'BUDGET')
        super().call(key)
    def finish(self,item):
        need(self.phase=='eval' and self.request==item['seq'] and self.blockcalls==item['calls']
             and item['tokens']==expected_calls(self.blockcalls,self.lengths[self.request-1]),'REQUEST')
        self.elapsed()
        self.request+=1
        self.blockcalls=0

# Exact historical training loop plus a single pre-forward comparison. Verified by source test.
def train(model,w,fit,batches,meter):
    base=load_base(model)
    frozen=list(base.named_parameters())
    frozen_digest=state_hash(frozen)
    m,params=attach(base)
    initial=state_hash(params.items())
    check_init(frozen_digest,initial)
    m.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant':False})
    m.enable_input_require_grads()
    m.train()
    need(base.model.gradient_checkpointing and base.model.training,'GC')
    need(all(not v.count_nonzero().item() for k,v in params.items() if '.lora_B.' in k),'INIT_B')
    opt=torch.optim.AdamW(list(params.values()),lr=lr(1),betas=(.9,.999),eps=1e-8,weight_decay=.01)
    logs=[]
    for spec,micros in batches:
        t=spec['t']
        opt.zero_grad(set_to_none=True)
        opt.param_groups[0]['lr']=lr(t)
        loss=0.
        for line,q,mask in micros:
            clean=fit[line-1]
            noisy=corrupt(clean,mask)
            y=torch.tensor(clean,device='cuda')
            x=torch.tensor([noisy],device='cuda')
            pos=torch.arange(len(clean),device='cuda')[None,:]
            ix=torch.nonzero(x[0]==5,as_tuple=True)[0]
            need(ix.numel()==sum(mask),'MASK_WRITE')
            meter.call([t,line])
            z=m(input_ids=x,position_ids=pos,attention_mask=None,use_cache=False,return_dict=True).logits[0]
            need(z.shape==(len(clean),155136),'LOGITS')
            loss+=backward_logits(z,y,ix,q,spec['tokens'])
            del z
        need(all(p.grad is not None for p in params.values()) and all(p.grad is None and not p.requires_grad for _,p in frozen),'GRADS')
        norm=torch.nn.utils.clip_grad_norm_(list(params.values()),1.,error_if_nonfinite=True).item()
        need(math.isfinite(loss) and loss>0 and norm>0,'NO_SIGNAL')
        opt.step()
        checkpt=None
        if t in (1,14) or t%19==0:
            print('GATE',t,'PEAK_MiB',math.ceil(torch.cuda.max_memory_allocated()/2**20),flush=True)
            need(all(torch.isfinite(v).all() for v in params.values()),'PARAM_FINITE')
        if t==1 or t%19==0:
            need(state_hash(frozen)==frozen_digest,'BASE_CHANGED')
            checkpt=snapshot(params,w/f'step-{t}.safetensors')
            need(checkpt!=initial,'NO_UPDATE')
        row=dict(**spec,loss_e6=round(loss*1e6),norm_e6=round(norm*1e6),checkpoint=checkpt)
        logs.append(row)
        append(w/'progress.jsonl',row,True)
        print('STEP',t,meter.n,int(meter.elapsed()),flush=True)
    return logs,frozen_digest,initial


def evaluate(model,w,tok,dev,plan,generate,meter,adapter):
    net=load_base(model)
    need(state_hash(net.named_parameters())==BASE,'BASE_RELOAD')
    net,pars=attach(net)
    H.restore(net,pars,w/'step-228.safetensors',adapter)
    del pars
    net.eval()
    requests=[];queue=[]
    for i,(p,h) in enumerate(zip(dev,plan[4],strict=True),1):
        need(dig(p)==h['prefix'] and h['seq']==i and h['model']==FINAL,'DEV_BIND')
        r,item,ids,raw=H.decode_one(net,tok,p,generate,meter,ARM,i)
        meter.finish(r)
        r.update(uid=h['uid'],model=adapter,control=dig(h))
        need(tok.decode(ids,skip_special_tokens=False)==raw,'DECODE')
        append(w/'private.jsonl',[r,item,ids,raw],True)
        requests.append(r)
        queue.append(item)
        print('DONE',ARM,i,meter.n,int(meter.elapsed()),flush=True)
    need(meter.request==58 and meter.cost==sum(r['tokens'] for r in requests),'COST')
    secrets.SystemRandom().shuffle(queue)
    return requests,queue

def private(w,ref,doc,plan):
    meta,steps,req,queue=json.loads((w/'completed.json').read_bytes())
    need(meta['starts']==pin(w/'started.jsonl') and meta['ledger']==pin(w/'private.jsonl') and
         (w/'progress.jsonl').read_bytes()==C.jl(steps).encode(),'LEDGERS')
    data=assemble(meta,steps,req,queue)
    verify(data,ref,doc,plan)
    keymap={v['key']:v for v in queue}
    for (r,item,ids,raw),x in zip(lines(w/'private.jsonl'),req,strict=True):
        need(wire(x)==wire(r) and wire(item)==wire(keymap[r['key']]),'PRIVATE_BIND')
        need(len(ids)==r['calls'] and all(type(t)==int and 0<=t<155136 for t in ids)
             and dig(ids)==r['ids'] and dig(raw)==r['raw_text'],'PRIVATE_IDS')
        need(item['residual']==(5 in ids[:ids.index(2) if 2 in ids else len(ids)]) and
             (item['text']==raw if not r['eos'] else raw.startswith(item['text']) and len(item['text'])<len(raw)),'PRIVATE_RAW')
    return data

def publish(w,ref,doc,plan):
    data=private(w,ref,doc,plan)
    need(not OUT.is_symlink(),'OUT')
    OUT.mkdir(exist_ok=True)
    for k,b in data.items():
        p=OUT/k
        need(not p.is_symlink(),'FILE')
        if not p.exists():
            with p.open('xb') as f:f.write(b)
    need(load(OUT)==data,'READBACK')
    print('COMPLETE',sha(data['MANIFEST.sha256']),'WAIT_INDEPENDENT_REVIEW')

def gitguard(ref,doc):
    def git(*args):
        return subprocess.check_output(['git','-C',str(R),*args],text=True).strip()
    need(re.fullmatch('[0-9a-f]{40}',ref) and re.fullmatch('[0-9a-f]{40}',doc),'REF')
    need(git('rev-parse','HEAD')==doc and not git('status','--porcelain','--untracked-files=all'),'WORKTREE')
    need(git('show','-s','--format=%P',ref)==PARENT,'PARENT')
    git('merge-base','--is-ancestor',ref,doc)
    need(not git('diff','--name-only',ref,doc,'--','.',':(exclude)native_h_paired/launch.sh',
                 ':(exclude)native_h_paired/deliver.sh'),'SCOPE')
    need(pin(D/'TASK.md')==os.environ['TASK_SHA'],'TASK')
def run(ref,doc,w,model,official):
    global torch
    gitguard(ref,doc)
    need(not w.exists() and w!=R and R not in w.parents and model.is_dir() and
         model not in w.parents and not OUT.exists() and not OUT.is_symlink(),'REUSE')
    need(pin(official)==C.UP,'OFFICIAL')
    w.mkdir(parents=True)
    os.environ['HF_MODULES_CACHE']=str(w/'hf_modules')
    import torch
    H.torch=torch
    plan=freeze()
    tok,fit,dev=inputs(model,plan)
    import transformers,peft,tokenizers,numpy
    versions=[platform.python_version(),str(torch.__version__),transformers.__version__,peft.__version__,tokenizers.__version__]
    info=static(ref,doc,plan[4])
    need(versions==info['versions'],'HISTORICAL_VERSIONS')
    generate=H.upstream(official)
    need(torch.cuda.device_count()==1 and 'A100' in torch.cuda.get_device_name(0)
         and torch.cuda.get_device_properties(0).total_memory>75*2**30,'SINGLE_A100')
    torch.manual_seed(42)
    random.seed(42)
    numpy.random.seed(42)
    torch.backends.cuda.matmul.allow_tf32=False
    meter=Budget(w,plan)
    steps,frozen,initial=train(model,w,fit,plan[2],meter)
    check_init(frozen,initial)
    adapter=steps[-1]['checkpoint']
    need(adapter not in (BASE,INIT,FINAL),'ADAPTER')
    del fit
    gc.collect()
    torch.cuda.empty_cache()
    meter.change()
    req,queue=evaluate(model,w,tok,dev,plan,generate,meter,adapter)
    info.update(frozen=frozen,initial=initial,adapter=adapter,eval_count=meter.n,
        eval_tokens=meter.cost,training_s=int(meter.previous),eval_s=int(meter.elapsed()),
        peak_mib=math.ceil(torch.cuda.max_memory_allocated()/2**20),versions=versions,
        starts=pin(w/'started.jsonl'),ledger=pin(w/'private.jsonl'),queue_sha=sha(C.jl(queue).encode()))
    with (w/'completed.json').open('x') as f:
        f.write(wire([info,steps,req,queue]))
        f.flush()
        os.fsync(f.fileno())
    publish(w,ref,doc,plan)
if __name__=='__main__':
    os.umask(0o077)
    mode,*args=sys.argv[1:]
    if mode=='verify':
        path,ref,doc=args
        print('PUBLIC_OK',verify(load(Path(path)),ref,doc,freeze()))
    elif mode=='publish':
        w,ref,doc=args
        publish(Path(w).resolve(),ref,doc,freeze())
    else:
        need(mode=='run' and os.environ.get('PAIRED_EXECUTE')=='USER_HANDOFF','NOT_AUTHORIZED')
        ref,doc,w,model,official=args
        run(ref,doc,Path(w).resolve(),Path(model).resolve(),Path(official).resolve())
