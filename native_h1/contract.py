"""CPU contract for field execution and public replay. No ML dependencies."""
import csv, hashlib, json, math, random, re
from pathlib import Path
from collections import Counter
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
B=ROOT/'native_h0b'
SEED=42
UP='d4d2d3c015511e63fe9237cd3197346148fb0c795b6c89e0b5ef4846be25252e'
LOCK='2f3820916d6c894097e9a29b081c1bbcc5fb35272a2140d403cff5efeb7073da'
TRACE='e02ecf740e8d57d03be98b2abe5e5b57855766cfcfd044ae620996c72e660617'
TARGETS='q_proj k_proj v_proj o_proj gate_proj up_proj down_proj'.split()
ARMS=('BASE','INTACT')
TRAIN_CAP=6*3600
EVAL_CAP=16*3600
GEN=dict(steps=32,gen_length=640,block_length=32,temperature=0.,cfg_scale=0.,
         remasking='low_confidence',mask_id=5,end_think_token_ids=None,
         end_think_logit_boost=0.,end_think_boost_power=2.)
def need(b,msg):
    if not b:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def filehash(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def wire(v):
    return json.dumps(v,ensure_ascii=False,separators=(',',':'),sort_keys=True,allow_nan=False)
def dig(v):return sha(wire(v).encode())
def hashok(v):return type(v)==str and re.fullmatch('[0-9a-f]{64}',v)
def lr(t):
    need(1<=t<=228,'STEP')
    value=5e-5*(t/12 if t<=12 else .5*(1+math.cos(math.pi*(t-12)/217)))
    return round(value,15)
def validate_tree():
    manifest=B/'MANIFEST.sha256'
    need(filehash(manifest)==LOCK,'0B')
    for line in manifest.read_text().splitlines():
        h,p=line.split('  ')
        need(filehash(B/p)==h,p)
    lp=ROOT/'experiment_artifacts/native_h0/lengths.jsonl'
    need(filehash(lp)=='152c3ebba2e58580816a7cd3d929ec4e43c717094798101604043b4a7ded425e','LENGTHS')
    docs=list(map(json.loads,lp.read_text().splitlines()))
    need([x['part'] for x in docs]==['fit']*309+['dev']*57,'POOL')
    need(len({x['uid'] for x in docs})==366 and all(x['fits'] and x['template_exact'] for x in docs),'UID')
    return docs
def schedule(docs,rows=None):
    if rows is None:rows=list(csv.DictReader((B/'steps.csv').read_text().splitlines()))
    need(len(rows)==228,'BATCHES')
    trace=[]; batches=[]
    for e in range(12):
        rng=random.Random(2000042+e)
        order=list(range(1,310))
        random.Random(SEED+e).shuffle(order)
        offset=0
        for j in range(19):
            row=rows[len(batches)]
            lines=list(map(int,row['lines'].split()))
            need((int(row['epoch']),int(row['step']))==(e+1,j+1),'EPOCH')
            need(12<=len(lines)<=20 and lines==order[offset:offset+len(lines)],'ORDER')
            offset+=len(lines)
            micros=[]; totals=Counter()
            for i in lines:
                v=docs[i-1]
                n=v['p']+v['y']+1
                q=.001+.999*rng.random()
                mask=bytes(rng.random()<q for _ in range(n))
                a=mask.count(1,0,v['p'])
                b=mask.count(1,v['p'],n-1)
                z=mask[-1]
                trace.append([e+1,j+1,i,q.hex(),sha(mask)])
                totals.update(dict(prompt=a,answer=b,eos=z,signal=int(b>0),both=int(b>0 and z),
                    empty=int(not(a+b+z)),all_answer=int(b==v['y']),tokens=n,micros=1,exposures=1))
                micros.append((i,q,mask))
            need(all(totals[k]==int(row[k]) for k in totals),'BATCH_MASS')
            t=len(batches)+1
            batches.append((dict(t=t,rate=lr(t).hex(),layout=dig(trace[-len(lines):]),**totals),micros))
        need(offset==309,'TAIL')
    need(dig(trace)==TRACE and sum(x['tokens'] for x,m in batches)==14476584,'NOISE')
    return batches
def verify_ids(v,ids):
    p=v['p']
    need(len(ids)==p+v['y']+1 and ids[-1]==2 and 5 not in ids and 2 not in ids[p:-1],'CLEAN')
    # Stage 0 digests encode integer lists as compact JSON.
    need((dig(ids[:p]),dig(ids[p:-1]),dig(ids))==(v['prefix'],v['target'],v['seq']),'IDS')
def corrupt(ids,m):
    need(len(m)==len(ids) and 5 not in ids and m.count(1)+m.count(0)==len(ids),'MASK')
    return [5 if f else x for x,f in zip(ids,m)]
def check_arch(names,count):
    need(count==41943040 and len(names)==448,'COUNT')
    keys=set()
    for name in names:
        m=re.fullmatch(r'.*\.layers\.(\d+)\.(self_attn|mlp)\.(\w+)\.lora_([AB])\.default\.weight',name)
        need(m is not None,'PARAM')
        i,kind,target,side=m.groups()
        need(kind==('self_attn' if target in TARGETS[:4] else 'mlp'),'TARGET')
        keys.add((int(i),target,side))
    need(keys=={(i,t,s) for i in range(32) for t in TARGETS for s in 'AB'},'MODULES')
def phase_guard(seconds,limit):
    need(0<=seconds<limit,'WALL_CAP')
def trim(raw,eos):
    need(type(raw)==str and bool(eos),'TEXT')
    return raw.split(eos,1)[0]
def expected_calls(n,p):
    need(type(n)==int and 32<=n<=640 and n%32==0 and p+640<=8192,'BLOCK')
    return n*p+32*32*(n//32)*(n//32+1)//2
def package(files):
    out={k:v.encode() for k,v in files.items()}
    out['MANIFEST.sha256']=''.join(sha(b)+'  '+k+'\n' for k,b in sorted(out.items())).encode()
    return out
def jl(rows):return ''.join(wire(r)+'\n' for r in rows)
def assemble(meta,steps,requests,queue):
    return package({'run.json':wire(meta)+'\n','steps.jsonl':jl(steps),
                    'bindings.jsonl':jl(requests),'queue.jsonl':jl(queue)})
def starts(batches,req):
    h=hashlib.sha256()
    n=0
    for spec,micros in batches:
        for line,q,mask in micros:
            n+=1
            h.update((wire(['train',n,spec['t'],line])+'\n').encode())
    n=0
    for r in req:
        for j in range(1,r['calls']+1):
            n+=1
            h.update((wire(['eval',n,r['arm'],r['seq'],j])+'\n').encode())
    return h.hexdigest()
def verify(data,ref,doc,docs,batches):
    need(set(data)=={'MANIFEST.sha256','run.json','steps.jsonl','bindings.jsonl','queue.jsonl'},'FILES')
    read=lambda f:list(map(json.loads,data[f+'.jsonl'].splitlines()))
    meta=json.loads(data['run.json'])
    steps,req,queue=map(read,('steps','bindings','queue'))
    need(data==assemble(meta,steps,req,queue),'MANIFEST')
    need(set(meta)==set('ref doc task lock generator noise settings adapter frozen initial train_count eval_count eval_tokens training_s eval_s peak_mib versions starts ledger queue_sha status'.split()),'META')
    need(meta['ref']==ref and meta['doc']==doc and meta['task']==filehash(HERE/'TASK.md')
         and meta['lock']==LOCK and meta['generator']==UP and meta['noise']==TRACE
         and wire(meta['settings'])==wire(GEN) and meta['status']=='WAIT_INDEPENDENT_REVIEW','VERSION')
    need(all(hashok(meta[k]) for k in ['adapter','frozen','initial','ledger','starts']),'HASH')
    need(meta['adapter']!=meta['initial'] and meta['queue_sha']==sha(data['queue.jsonl']),'QUEUE_HASH')
    need(len(meta['versions'])==5 and meta['versions'][1].split('+')[0]=='2.6.0' and meta['versions'][2:]==['4.57.0','0.17.1','0.22.2'] and all(re.fullmatch('[a-zA-Z0-9.+_-]{1,60}',x) for x in meta['versions']),'ENV')
    need(type(meta['peak_mib'])==int and 0<meta['peak_mib']<=100000,'PEAK')
    phase_guard(meta['training_s'],TRAIN_CAP)
    phase_guard(meta['eval_s'],EVAL_CAP)
    need(len(steps)==228 and meta['train_count']==3708,'TRAIN_COUNT')
    for (fixed,micros),r in zip(batches,steps):
        need(set(r)==set(fixed)|{'loss_e6','norm_e6','checkpoint'},'STEP_FIELDS')
        need(wire({k:r[k] for k in fixed})==wire(fixed),'STEP_SPEC')
        need(all(type(r[k])==int and r[k]>=0 for k in ('loss_e6','norm_e6')),'NUMERIC')
        need(hashok(r['checkpoint']) if r['t']==1 or r['t']%19==0 else r['checkpoint'] is None,'CKPT')
    need(steps[-1]['checkpoint']==meta['adapter'] and steps[0]['checkpoint']!=meta['initial'],'FINAL')
    need(len(req)==len(queue)==114,'REQUESTS')
    index={}
    for r in queue:
        need(set(r)=={'key','seq','text','capped','residual'} and hashok(r['key']) and type(r['text'])==str
             and type(r['capped'])==bool and type(r['residual'])==bool and type(r['seq'])==int,'QUEUE')
        index[r['key']]=r
    need(len(index)==114,'DUP')
    used=tok=0
    for j,r in enumerate(req):
        i=j%57
        a=ARMS[j//57]
        v=docs[309+i]
        need(set(r)==set('key seq arm uid prefix model calls tokens queue_digest ids raw_text eos'.split()),'FIELDS')
        need(r['seq']==i+1 and r['arm']==a and r['uid']==v['uid'] and r['prefix']==v['prefix'] and
             r['model']==meta['frozen' if a=='BASE' else 'adapter'],'BIND')
        need(r['key'] in index and hashok(r['ids']) and hashok(r['raw_text']),'KEY')
        q=index.pop(r['key'])
        need(q['seq']==i+1 and dig(q)==r['queue_digest'],'CONTENT')
        n=r['calls']
        need(expected_calls(n,v['p'])==r['tokens'],'BUDGET')
        need(type(r['eos'])==bool and q['capped']==(not r['eos']) and (r['eos'] or n==640),'STOP')
        used+=n;tok+=r['tokens']
    need(not index and used==meta['eval_count']<=72960 and tok==meta['eval_tokens']<=301603840,'TOTAL')
    need(meta['starts']==starts(batches,req),'STARTS')
    return used
def public(path,ref,doc):
    need(path.is_dir() and not path.is_symlink() and all(x.is_file() and not x.is_symlink() for x in path.iterdir()),'PATH')
    docs=validate_tree()
    return verify({p.name:p.read_bytes() for p in path.iterdir()},ref,doc,docs,schedule(docs))
