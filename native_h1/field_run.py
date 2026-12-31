"""Only the explicit run subcommand may access a model. No scoring here."""
import sys,os,platform,tempfile,time,random,secrets,importlib.util,types,gc
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from contract import *
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false',
                  HF_HUB_DISABLE_TELEMETRY='1',USE_TF='0',USE_FLAX='0')
def upstream(path):
    code=path.read_bytes()
    need(sha(code)==UP,'UPSTREAM')
    mod=types.ModuleType('pinned_llada')
    exec(compile(code,'official_generate.py','exec'),mod.__dict__)
    return mod.var_generate

def inputs(model,docs):
    # Reuse frozen field tokenizer guards. Re-enable torch as field.py is CPU-only.
    # field.py clears CUDA_VISIBLE_DEVICES on import; restore the launch selection.
    visible=os.environ.get('CUDA_VISIBLE_DEVICES')
    sys.path.insert(0,str(ROOT/'native_h0'))
    import field
    if visible is not None:
        os.environ['CUDA_VISIBLE_DEVICES']=visible
    os.environ['USE_TORCH']='1'
    d=field.read()
    rs=field.check(d)
    fp=d['fp']['files']['illada']
    for f,r in fp.items():
        if f.endswith(('.json','.jinja','.safetensors','.py')):
            p=model/f
            need(p.stat().st_size==r['size'] and filehash(p)==r['sha256'],'PIN '+f)
    need({p.name for p in model.glob('*.safetensors')}=={f for f in fp if f.endswith('.safetensors')},'WEIGHTS')
    with tempfile.TemporaryDirectory() as tmp:
        tok=field.native(model,Path(tmp),d)
    need(tok.eos_token and tok.eos_token_id==2,'EOS')
    fit=[];dev=[]
    for j,r in enumerate(rs['fit']+rs['dev']):
        rec,ids=field.material(r,d,tok)
        rec['part']='fit' if j<309 else 'dev'
        need(rec==docs[j],'MATERIAL')
        verify_ids(rec,ids)
        if j<309:fit.append(ids)
        else:dev.append(ids[:rec['p']])
    return tok,fit,dev

def load_base(model):
    from transformers import AutoModel
    base=AutoModel.from_pretrained(str(model),local_files_only=True,trust_remote_code=True,
           torch_dtype=torch.bfloat16,attn_implementation='sdpa',use_safetensors=True)
    base.requires_grad_(False)
    base.config.use_cache=False
    base.to('cuda:0')
    need(base.config.vocab_size==155136 and len(base.model.layers)==32,'MODEL')
    need(all('sdpa' in type(x.self_attn).__name__.lower() for x in base.model.layers),'SDPA')
    need(all(p.dtype==torch.bfloat16 and not p.requires_grad for p in base.parameters()),'BASE')
    return base
def attach(base):
    from peft import get_peft_model,LoraConfig
    cfg=LoraConfig(r=16,lora_alpha=32,lora_dropout=.05,bias='none',use_rslora=False,
                   target_modules=TARGETS,init_lora_weights=True)
    m=get_peft_model(base,cfg)
    params={k:v for k,v in m.named_parameters() if v.requires_grad}
    check_arch(list(params),sum(p.numel() for p in params.values()))
    need(all(p.dtype==torch.float32 for p in params.values()),'PRECISION')
    return m,params
def state_hash(pairs):
    a=hashlib.sha256()
    for key,v in sorted(pairs):
        a.update(wire([key,list(v.shape),str(v.dtype)]).encode())
        a.update(v.detach().contiguous().view(torch.uint8).cpu().numpy().tobytes())
    return a.hexdigest()
def snapshot(params,path):
    from safetensors.torch import save_file,load_file
    state={k:v.detach().cpu().contiguous() for k,v in params.items()}
    need(all(torch.isfinite(v).all() for v in state.values()),'WEIGHTS_FINITE')
    h=state_hash(state.items())
    need(not path.exists(),'CHECKPOINT_EXISTS')
    save_file(state,str(path))
    need(state_hash(load_file(str(path)).items())==h,'READBACK')
    return h
