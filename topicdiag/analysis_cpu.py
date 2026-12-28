"""Read-only, descriptive scores. No generation judgements are inferred from strings."""
from verify import verify,lines,read,OLD,MOUNTS,need
from pathlib import Path
import numpy as np
import collections,sys,json,statistics

def score(w,arm):
    free=[]
    for k in lines(w/'free/panel/key.jsonl'):
        d=read(w/'free'/arm/(k['id']+'.json'))
        old=read(OLD/'results'/arm/(k['old']+'.json'))
        stop=151645 if arm=='AR' else 2
        t=d['tokens'][0]
        try:
            j=json.loads(d['texts'][0])
            valid=stop in t and type(j)==list and len(j)==3 and all(type(v)==str and v.strip() for v in j[:2]) and (
                    j[2] is None or type(j[2])==str and bool(j[2].strip()))
        except ValueError:
            valid=False
        free.append(dict(**k,same_old=d['tokens']==old['tokens'],end=t.index(stop) if stop in t else None,legal=bool(valid)))
    grouped=collections.defaultdict(list)
    for k in lines(w/'choice/panel/key.jsonl'):
        r=read(w/'choice'/arm/(k['id']+'.json'))
        s=r['scores']
        truth=k['answer']
        pick=k['order'][r['winner']] if r['ties']==1 else -1
        margin=s[truth]-max(f for j,f in enumerate(s) if j!=truth)
        grouped[k['kind'],k['seq'],k['target']].append(dict(ok=int(margin>0),pick=pick,margin=margin,
                            letter=r['winner'] if r['ties']==1 else -1,tie=int(r['ties']>1)))
    per=[]
    for (kind,i,j),rows in grouped.items():
        need(len(rows)==4,'ROTATIONS')
        hits=sum(r['ok'] for r in rows)
        per.append(dict(kind=kind,seq=i,target=j,hits=hits,consistent=len({r['pick'] for r in rows})==1 and
                        rows[0]['pick']!=-1,major=hits>=3,rotations=rows))
    agg={}
    for kind in ['toy','within','false','rival','empty']:
        samples=[r for r in per if r['kind']==kind]
        rot=[y for r in samples for y in r['rotations']]
        agg[kind]=dict(total=len(rot),hits=sum(r['hits'] for r in samples),major=sum(r['major'] for r in samples),
                       stable=sum(r['consistent'] for r in samples),letters=dict(collections.Counter(r['letter'] for r in rot)),
                       ties=sum(r['tie'] for r in rot),foil=sum(r['pick']==2 for r in rot),
                       median_margin=statistics.median(r['margin'] for r in rot))
    delta={}
    for x,y in [('within','rival'),('false','rival')]:
        a={s['seq'] for s in per if s['kind']==x}
        d=np.array([sum(s['hits']*(1 if s['kind']==x else -1) for s in per
                    if s['kind'] in [x,y] and s['seq']==i)/8 for i in sorted(a)])
        idx=np.random.Generator(np.random.PCG64(2701)).integers(0,12,(10000,12))
        left=(d.sum()-d)/11
        delta[x+'-minus-'+y]=dict(per_source=d.tolist(),mean=float(d.mean()),
              interval=np.percentile(d[idx].mean(axis=1),[2.5,97.5]).tolist(),leave_one_out=[float(left.min()),float(left.max())])
    return dict(free=free,items=per,summary=agg,paired=delta)

if __name__=='__main__':
    w=Path(sys.argv[1])
    verify(w,'choice-rest')
    with Path(sys.argv[2]).open('x') as f:
        json.dump({arm:score(w,arm) for arm in MOUNTS},f,allow_nan=False)
