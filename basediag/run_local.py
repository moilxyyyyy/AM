"""Offline one-device producer. No scoring, no reference access, no training."""
import argparse
import hashlib
import json
import os
import time
from pathlib import Path

BLIND = '65005a2c94420a1b917c841766c679cf8880540438fbcb6c115f3c7b1241ce35'
PILOT = {'976476b9310a1024382f806f','cd6b091492cf990eca45c888',
         '15ec335195a64dc625753bb1','2915b97e694385f2548b607f'}
MODELS = {'TRI':'iLLaDA-8B-Instruct','BASE':'iLLaDA-8B-Instruct','AR':'Qwen2.5-7B-Instruct'}

def sha(b):
    return hashlib.sha256(b).hexdigest()

def encode(x):
    return json.dumps(x, ensure_ascii=False, separators=(',',':'), allow_nan=False).encode()

def stamp(x):
    return sha(encode(x))

def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)

def publish(dest, obj):
    b = encode(obj)+b'\n'
    temp = dest.with_suffix('.part')
    with temp.open('xb') as f:
        f.write(b)
        f.flush()
        os.fsync(f.fileno())
    os.link(temp, dest)
    temp.unlink()

def canvas(tok, r, ar):
    # No hidden drop plan. Avoid splitting the user prompt into token chunks.
    p = tok.apply_chat_template([{'role':'user','content':r['content']}],
        tokenize=True, add_generation_prompt=True, enable_thinking=False)
    p = list(p if isinstance(p,list) else p['input_ids'])
    n = r['n']
    hdr = [tok.encode(f'\nSLOT {i}\n',add_special_tokens=False) for i in range(n)]
    prefix = p + tok.encode('COUNT\n'+str(n),add_special_tokens=False)
    require(len(prefix)+sum(map(len,hdr))+96*n<=8192,'LENGTH')
    require(ar or 5 not in prefix+sum(hdr,[]),'MASK_IN_INPUT')
    return dict(id=r['id'],prefix=prefix,headers=hdr)

def run_one(backend, c, arm, mounted, local):
    import torch
    from gmem.experiment.h_explore_eval_generate import _choose
    tok = backend.tokenizer
    eos = backend.eos_id
    ar = arm=='AR'
    banned = (set(tok.all_special_ids)| (set() if ar else {5}))-{eos}
    x = list(c['prefix'])
    local.mkdir(exist_ok=False,parents=True)
    def save(row, i):
        b = row.detach().float().cpu().contiguous().numpy().astype('<f4').tobytes()
        with (local/f'{i}.f32').open('xb') as f:
            f.write(b)
        return sha(b)
    def forward():
        return backend.raw_logits(torch.tensor(x,dtype=torch.long,device=backend.device))
    trace, spans, ids = [], [], []
    if ar:
        for j,h in enumerate(c['headers']):
            x.extend(h)
            new = []
            for k in range(96):
                row = forward()[-1].clone()
                require(bool(torch.isfinite(row).all()),'NONFINITE')
                ent,v = _choose(row,banned,eos)
                check = save(row,len(trace)+1) if k==0 else None
                trace.append([j,k,stamp(x),v,ent.hex(),check])
                x.append(v)
                new.append(v)
                if v==eos:
                    break
            ids.append(new)
    else:
        require(backend.mask_id==5 and eos==2,'IDS')
        for h in c['headers']:
            x.extend(h)
            spans.append([len(x),len(x)+95])
            x.extend([5]*96)
        pool = [q for a,b in spans for q in range(a,b+1)]
        for t in range(1,65):
            free = [q for q in pool if x[q]==5]
            k = (len(free)+64-t)//(65-t)
            logits = forward()
            require(logits.shape[-1]==155136 and bool(torch.isfinite(logits[pool]).all()),'LOGITS')
            ranked = []
            for q in free:
                ent,v = _choose(logits[q],banned,eos)
                ranked.append([q,v,ent.hex()])
            ranked.sort(key=lambda z:(float.fromhex(z[2]),z[0]))
            changes = [a[:2] for a in ranked[:k]]
            check = save(logits[changes[0][0]],t)
            del logits
            before = stamp(x)
            for q,v in changes:
                x[q] = v
            trace.append(dict(t=t,x_sha256=before,rank=ranked,commits=changes,
                              z_sha256=stamp(x),row=check))
        ids = [x[a:b+1] for a,b in spans]
    def text(v):
        return tok.decode(v[:v.index(eos)] if eos in v else v,
                          skip_special_tokens=False, clean_up_tokenization_spaces=False)
    return dict(id=c['id'],arm=arm,mount=mounted,canvas=stamp(c),spans=spans,
                tokens=ids,texts=list(map(text,ids)),trace=trace)

