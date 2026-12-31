"""Independent release audit, without importing field code or scoring either arm."""
from pathlib import Path
from hashlib import sha256
import csv,json,math,random,statistics as st
from collections import Counter
D=Path(__file__).resolve().parent
R=D.parents[3]
O=R/'experiment_artifacts/native_h1'
B=R/'native_h0b'
def sha(b):return sha256(b).hexdigest()
def wire(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def lines(p):return list(map(json.loads,p.read_bytes().splitlines()))
def check(c,s):
    if not c:raise ValueError(s)
def pins(p,pin):
    check(sha(p.read_bytes())==pin,'pin')
    for s in p.read_text().splitlines():
        h,n=s.split('  ')
        check(sha((p.parent/n).read_bytes())==h,n)
def audit():
    pins(B/'MANIFEST.sha256','2f3820916d6c894097e9a29b081c1bbcc5fb35272a2140d403cff5efeb7073da')
    pins(O/'MANIFEST.sha256','4b2fc1847e4634e12348edfbf1dd53a1cb29d372cc355094e0ce440d34e8c868')
    p=R/'experiment_artifacts/native_h0/lengths.jsonl'
    check(sha(p.read_bytes())=='152c3ebba2e58580816a7cd3d929ec4e43c717094798101604043b4a7ded425e','length')
    v=lines(p)
    r=json.loads((O/'run.json').read_bytes())
    check(r['task']==sha((R/'native_h1/TASK.md').read_bytes())=='c6bd15483474863c4518e2dc336d2ff15b236f6d98d005c8a944226745e98ba3','task')
    check(r['ref']=='73ca2e10b3290a93e2d540d5941ddb2f49fa8593' and r['doc']=='186e6d625861687acb2ebf8beb2a4f66d5c5cd5b','versions')
    check(r['generator']=='d4d2d3c015511e63fe9237cd3197346148fb0c795b6c89e0b5ef4846be25252e' and r['settings']==dict(steps=32,block_length=32,gen_length=640,temperature=0,cfg_scale=0,mask_id=5,remasking='low_confidence',end_think_token_ids=None,end_think_logit_boost=0,end_think_boost_power=2),'generator')
    train=lines(O/'steps.jsonl')
    grid=list(csv.DictReader((B/'steps.csv').read_text().splitlines()))
    check(len(train)==len(grid)==228,'steps')
    journal=sha256()
    n=0;trace=[];stats=Counter()
    for t,(x,y) in enumerate(zip(train,grid),1):
        e,j=divmod(t-1,19)
        if not j:
            rng=random.Random(2000042+e)
            order=list(range(1,310))
            random.Random(42+e).shuffle(order)
        seq=list(map(int,y['lines'].split()))
        check(seq==order[:len(seq)],'order')
        del order[:len(seq)]
        check(j!=18 or not order,'epoch')
        expected=5e-5*(t/12 if t<=12 else math.cos(math.pi*(t-12)/434)**2)
        check(x['t']==t and abs(float.fromhex(x['rate'])-expected)<5.1e-16 and x['norm_e6']>0 and x['loss_e6']>0,'rate')
        check((x['checkpoint'] is not None)==(t==1 or j==18),'checkpoint')
        counts=Counter()
        for i in seq:
            n+=1
            journal.update(wire(['train',n,t,i])+b'\n')
            z=v[i-1]
            q=.001+rng.random()*.999
            m=[bytes(int(rng.random()<q) for _ in range(k)) for k in (z['p'],z['y'],1)]
            trace.append([e+1,j+1,i,q.hex(),sha(b''.join(m))])
            a,b,c=map(sum,m)
            counts.update(dict(micros=1,exposures=1,prompt=a,answer=b,eos=c,signal=int(b>0),both=int(b*c>0),
                               empty=int(a+b+c==0),all_answer=int(b==z['y']),tokens=z['p']+z['y']+1))
        check(all(x[k]==int(y[k])==s for k,s in counts.items()) and sha(wire(trace[-len(seq):]))==x['layout'],'layout')
        stats.update(counts)
    check(r['noise']==sha(wire(trace))==json.loads((B/'summary.json').read_text())['digest'] and n==r['train_count']==3708,'noise')
    snaps=[x['checkpoint'] for x in train if x['checkpoint']]
    check(len(set(snaps+[r['initial']]))==14 and snaps[-1]==r['adapter']=='33c3f53f9ac89f80a94cf2bd72decb810ed79804f1b1b2b5c7c334d78252b3a1','snapshot')
    queue=lines(O/'queue.jsonl')
    qmap={x['key']:x for x in queue}
    req=lines(O/'bindings.jsonl')
    check(len(queue)==len(qmap)==len(req)==114 and r['queue_sha']==sha((O/'queue.jsonl').read_bytes()),'queue')
    calls=tok=0
    for m,u in enumerate(req):
        arm,idx=divmod(m,57)
        src=v[309+idx]
        item=qmap.pop(u['key'])
        check(u['arm']==('BASE','INTACT')[arm] and u['seq']==item['seq']==idx+1 and
              u['uid']==src['uid'] and u['prefix']==src['prefix'] and sha(wire(item))==u['queue_digest']
              and r[('frozen','adapter')[arm]]==u['model'],'binding')
        check(32<=u['calls']<=640 and not u['calls']%32 and (u['eos'] or u['calls']==640) and item['capped']!=u['eos'],'block')
        if not u['eos']:check(sha(wire(item['text']))==u['raw_text'],'capped raw')
        total=0
        for step in range(u['calls']):
            calls+=1
            journal.update(wire(['eval',calls,u['arm'],idx+1,step+1])+b'\n')
            total+=src['p']+32*(step//32+1)
        check(total==u['tokens'],'work')
        tok+=total
    check(journal.hexdigest()==r['starts'] and not qmap,'starts')
    check(calls==r['eval_count']<=72960 and tok==r['eval_tokens']<=301603840 and r['training_s']<21600 and r['eval_s']<57600,'caps')
    return dict(train=stats,steps=len(train),epochs_mean_step_loss=[round(st.mean(x['loss_e6'] for x in train[e:e+19])/1e6,6) for e in range(0,228,19)],
        grad_norm_range=[f(x['norm_e6'] for x in train)/1e6 for f in (min,max)],norm_above_one=sum(x['norm_e6']>1000000 for x in train),
        snapshots=len(snaps),blocks=calls//32,eval=calls,tokens=tok,starts=r['starts'],adapter=r['adapter'],seconds=[r['training_s'],r['eval_s']])
if __name__=='__main__':print(json.dumps(audit(),sort_keys=True,indent=2))
