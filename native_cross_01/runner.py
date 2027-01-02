"""One ordered, non-resumable field pass. No training or semantic scoring."""
import sys,os,time,gc,secrets,random,math,platform,signal,types
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from protocol import *
import field_run as H
from gmem.models import prompt_v3 as pv,sampler_v3

def mapkey(key,fix):
    tail='.weight' if fix else '.default.weight'
    need(key.endswith(('.lora_A'+tail,'.lora_B'+tail)),'SUFFIX')
    return key[:-7]+'.default.weight' if fix else key

def endpoint(path,site,cell,params):
    from safetensors.torch import load_file
    fix=cell.startswith('FIX-')
    if fix:
        prov=json.loads((ART/'ab_maskfix_b13/train/FIX/provenance.json').read_bytes())
        need(filehash(path/'adapter_config.json')==prov['adapter_files']['adapter_config.json'],'CONFIG')
        path=path/'adapter_model.safetensors'
        need(filehash(path)==site['fix_file'],'FIX_FILE')
    state=load_file(str(path.resolve(strict=True)),device='cpu')
    naked=hashlib.sha256()
    trained=hashlib.sha256()
    mapped={}
    for k,t in sorted(state.items()):
        name=mapkey(k,fix)
        need(name in params and name not in mapped and t.dtype==torch.float32 and
             t.shape==params[name].shape and torch.isfinite(t).all().item(),'ADAPTER')
        if fix:
            raw=t.contiguous().numpy().tobytes()
            need(sha(raw)==prov['endpoint_tensor_sha256'][k],'PER_KEY')
            naked.update(k.encode()+raw)
            trained.update(name.encode()+raw)
        mapped[name]=t
    if fix:need((naked.hexdigest(),trained.hexdigest())==(site['fix_state'],site['fix_trainable']),'B13')
    need(params.keys()==mapped.keys() and H.state_hash(mapped.items())==target(site,cell),'STATE')
    with torch.no_grad():
        for k,t in params.items():t.copy_(mapped[k])

def activation(m):
    need(list(m.active_adapters)==['default'] and not m.merged and not m.disable_adapters and
         set(m.lora_A)==set(m.lora_B)=={'default'} and m.scaling=={'default':2.0}
         and m.r=={'default':16} and m.lora_alpha=={'default':32} and
         m.lora_dropout['default'].p==.05 and not m.use_dora['default'],'INACTIVE')

def mounted(net,params,expected):
    need(list(net.active_adapters)==['default'] and set(net.peft_config)=={'default'}
         and not any(m.training for m in net.modules()) and not net.config.use_cache,'MODE')
    actual=dict(net.named_parameters())
    need(all(not t.requires_grad and str(t.device)=='cuda:0' and
             t.dtype==(torch.float32 if k in params else torch.bfloat16) for k,t in actual.items()),'RUNTIME')
    live={}
    for k,m in net.named_modules():
        if not hasattr(m,'lora_A'):continue
        activation(m)
        for side in ('lora_A','lora_B'):
            name=k+'.'+side+'.default.weight'
            t=getattr(m,side)['default'].weight
            need(params[name] is t is actual[name],'DETACHED')
            live[name]=t
    need(len(live)==448 and live.keys()==params.keys() and H.state_hash(live.items())==expected,'MOUNT')
    return expected

def choose(row,exclude):
    # Same per-row reductions as _choose. Set all banned columns at once.
    scores=row.detach().float().clone()
    scores.index_fill_(0,exclude,float('-inf'))
    lp=torch.log_softmax(scores,dim=-1)
    probs=lp.exp()
    finite=torch.isfinite(lp)
    h=float(-(probs[finite]*lp[finite]).sum().item())
    b=int(torch.argmax(scores).item())
    need(math.isfinite(h),'ENTROPY')
    return h,b

def fixed(prompt,aligned,pick):
    n=len(prompt)
    slots=[list(range(n,n+640))]
    out,trace=sampler_v3.run_infill(prompt+[5]*640,slots,5,64,'joint',aligned,pick)
    need(out[:n]==prompt and len(trace)==64 and all(a==(0,) and len(ids)==10 for a,ids in trace)
         and sorted(i for _,ix in trace for i in ix)==slots[0],'SCHEDULE')
    return out[n:]

