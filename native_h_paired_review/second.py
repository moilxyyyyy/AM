"""Direct independent calculation from votes, source plans and raw text. No score imports."""
import itertools,json,random,csv
from pathlib import Path
from fractions import Fraction as F
D=Path(__file__).resolve().parent
R=D.parent
def parse(q):
    if q['residual'] or q['capped']:return
    try:
        p=json.loads(q['text'])
        if isinstance(p,list) and all(isinstance(x,list) and len(x)==3 and
            all(isinstance(y,str) and y.strip() for y in x[:2]) and
            (x[-1] is None or isinstance(x[-1],str)) for x in p):return p
    except ValueError:pass
def sub(xs,ys):
    a=xs.copy()
    for y in ys:
        if y in a:a.remove(y)
    return a
def hist(old,gold,p):
    def norm(rows):return [[None if v==None else ' '.join(v.casefold().split()) for v in x] for x in rows]
    o,g,z=map(norm,(old,gold,old if p is None else p))
    a,b,c,d=sub(g,o),sub(o,g),sub(z,o),sub(o,z)
    def overlap(x,y):return len(x)-len(sub(x,y))
    def f(x,y):return 0 if p is None else 2*overlap(x,y)/(len(x)+len(y))
    def signed(x,y):return [(True,k)for k in x]+[(False,k)for k in y]
    keep=sub(o,b)
    return dict(valid=p is not None,new_f1=f(a,c),state_f1=f(g,z),delta_f1=f(signed(a,b),signed(c,d)),
       triple_exact=int(p is not None and sorted(map(str,g))==sorted(map(str,z))),
       retained_num=overlap(keep,z),retained_den=len(keep),stale_num=overlap(b,sub(z,g)),stale_den=len(b))
def read(p):return [json.loads(s)for s in (R/p).read_bytes().splitlines()]
def calculate():
    ix=json.loads((R/'native_h0/inputs.json').read_text())
    dev=read(ix['dev'][0])
    gold={x['request_id']:x['gold_items']for x in read(ix['gold'][0])}
    votes=[];q=[];arms={}
    for name,branch,arm in [('native_h1',R/'gmem_research/audits/native_h1/advisor','INTACT'),('native_h_paired',D,'PAIRED')]:
        mapping={r['key']:r['arm'] for r in read(f'experiment_artifacts/{name}/bindings.jsonl')}
        for item,vote in zip(read(f'experiment_artifacts/{name}/queue.jsonl'),(branch/'votes.txt').read_text().splitlines(),strict=True):
            if mapping[item['key']]==arm:
                q.append(item);votes.append(vote);arms[item['key']]=arm
    assert len(arms)==114
    panel=list(csv.DictReader((R/'native_h0b/panel.csv').read_text().splitlines()))
    out={};variants={}
    for r,v in zip(q,votes):
        _,o,a,_,risk,_=v.split()
        i=r['seq'];key=(arms[r['key']],i)
        p=parse(r);src=dev[i-1]
        valid=p is not None
        assert valid==(o!='!')
        counts={k:[0,0]for k in ('KEEP','ADD','REMOVE')}
        u=[]
        for row in panel:
            if int(row['seq'])!=i:continue
            verb,j=row['action'].split(':')
            s=row['semantic'];new=verb=='ADD'
            yes=j in (a if new else o)
            if s=='UNCERTAIN':u.append((row['row_key'],new,yes))
            if s in counts:
                counts[s][1]+=1
                counts[s][0]+=int(valid and (yes != (s=='REMOVE')))
        good=valid and risk=='-' and all(counts[k][0]==counts[k][1] for k in ('KEEP','REMOVE'))
        raw=F(*counts['ADD'])
        out[key]=(dict(primary=raw if good else F(0),raw=raw,usable=good,counts={k:tuple(v)for k,v in counts.items()}),
            hist(src['O'],gold[src['request_id']],p))
        variants[key]=good,counts['ADD'],u
    def effect(state):
        n=F(0)
        for (arm,i),(ok,(h,d),u) in variants.items():
            if not ok:continue
            for k,new,yes in u:
                if new and state[k]:d+=1;h+=int(yes)
                if not new and state[k]!=yes:break
            else:n+=F(h if arm=='PAIRED' else -h,d)
        return n/57
    keys=sorted(x['row_key'] for x in panel if x['semantic']=='UNCERTAIN')
    assert len(keys)==9
    sensitivity=[effect(dict(zip(keys,b)))for b in itertools.product([0,1],repeat=9)]
    changes=[out['PAIRED',i][0]['primary']-out['INTACT',i][0]['primary']for i in range(1,58)]
    rng=random.Random(42)
    draws=sorted(sum(rng.choice(changes) for _ in changes)/57 for _ in range(10000))
    return out,dict(delta=sum(changes)/57,wins=sum(d>0 for d in changes),ties=sum(d==0 for d in changes),
        losses=sum(d<0 for d in changes),sensitivity=(min(sensitivity),max(sensitivity)),interval=(draws[249],draws[9749]))