def restore(m,params,path,expected):
    from safetensors.torch import load_file
    state=load_file(str(path.resolve()))
    need(state.keys()==params.keys() and state_hash(state.items())==expected,'RELOAD')
    with torch.no_grad():
        for k,v in params.items():v.copy_(state[k])
    need(state_hash(params.items())==expected,'RELOAD_BYTES')
    m.requires_grad_(False)
    m.eval()

def backward_logits(z,clean,positions,q,denom,chunk=128):
    # Scalar CE sums in FP32. Supply their concatenated VJP to the model exactly once.
    need(z.ndim==2 and z.shape[0]==clean.numel() and 0<q<=1 and denom>=len(clean),'SHAPE')
    grad=torch.zeros_like(z)
    total=torch.zeros((),dtype=torch.float32,device=z.device)
    for ix in positions.split(chunk):
        if not ix.numel():continue
        leaf=z.detach().index_select(0,ix).float().requires_grad_()
        term=torch.nn.functional.cross_entropy(leaf,clean[ix],reduction='sum')/(q*denom)
        g,=torch.autograd.grad(term,leaf)
        grad.index_copy_(0,ix,g.to(z.dtype))
        total+=term.detach()
    need(torch.isfinite(total).item(),'LOSS')
    z.backward(grad)
    return total.item()

def torch_fixture(official):
    """Small synthetic CPU tensors. No model, weights or CUDA."""
    torch.manual_seed(42)
    for ix in [[0,1,4,8],[],[8],list(range(9))]:
        z=torch.randn(9,13,requires_grad=True)
        ids=torch.tensor([7,3,9,6,7,6,8,11,2])
        pos=torch.tensor(ix,dtype=torch.long)
        ref=-torch.log_softmax(z,dim=1)[pos,ids[pos]].sum()/.37/17
        g,=torch.autograd.grad(ref,z)
        val=backward_logits(z,ids,pos,.37,17,2)
        need(abs(val-ref.item())<1e-5 and torch.allclose(g,z.grad,atol=1e-6),'TORCH_CE')
    # Pinned upstream sampler including blockwise EOS detection on synthetic logits.
    sample=upstream(official)
    count=[]
    def fake(x,attention_mask=None):
        count.append(tuple(x.shape))
        z=torch.zeros(1,x.shape[1],13)
        z[:,:,7 if len(count)<=32 else 2]=9
        return types.SimpleNamespace(logits=z)
    fake.device='cpu'
    tokenizer=types.SimpleNamespace(decode=lambda ids,**kw:'<e>' if 2 in ids.tolist() else 'x')
    out=sample(fake,tokenizer,torch.tensor([[1,8]]),stop_tokens=['<e>'],**GEN)
    need(count==[(1,34)]*32+[(1,66)]*32 and out.tolist()==[[1,8]+[7]*32+[2]*32],'VAR_CPU')
    print('TORCH_CPU_PASS OFFICIAL_2_BLOCKS')
def choose(candidates):
    need(candidates and len(set(candidates))==len(candidates),'DEVICES')
    pool=[]
    for i in candidates:
        need(0<=i<torch.cuda.device_count(),'VISIBLE')
        if 'A100' in torch.cuda.get_device_name(i) and torch.cuda.get_device_properties(i).total_memory>75*2**30:
            pool.append((torch.cuda.mem_get_info(i)[0],-i))
    need(pool and max(pool)[0]>0,'A100')
    i=-max(pool)[1]
    print('SELECTED_VISIBLE',i,'FREE_BYTES',max(pool)[0],flush=True)
    return i
def append(p,obj,sync=False):
    with p.open('a') as f:
        f.write(wire(obj)+'\n')
        if sync:f.flush();os.fsync(f.fileno())
class Meter:
    def __init__(self,w):
        self.w=w
        self.n=0
        self.phase='train'
        self.start=time.monotonic()
        self.previous=0.
        self.limit=TRAIN_CAP
    def elapsed(self):
        x=time.monotonic()-self.start
        phase_guard(x,self.limit)
        return x
    def call(self,key):
        self.elapsed()
        need(self.n<(3708 if self.phase=='train' else 72960),'FORWARD_LIMIT')
        self.n+=1
        append(self.w/'started.jsonl',[self.phase,self.n,*key],True)
    def change(self):
        need(self.n==3708,'TRAIN_FINAL')
        self.previous=self.elapsed()
        self.phase='eval'
        self.n=0
        self.limit=EVAL_CAP
        self.start=time.monotonic()