def boundary(tok,ids,v):
    raw=tok.decode(ids,skip_special_tokens=False)
    eos=ids.index(2) if 2 in ids else -1
    before=ids[:eos] if eos>=0 else ids
    text=tok.decode(before,skip_special_tokens=not v)
    need((eos>=0 or len(ids)==640) and (v or len(ids)==640),'TRUNCATED')
    if v:
        need(len(ids)%32==0 and 32<=len(ids)<=640 and (eos>=0)==(tok.eos_token in raw)
             and tok.eos_token not in tok.decode(ids[:-32],skip_special_tokens=False)
             and (eos<0 or eos>=len(ids)-32) and C.trim(raw,tok.eos_token)==text,'EOS_MISMATCH')
    else:
        need(not (set(ids)&((set(tok.all_special_ids)|{5})-{2})),'SPECIAL')
    return raw,text,eos,5 in before

def decode(net,tok,prompt,generate,cell,i,count,w,clock):
    v=cell.endswith('-V')
    n=len(prompt)
    original=torch.tensor([prompt],dtype=torch.long,device='cuda:0')
    calls=places=0
    def counted(x,attention_mask=None):
        nonlocal calls,places
        event=step(cell,i,n,calls+1,*count)
        need(attention_mask is None and tuple(x.shape)==(1,event[3]) and x.dtype==torch.long
             and x.device==original.device and torch.equal(original,x[:,:n]),'INPUT')
        clock()
        H.append(w/'started.jsonl',event,True)
        count[:]=event[-2:]
        calls+=1
        places+=event[3]
        clock()
        out=net(input_ids=x,attention_mask=None,use_cache=False,return_dict=True)
        z=out.logits
        need(z.device==x.device and z.shape==(1,x.shape[1],155136) and z.dtype in (torch.bfloat16,torch.float32),'LOGITS')
        need(torch.stack([torch.isfinite(b).all() for b in z[0].split(256)]).all().item(),'NONFINITE')
        clock()
        return out
    counted.device=original.device
    counted.config=net.config
    with torch.no_grad():
        if v:
            allids=generate(counted,tok,original.clone(),stop_tokens=[tok.eos_token],**C.GEN)[0].tolist()
            need(allids[:n]==prompt and len(allids)==n+calls and places==C.expected_calls(calls,n),'V')
            ids=allids[n:]
        else:
            banned=sorted(t for t in set(tok.all_special_ids)|{5} if 0<=t<155136 and t!=2)
            exclude=torch.tensor(banned,dtype=torch.long,device=original.device)
            def aligned(cur):
                return counted(torch.tensor([cur],device=original.device)).logits[0]
            ids=fixed(prompt,aligned,lambda row:choose(row,exclude))
            need(calls==64 and places==64*(n+640),'F')
    raw,text,eos,residual=boundary(tok,ids,v)
    q=dict(key=secrets.token_hex(32),seq=i,text=text,capped=eos<0,residual=residual)
    return q,ids,raw,eos,calls,places

def guard(start,now,cell):
    need(0<=now-start<LIMITS[cell][2],'TIME')