def main():
    p = argparse.ArgumentParser()
    p.add_argument('phase', choices=['plan','pilot','rest'])
    p.add_argument('arm',choices=MODELS)
    p.add_argument('run',type=Path)
    p.add_argument('assets',type=Path)
    args = p.parse_args()
    run,assets,arm = args.run.resolve(),args.assets.resolve(),args.arm
    data = (run/'panel/blind.jsonl').read_bytes()
    require(sha(data)==BLIND,'PANEL')
    records = list(map(json.loads,data.splitlines()))
    model_dir = assets/'models'/MODELS[arm]
    ar = arm=='AR'
    out = run/'results'/arm
    out.mkdir(exist_ok=True,parents=True)
    if args.phase=='plan':
        from transformers import AutoTokenizer
        tok = AutoTokenizer.from_pretrained(str(model_dir),trust_remote_code=not ar,local_files_only=True)
        rows = [canvas(tok,r,ar) for r in records]
        publish(out/'plan.json',dict(arm=arm,rows=rows,eos=tok.eos_token_id,special=sorted(set(tok.all_special_ids))))
        return
    import torch
    from gmem.models.adapters import Backend
    from gmem.ab_b13.train import state_digest
    from peft import PeftModel
    from peft.utils import get_peft_model_state_dict
    require(torch.cuda.device_count()==1,'ONE_VISIBLE_DEVICE')
    plan = json.loads((out/'plan.json').read_bytes())
    jobs = [(c,r) for c,r in zip(plan['rows'],records,strict=True)
            if (c['id'] in PILOT)==(args.phase=='pilot')]
    require(len(jobs)==(4 if args.phase=='pilot' else 83),'COUNT')
    if args.phase=='rest':
        require(all((out/(rid+'.json')).is_file() for rid in PILOT),'NO_PILOT')
    dest = out/(args.phase+'-session.json')
    require(not dest.exists() and not any((out/(c['id']+'.json')).exists() for c,_ in jobs),'EXISTS')
    start = time.time()
    backend = Backend('ar' if ar else 'illada',str(model_dir),'cuda:0').load()
    model = backend.model
    mount = 'BASE'
    if arm!='BASE':
        if ar:
            folder = assets/'experiment_artifacts/ab_maskfix_b13/train/AR/adapter'
            expected = '427eec567d979fcb3a891d95b44a71932e304fc2e34acabcfa7fa7143a199b6d'
        else:
            folder = assets/'.local_runs/fixv3_mix_value_only_01/train/TRI/adapter'
            expected = 'da4ac33c402382b8cfcf77fcbfc82e05a2857581657b5f69d968139827a03510'
        require((folder/'adapter_config.json').is_file(),'ADAPTER')
        model = PeftModel.from_pretrained(model,str(folder),is_trainable=False,local_files_only=True)
        backend.model = model
        def mounted():
            layers = [m for m in model.modules() if hasattr(m,'lora_A') and 'default' in m.lora_A]
            require(len(layers)==(196 if ar else 224) and all(not m.disable_adapters and not m.merged and 'default' in m.active_adapters for m in layers),'LORA_INACTIVE')
            return state_digest(get_peft_model_state_dict(model).items())
        mount = mounted()
        require(mount==expected,'BAD_MOUNT')
    model.eval()
    require(not model.training and plan['eos']==backend.eos_id and
            sorted(set(backend.tokenizer.all_special_ids))==plan['special'],'MODEL')
    with torch.inference_mode():
        for c,r in jobs:
            require(canvas(backend.tokenizer,r,ar)==c,'PLAN')
            t0 = time.monotonic()
            result = run_one(backend,c,arm,mount,run/'rows'/arm/c['id'])
            result['wall'] = time.monotonic()-t0
            publish(out/(c['id']+'.json'),result)
            print(arm,c['id'],flush=True)
    require(arm=='BASE' or mounted()==mount,'EXIT_MOUNT')
    publish(dest,dict(ids=[c['id'] for c,_ in jobs],mount=mount,start=start,end=time.time(),
                      device=os.getenv('CUDA_VISIBLE_DEVICES'),peak_bytes=torch.cuda.max_memory_allocated()))

if __name__=='__main__':
    main()