def train(model,w,fit,batches,meter):
    base=load_base(model)
    frozen=list(base.named_parameters())
    frozen_digest=state_hash(frozen)
    m,params=attach(base)
    initial=state_hash(params.items())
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

def decode_one(net,tok,prompt,generate,meter,arm,i):
    length=len(prompt)
    calls=0
    tokens=0
    def counted(x,attention_mask=None):
        nonlocal calls,tokens
        need(attention_mask is None and calls<640 and tuple(x.shape)==(1,length+32*(calls//32+1)),'CALL')
        meter.call([arm,i,calls+1])
        calls+=1
        tokens+=x.numel()
        return net(input_ids=x,attention_mask=None,use_cache=False,return_dict=True)
    counted.device=torch.device('cuda:0')
    counted.config=net.config
    orig=torch.tensor([prompt],device=counted.device)
    with torch.no_grad():
        result=generate(counted,tok,orig,stop_tokens=[tok.eos_token],**GEN)
    ids=result[0].tolist()
    need(ids[:length]==prompt and len(ids)==length+calls and tokens==expected_calls(calls,length),'GEN')
    ids=ids[length:]
    raw=tok.decode(ids,skip_special_tokens=False)
    eos=tok.eos_token in raw
    need((eos or calls==640) and tok.eos_token not in tok.decode(ids[:-32],skip_special_tokens=False),'EARLY_STOP')
    key=secrets.token_hex(32)
    item=dict(key=key,seq=i,text=trim(raw,tok.eos_token),capped=not eos,residual=5 in ids[:ids.index(2) if 2 in ids else len(ids)])
    meta=dict(key=key,seq=i,arm=arm,prefix=dig(prompt),calls=calls,tokens=tokens,
              queue_digest=dig(item),ids=dig(ids),raw_text=dig(raw),eos=eos)
    return meta,item,ids,raw

def evaluate(model,w,tok,dev,docs,generate,meter,base_hash,adapter):
    req=[];queue=[]
    for arm in ARMS:
        net=load_base(model)
        need(state_hash(net.named_parameters())==base_hash,'BASE_RELOAD')
        if arm=='INTACT':
            net,pars=attach(net)
            restore(net,pars,w/'step-228.safetensors',adapter)
            del pars
        net.eval()
        for i,p in enumerate(dev,1):
            v=docs[308+i]
            need(dig(p)==v['prefix'] and len(p)==v['p'],'PREFIX')
            r,item,ids,raw=decode_one(net,tok,p,generate,meter,arm,i)
            r.update(uid=v['uid'],model=base_hash if arm=='BASE' else adapter)
            req.append(r)
            queue.append(item)
            append(w/'private.jsonl',[r,item,ids,raw],True)
            print('DONE',arm,i,meter.n,int(meter.elapsed()),flush=True)
        del net
        gc.collect()
        torch.cuda.empty_cache()
    secrets.SystemRandom().shuffle(queue)
    return req,queue

def runtime(ref,doc,w,model,official):
    import subprocess
    def git(*args):
        return subprocess.check_output(['git','-C',str(ROOT),*args],text=True).strip()
    need(re.fullmatch('[0-9a-f]{40}',ref) and re.fullmatch('[0-9a-f]{40}',doc),'REF')
    need(git('rev-parse','HEAD')==doc and not git('status','--porcelain','--untracked-files=all'),'WORKTREE')
    need(git('show','-s','--format=%P',ref)=='b9b184592c96140bdf25a28bb28a53578c5c9f88','PARENT')
    git('merge-base','--is-ancestor',ref,doc)
    need(not git('diff','--name-only',ref,doc,'--','.',':(exclude)native_h1/**'),'SCOPE')
    need(filehash(HERE/'TASK.md')==os.environ['TASK_SHA'] and not git('diff',ref,doc,'--','native_h1/TASK.md'),'TASK')
    need(not w.exists() and ROOT not in w.parents and w!=ROOT and model.is_dir() and
         model not in w.parents and not (ROOT/'experiment_artifacts/native_h1').exists(),'REUSE')
    need(filehash(official)==UP,'OFFICIAL')
    os.umask(0o077)
    w.mkdir(parents=True)
    os.environ['HF_MODULES_CACHE']=str(w/'hf_modules')
    docs=validate_tree()
    batches=schedule(docs)
    tok,fit,dev=inputs(model,docs)
    import transformers,peft,tokenizers
    versions=[platform.python_version(),torch.__version__,transformers.__version__,peft.__version__,tokenizers.__version__]
    need(versions[2:]==['4.57.0','0.17.1','0.22.2'] and versions[1].split('+')[0]=='2.6.0','ENV')
    generate=upstream(official)
    need(torch.cuda.device_count()==1 and 'A100' in torch.cuda.get_device_name(0)
         and torch.cuda.get_device_properties(0).total_memory>75*2**30,'SINGLE_A100')
    torch.manual_seed(42)
    random.seed(42)
    import numpy as np
    np.random.seed(42)
    torch.backends.cuda.matmul.allow_tf32=False
    meter=Meter(w)
    steps,frozen,initial=train(model,w,fit,batches,meter)
    adapter=steps[-1]['checkpoint']
    del fit
    gc.collect()
    torch.cuda.empty_cache()
    meter.change()
    req,queue=evaluate(model,w,tok,dev,docs,generate,meter,frozen,adapter)
    meta=dict(ref=ref,doc=doc,task=filehash(HERE/'TASK.md'),lock=LOCK,generator=UP,noise=TRACE,
        settings=GEN,adapter=adapter,initial=initial,frozen=frozen,train_count=3708,eval_count=meter.n,
        eval_tokens=sum(x['tokens'] for x in req),training_s=int(meter.previous),eval_s=int(meter.elapsed()),
        peak_mib=math.ceil(torch.cuda.max_memory_allocated()/2**20),versions=versions,
        starts=filehash(w/'started.jsonl'),ledger=filehash(w/'private.jsonl'),queue_sha=sha(jl(queue).encode()),
        status='WAIT_INDEPENDENT_REVIEW')
    (w/'completed.json').write_text(wire([meta,steps,req,queue]))
    publish(w,ref,doc)
def publish(w,ref,doc):
    meta,steps,req,queue=json.loads((w/'completed.json').read_text())
    need(meta['starts']==filehash(w/'started.jsonl') and meta['ledger']==filehash(w/'private.jsonl') and
         (w/'progress.jsonl').read_text()==jl(steps),'PRIVATE')
    data=assemble(meta,steps,req,queue)
    docs=validate_tree()
    verify(data,ref,doc,docs,schedule(docs))
    out=ROOT/'experiment_artifacts/native_h1'
    out.mkdir(exist_ok=True)
    need(not out.is_symlink(),'OUT')
    for k,v in data.items():
        if not (out/k).exists():
            with (out/k).open('xb') as f:f.write(v)
    print('COMPLETE',public(out,ref,doc),sha(data['MANIFEST.sha256']))
def main(args):
    global torch
    op,*args=args
    if op=='verify':
        path,ref,doc=args
        print('PUBLIC_OK',public(Path(path),ref,doc))
        return
    if op=='publish':
        w,ref,doc=args
        publish(Path(w).resolve(),ref,doc)
        return
    import torch
    if op=='cpu':
        torch_fixture(Path(args[0]))
        return
    if op=='select':
        i=choose(list(map(int,args[0].split(','))))
        print(os.environ['CUDA_VISIBLE_DEVICES'].split(',')[i] if 'CUDA_VISIBLE_DEVICES' in os.environ else i)
        return
    need(op=='run' and os.environ.get('INTACT_EXECUTE')=='USER_HANDOFF','NOT_AUTHORIZED')
    ref,doc,w,model,official=args
    runtime(ref,doc,Path(w).resolve(),Path(model).resolve(),Path(official).resolve())
if __name__=='__main__':main(sys.argv[1:])