def timeout(*args):raise TimeoutError('WALL_CAP')
def runtime(hist,ref,doc,w,model,fix,intact,official):
    global torch
    need(os.getenv('CROSS_EXECUTE')=='USER_HANDOFF' and w.is_absolute() and not w.exists()
         and not OUT.exists() and not OUT.is_symlink() and not w.is_relative_to(R),'AUTH_PATH')
    w.mkdir(mode=0o700)
    os.environ.update(HF_MODULES_CACHE=str(w/'modules'),USE_TORCH='1')
    signal.signal(signal.SIGALRM,timeout)
    site,basehash,old,docs=hist
    req=[];queue=[];stats=[];private=[]
    for cell in CELLS:
        start=time.monotonic()
        signal.alarm(LIMITS[cell][2])
        def clock():guard(start,time.monotonic(),cell)
        if cell==CELLS[0]:
            import torch,transformers,peft,tokenizers,numpy as np
            H.torch=torch
            versions=[platform.python_version(),str(torch.__version__),transformers.__version__,peft.__version__,tokenizers.__version__]
            need(versions==site['versions'] and torch.cuda.device_count()==1 and 'A100' in torch.cuda.get_device_name(0)
                 and torch.cuda.get_device_properties(0).total_memory>75*2**30,'ENV')
            generate=H.upstream(official)
            tok,fit,dev=H.inputs(model,docs)
            del fit
            inputs=rows(ART/'ab_maskfix_b13/infer/inputs.jsonl')
            for x,p,d in zip(inputs,dev,docs[309:],strict=True):
                payload=pv.render_payload(x['O'],x['H'],x['N'],[],pv.special_token_strings(tok))
                need(p==pv.chat_ids(tok,'T2','FULL',payload) and dig(p)==d['prefix'] and len(p)==d['p']
                     and 5 not in p and len(p)+640<=8192,'PROMPT')
            torch.backends.cuda.matmul.allow_tf32=False
        torch.cuda.reset_peak_memory_stats()
        torch.manual_seed(42);random.seed(42);np.random.seed(42)
        base=H.load_base(model)
        frozen=list(base.named_parameters())
        need(H.state_hash(frozen)==basehash,'BASE')
        net,pars=H.attach(base)
        endpoint(fix if cell.startswith('FIX-') else intact,site,cell,pars)
        net.requires_grad_(False)
        net.eval()
        expected=target(site,cell)
        before=mounted(net,pars,expected)
        count=[0,0]
        for i,p in enumerate(dev,1):
            d=docs[i+308]
            need(dig(p)==d['prefix'],'PREFIX')
            q,ids,raw,eos,t,places=decode(net,tok,p,generate,cell,i,count,w,clock)
            r=dict(cell=cell,seq=i,uid=d['uid'],prefix=dig(p),p=len(p),prior=dig(old[i-1]),model=before,
                   key=q['key'],calls=t,tokens=places,first_eos=eos,ids=dig(ids),raw_text=dig(raw),queue_digest=dig(q))
            private.append([r,q,ids,raw])
            H.append(w/'private.jsonl',private[-1],True)
            req.append(r);queue.append(q)
            clock()
            print('DONE',cell,i,*count,int(time.monotonic()-start),flush=True)
        after=mounted(net,pars,expected)
        need(H.state_hash(frozen)==basehash,'BASE_CHANGED')
        peak=torch.cuda.max_memory_allocated()
        del net,base,pars,frozen
        gc.collect()
        torch.cuda.empty_cache()
        clock()
        stats.append(dict(cell=cell,before=before,after=after,base=basehash,active=224,calls=count[0],
                          positions=count[1],ms=math.ceil((time.monotonic()-start)*1000),peak=peak))
        H.append(w/'cells.jsonl',stats[-1],True)
        signal.alarm(0)
    secrets.SystemRandom().shuffle(queue)
    H.append(w/'order.json',[q['key'] for q in queue],True)
    need((w/'private.jsonl').read_text()==jl(private) and (w/'cells.jsonl').read_text()==jl(stats),'PRIVATE')
    publish(hist,ref,doc,w)

def publish(hist,ref,doc,w):
    req=[];items={}
    for r,q,ids,raw in rows(w/'private.jsonl'):
        need(dig(ids)==r['ids'] and dig(raw)==r['raw_text'] and r['key']==q['key']
             and len(ids)==(r['calls'] if r['cell'].endswith('-V') else 640)
             and r['first_eos']==(ids.index(2) if 2 in ids else -1)
             and q['residual']==(5 in ids[:ids.index(2) if 2 in ids else len(ids)]),'PRIVATE_IDS')
        req.append(r);items[q['key']]=q
    queue=[items[k] for k in json.loads((w/'order.json').read_bytes())]
    data=rebuild(hist,ref,doc,req,queue,rows(w/'cells.jsonl'))
    need(filehash(w/'started.jsonl')==json.loads(data['run.json'])['ledger'],'STARTED')
    need(not OUT.is_symlink(),'OUT')
    OUT.mkdir(exist_ok=True)
    for k,b in data.items():
        p=OUT/k
        need(not p.is_symlink(),'LINK')
        if not p.exists():
            with p.open('xb') as f:f.write(b)
    verify(OUT,ref,doc,hist)

def check_files(hist,model,fix,intact,official):
    # Separate CPU process only. check.py changes torch/CUDA visibility at import.
    sys.path.insert(0,str(R/'native_cross'))
    import check
    need(Path(check.__file__).resolve()==R/'native_cross/check.py','IMPORT')
    site=hist[0]
    arch=check.schema(model)
    weights=fix/'adapter_model.safetensors'
    prov=check.js(check.FIX/'provenance.json')
    need(filehash(official)==C.UP and filehash(weights)==site['fix_file']
         and filehash(fix/'adapter_config.json')==prov['adapter_files']['adapter_config.json'],'FILES')
    need(check.adapter(weights,arch,True,prov['endpoint_tensor_sha256'],site['fix_state'],site['fix_trainable'])
         ==site['fix_common'] and check.adapter(intact,arch,False,{},site['intact_state'])==site['intact_state'],'PAIR')
    print('ENDPOINTS_OK')

def main(op,ref,doc,*args):
    hist=history()
    if op=='verify':verify(Path(args[0]),ref,doc,hist)
    elif op=='check':check_files(hist,*map(Path,args))
    elif op=='run':runtime(hist,ref,doc,*[Path(x).resolve() for x in args])
    elif op=='publish':publish(hist,ref,doc,Path(args[0]))
    else:raise ValueError('MODE')
if __name__=='__main__':main(*sys.argv[1:])
