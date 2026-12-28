"""Read-only verifier. No imports from the project, panel generator or inference runner."""
import argparse
import collections
import hashlib
import json
import math
import re
from pathlib import Path

B = 'experiment_artifacts/ab_maskfix_b13/'
G = 'gmem_research/runs/ab_maskfix_b13/'
V = 'experiment_artifacts/fixv3_mix_value_only_01/'
LOCKS = {
 B+'infer/inputs.jsonl':'7f14f02efa1cc584ff6b7ae5f71b2a80baabd318a20a2c4b157735b4428268b0',
 B+'score/gold.jsonl':'8a46a1d53d1916d67b9f6fae2339d0c3499eb80b0d29b3201b709efa0d28b79c',
 B+'freeze/train.jsonl':'ad22563b1a01be2c10d9c88f49940f27d0f62bbf0258a97c463b00e596883289',
 V+'train/TRI/endpoint.json':'c835801978b49daa3bfec952396e45aee8cdc577f77f9d4f3722016a9726350a',
 G+'locks/endpoints.json':'2186d859c816714f7518e722a576db209a5fe06b95c9772cea4f3d2462695d9b',
 G+'env/model_fingerprints.json':'2cedfb3b0cf14accecdb76912e422111a3247a1ac6657cf307dee6a2c2408dfb'}
SEQS = [4,7,12,14,20,23,25,33,35,42,45,49,50]
FIRST = [11,6,8,6,4,16,10,8,6,10,12,9,6]
LAST = [12,10,10,8,8,20,14,12,10,12,18,11,10]
MOUNTS = {'TRI':'da4ac33c402382b8cfcf77fcbfc82e05a2857581657b5f69d968139827a03510',
          'BASE':'BASE','AR':'427eec567d979fcb3a891d95b44a71932e304fc2e34acabcfa7fa7143a199b6d'}

class Reject(ValueError):
    pass

def need(ok, rule):
    if not ok:
        raise Reject(rule)

def unique(pairs):
    d = dict(pairs)
    need(len(d)==len(pairs),'DUP_KEY')
    return d

def parse(b):
    return json.loads(b,object_pairs_hook=unique,parse_constant=lambda v:need(False,'NUMERIC'))

def lines(p):
    return [parse(b) for b in p.read_bytes().splitlines()]

def read(p):
    return parse(p.read_bytes())

def digest(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(4194304),b''):
            h.update(block)
    return h.hexdigest()

def stamp(a):
    return hashlib.sha256(json.dumps(a,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def sha(x):
    return isinstance(x,str) and bool(re.fullmatch('[0-9a-f]{64}',x))

def natural(x):
    return type(x) is int and x>=0

def panel(root, folder):
    for file,h in LOCKS.items():
        need(digest(root/file)==h,'SOURCE:'+file)
    x,g,t = (lines(root/f) for f in list(LOCKS)[:3])
    need(len(x)==len(g)==57 and len(t)==926,'SOURCES')
    need(not {u['group_key'] for u in g}.intersection(u['group_key'] for u in t),'OVERLAP')
    a = collections.Counter(u['plan']['n'] for u in t if u['mode']=='FILL')
    b = collections.Counter(len(u['G']) for u in g)
    need(a=={1:12,2:280,3:16} and b=={1:1,2:51,3:4,4:1},'MIX')
    for u,v in zip(x,g):
        need(all(u[z]==v[z] for z in ('request_id','O','H','N','plan')),'JOIN')
    blind = folder/'blind.jsonl'
    key = folder/'key.jsonl'
    cases,labels = lines(blind),lines(key)
    need(len(cases)==len(labels)==87 and len({r['id'] for r in cases})==87,'COVERAGE')
    out = {}
    for r,m in zip(cases,labels):
        need(set(r)=={'id','n','content'} and m['id']==r['id'],'BOUNDARY')
        n,kind = m['seq'],m['case']
        src = x[n-1]
        index = SEQS.index(n)
        local = kind in ('L0','L1')
        prefix,body = r['content'].split('\nDATA\n',1)
        expected_n = 2 if kind in ('AB','BA') or (kind=='U' and n!=49) else 1
        need(type(r['n']) is int and r['n']==expected_n,'N')
        payload = parse(body)
        need(payload=={'O':src['O'],'D':[],'H':[] if local else src['H'],
                      'N':src['N'][FIRST[index]:LAST[index]+1] if local else src['N']},'VIEW')
        cues = parse(prefix.split('\nTOPICS\n')[1])
        need(len(cues)==(0 if kind=='U' else expected_n),'CUE_COUNT')
        need(all(re.fullmatch('[a-z ]+',s) for s in cues),'CUE_FORM')
        out[r['id']] = (r,n,kind)
    # Fixed human-reviewed stimulus bytes. Do not accept a new manifest from the producer.
    need(digest(blind)=='65005a2c94420a1b917c841766c679cf8880540438fbcb6c115f3c7b1241ce35','STIMULI')
    need(digest(key)=='3fbd4a174aa8b8f07fa81ce60a904c5cdf7a4f3ef265c47d8f5a1a6cb6659bd8','MAPPING')
    return out

def asset_check(root,assets):
    import numpy as np
    from safetensors import safe_open
    config = read(root/(G+'env/model_fingerprints.json'))['files']
    inventory = {}
    for role,d in config.items():
        path = assets/'models'/('Qwen2.5-7B-Instruct' if role=='ar' else 'iLLaDA-8B-Instruct')
        for name,ref in d.items():
            if name.endswith(('.json','.py','.jinja','.txt','.safetensors')):
                need(digest(path/name)==ref['sha256'],'BASE:'+name)
                inventory[role+'/'+name] = ref['sha256']
        need({z.name for z in path.glob('*.safetensors')}=={k for k in d if k.endswith('.safetensors')},'SHARDS')
    for a in ('TRI','AR'):
        directory = assets/(B+'train/AR/adapter' if a=='AR' else '.local_runs/fixv3_mix_value_only_01/train/TRI/adapter')
        w = directory/'adapter_model.safetensors'
        ref = (read(root/(G+'locks/endpoints.json'))['endpoints']['AR']['adapter_model_sha256']
               if a=='AR' else read(root/(V+'train/TRI/endpoint.json'))['adapter_sha256'])
        need(digest(w)==ref,'ADAPTER_SHA')
        cfg = read(directory/'adapter_config.json')
        need(cfg['r']==16 and cfg['lora_alpha']==32 and cfg['lora_dropout']==0.05 and
             set(cfg['target_modules'])=={'q_proj','k_proj','v_proj','o_proj','gate_proj','up_proj','down_proj'}
             and not cfg.get('use_dora') and not cfg.get('use_rslora') and
             not cfg.get('rank_pattern') and not cfg.get('alpha_pattern') and cfg['bias']=='none','LORA')
        h=hashlib.sha256()
        with safe_open(str(w),framework='pt',device='cpu') as f:
            import torch
            need(len(f.keys())==(392 if a=='AR' else 448),'TENSORS')
            for k in sorted(f.keys()):
                v=f.get_tensor(k)
                need(bool(torch.isfinite(v).all()),'WEIGHT')
                h.update(k.encode())
                h.update(v.contiguous().view(torch.uint8).numpy().tobytes())
        need(h.hexdigest()==MOUNTS[a],'TENSOR_SHA')
        inventory[a] = [ref,h.hexdigest(),digest(directory/'adapter_config.json')]
    return inventory

def row_test(file, expected, token, ent, ban, width):
    import numpy as np
    need(digest(file)==expected,'ROW_SHA')
    s=np.fromfile(file,dtype='<f4').astype('float64')
    need(len(s)==width and np.isfinite(s).all(),'ROW_SHAPE')
    s[[v for v in ban if v<len(s)]]=-np.inf
    need(int(s.argmax())==token,'ROW_ARGMAX')
    z=s[np.isfinite(s)]
    z-=z.max()
    p=np.exp(z)
    p/=p.sum()
    need(abs(float(-p.dot(z-np.log(np.exp(z).sum())))-float.fromhex(ent))<0.0001,'ROW_ENTROPY')

def entropy(s):
    e=float.fromhex(s)
    need(math.isfinite(e) and 0<=e<13,'ENTROPY')
    return e

def diffusion(spans,trace,tokens,ban,initial=None,rows=None):
    need(len(trace)==64,'ROUNDS')
    res = {i:5 for a,b in spans for i in range(a,b+1)}
    need(len(res)==len(spans)*96 and all(b-a==95 for a,b in spans),'SPAN')
    prev=None
    for t,r in enumerate(trace,1):
        free={q for q,v in res.items() if v==5}
        k=math.ceil(len(free)/(65-t))
        need(r['t']==t and sha(r['x_sha256']) and sha(r['z_sha256']),'ROUND')
        need((prev is None or r['x_sha256']==prev) and (initial is None or stamp(initial)==r['x_sha256']),'CHAIN')
        rank=r['rank']
        need(len(rank)==len(free) and {z[0] for z in rank}==free,'POSITIONS')
        need(all(natural(q) and natural(v) and v<155136 and v not in ban and v!=5 for q,v,_ in rank),'TOKEN')
        order=[(entropy(e),q) for q,_,e in rank]
        need(order==sorted(order),'ORDER')
        need(k>0 and stamp(r['commits'])==stamp([z[:2] for z in rank[:k]]),'COMMIT')
        if initial is not None:
            need(set(r)=={'t','x_sha256','z_sha256','row','rank','commits'} and sha(r['row']),'ROW')
            if rows:
                row_test(rows/f'{t}.f32',r['row'],rank[0][1],rank[0][2],ban,155136)
        for q,v in r['commits']:
            res[q]=v
            if initial is not None:
                initial[q]=v
        prev=r['z_sha256']
        need(initial is None or stamp(initial)==prev,'AFTER')
    expected=[[res[q] for q in range(a,b+1)] for a,b in spans]
    need(stamp(expected)==stamp(tokens) and 5 not in res.values(),'TERMINAL')
    return 64

def ar_replay(c,trace,tokens,ban,rows=None):
    x=list(c['prefix'])
    t=0
    for j,(header,part) in enumerate(zip(c['headers'],tokens,strict=True)):
        x.extend(header)
        need(1<=len(part)<=96 and 151645 not in part[:-1] and (part[-1]==151645 or len(part)==96),'AR_END')
        for k,v in enumerate(part):
            need(natural(v) and v<152064 and v not in ban,'AR_TOKEN')
            need(t<len(trace),'AR_SHORT')
            a,b,h,w,e,d=trace[t]
            need((a,b,h,w)==(j,k,stamp(x),v),'AR_PREFIX')
            entropy(e)
            if k==0:
                need(sha(d),'AR_ROW')
                if rows:
                    row_test(rows/f'{t+1}.f32',d,v,e,ban,152064)
            else:
                need(d is None,'AR_EXTRA')
            x.append(v)
            t+=1
    need(t==len(trace),'AR_TRACE')
    return t

def validate_plan(obj,arm,panel_map,tok):
    ar=arm=='AR'
    cap=152064 if ar else 155136
    eos=151645 if ar else 2
    need(set(obj)=={'arm','eos','rows','special'} and obj['arm']==arm and obj['eos']==eos,'PLAN')
    need([c['id'] for c in obj['rows']]==list(panel_map),'PLAN_IDS')
    need(eos in obj['special'] and all(natural(v) for v in obj['special']),'SPECIAL')
    if tok is not None:
        need(sorted(set(tok.all_special_ids))==obj['special'] and tok.eos_token_id==eos,'SPECIAL_LOCAL')
    for c in obj['rows']:
        r=panel_map[c['id']][0]
        n=r['n']
        need(set(c)=={'prefix','id','headers'} and len(c['headers'])==n and all(c['headers']) and c['prefix'],'FIELDS')
        flat=c['prefix']+sum(c['headers'],[])
        need(len(flat)+96*n<=8192 and all(natural(v) and v<cap for v in flat),'LENGTH')
        need(ar or 5 not in flat,'MASK_INPUT')
        if tok is not None:
            rendered=tok.apply_chat_template([dict(content=r['content'],role='user')],
                add_generation_prompt=True,enable_thinking=False,tokenize=False)
            enc=lambda s:tok(s,add_special_tokens=False,return_attention_mask=False)['input_ids']
            need(c['prefix']==enc(rendered)+enc('COUNT\n%d'%n),'RENDER')
            need(c['headers']==[enc('\nSLOT %d\n'%i) for i in range(n)],'HEADER')

def verify_one(r,arm,c,special,tok=None,rows=None):
    need(set(r)=={'id','arm','mount','canvas','spans','tokens','texts','trace','wall'},'RAW_FIELDS')
    need(r['arm']==arm and r['id']==c['id'] and r['canvas']==stamp(c),'BIND')
    need(r['mount']==MOUNTS[arm] and math.isfinite(r['wall']) and r['wall']>0,'MOUNT')
    n=len(c['headers'])
    ar=arm=='AR'
    eos=151645 if ar else 2
    ban=set(special)-{eos}
    need(len(r['texts'])==len(r['tokens'])==n and all(type(s) is str for s in r['texts']),'SLOTS')
    if ar:
        need(r['spans']==[],'AR_SPAN')
        count=ar_replay(c,r['trace'],r['tokens'],ban,rows)
    else:
        x=c['prefix'][:]
        spans=[]
        for hdr in c['headers']:
            x+=hdr
            spans.append([len(x),len(x)+95])
            x+=[5]*96
        need(spans==r['spans'],'SPAN_BIND')
        count=diffusion(spans,r['trace'],r['tokens'],ban|{5},x,rows)
    if tok is not None:
        for ids,s in zip(r['tokens'],r['texts'],strict=True):
            part=ids[:ids.index(eos)] if eos in ids else ids
            need(tok.decode(part,skip_special_tokens=False,clean_up_tokenization_spaces=False)==s,'DECODE')
    return count

def inspect_results(root,run,phase,assets=None):
    entries=panel(root,run/'panel')
    report={'stage':phase,'semantic':'NOT_ASSESSED','panels':len(entries),'arms':{}}
    if phase=='panel':
        return report
    if phase=='assets':
        need(assets,'ASSET_PATH')
        report['verified_assets']=asset_check(root,assets)
        return report
    need(phase in ('plan','pilot','final'),'STAGE')
    report['mode']='LOCAL_CPU' if assets else 'PUBLIC_TRACE_ONLY'
    expected={rid for rid,(_,i,k) in entries.items() if
              (i,k) in {(4,'L0'),(4,'AB'),(49,'F0'),(49,'U')}}
    need(len(expected)==4,'PILOT')
    need({p.name for p in (run/'results').iterdir()}==set(MOUNTS),'ARMS')
    previous=None
    for arm in MOUNTS:
        directory=run/'results'/arm
        plan=read(directory/'plan.json')
        tok=None
        if assets:
            from transformers import AutoTokenizer
            tok=AutoTokenizer.from_pretrained(str(assets/'models'/('Qwen2.5-7B-Instruct' if arm=='AR' else 'iLLaDA-8B-Instruct')),
                                            local_files_only=True,trust_remote_code=arm!='AR')
        validate_plan(plan,arm,entries,tok)
        if arm=='TRI':
            previous=plan
        if arm=='BASE':
            need(dict(previous,arm=arm)==plan,'MATCH')
        phases={'plan':[], 'pilot':['pilot'],'final':['pilot','rest']}[phase]
        names={'plan.json'}
        total=nt=forwards=0
        for mode in phases:
            ids=[i for i in entries if (i in expected)==(mode=='pilot')]
            name=mode+'-session.json'
            names.add(name)
            session=read(directory/name)
            need(session['ids']==ids and session['mount']==MOUNTS[arm] and
                 0<session['start']<session['end'] and session['peak_bytes']>0 and session['device'],'SESSION')
            for c in plan['rows']:
                if c['id'] not in ids:
                    continue
                name=c['id']+'.json'
                names.add(name)
                r=read(directory/name)
                try:
                    forwards+=verify_one(r,arm,c,plan['special'],tok,run/'rows'/arm/c['id'] if assets else None)
                except Exception as exc:
                    raise Reject(f'{arm}/{name}: {exc}') from exc
                total+=1
                nt+=len(c['headers'])
        need({p.name for p in directory.iterdir()}==names,'EXTRA_OR_MISSING')
        report['arms'][arm]={'requests':total,'slots':nt,'forwards':forwards,
            'files':{name:digest(directory/name) for name in sorted(names)}}
    return report

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('phase',choices=['panel','assets','plan','pilot','final'])
    ap.add_argument('root',type=Path)
    ap.add_argument('run',type=Path)
    ap.add_argument('--assets',type=Path)
    args=ap.parse_args()
    print(json.dumps(inspect_results(args.root,args.run,args.phase,args.assets),sort_keys=True,indent=2))
