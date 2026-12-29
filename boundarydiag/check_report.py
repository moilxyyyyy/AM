"""Recompute from raw records and signed-off judgments without score/evaluate imports."""
import sys,json,math
from pathlib import Path
from collections import defaultdict
from statistics import fmean
import numpy as np
from history import need,read,lines,P,stamp
from audit_boundary import public


def compare(x,y):
    if isinstance(x,dict):
        need(type(y)==dict and x.keys()==y.keys(),'FIELDS')
        for k in x:compare(x[k],y[k])
    elif isinstance(x,list):
        need(type(y)==list and len(x)==len(y),'SIZE')
        for a,b in zip(x,y):compare(a,b)
    elif type(x)==float:
        need(type(y)==float and math.isclose(x,y,abs_tol=1e-10,rel_tol=1e-12),'NUMBER')
    else:need(type(x)==type(y) and x==y,'VALUE')


def stats(groups):
    ids=sorted(groups)
    z=[fmean(groups[k]) for k in ids]
    n=len(ids)
    avg=fmean(z)
    pos=sum(u>0 for u in z)
    zero=z.count(0)
    loo=[fmean(z[:j]+z[j+1:]) for j in range(n)] if n>1 else []
    draws=np.random.default_rng(2701).choice(z,size=(10000,n))
    band=np.percentile(draws.sum(axis=1)/n,[2.5,97.5]).tolist()
    keep=[x for i,x in zip(ids,z) if i not in {33,50}]
    return dict(n=n,sources=dict(zip(map(str,ids),z)),mean=avg,interval=band,sign=[pos,zero,n-pos-zero],
                loo=loo,exclude33_50=fmean(keep) if keep else None,
                lines=[avg>=q-1e-12 and pos>=4 and min(loo,default=0)>0 for q in [.05,.1,.15]])


def check(w,annotations,result):
    flags='omission repeat invented stale wrong_topic fragment'.split()
    labels={a['binding']:a for a in annotations}
    need(len(labels)==len(annotations)==96,'COUNT')
    data=defaultdict(lambda:defaultdict(list))
    gains=[]
    losses=[]
    seen={}
    for k,item in zip(lines(P/'free/panel/key.jsonl'),result['rows'],strict=True):
        i=k['id']
        seq=k['seq']
        raw=read(w/'runs'/(i+'.json'))
        trig=bool(raw['early'])
        expected=dict(k,trigger=trig)
        vals=[]
        for m in ['natural','early']:
            b=raw[m] if raw[m] else raw['natural']
            y=b['tokens']
            t=b['text']
            tag=stamp([i,m,y,t])
            a=labels[tag]
            f=a['fact']
            need(set(a)==set(flags+['binding','reason','fact']) and f in ['partial','unclear','no','yes']
                 and isinstance(a['reason'],str) and a['reason'].strip() and all(type(a[s])==bool for s in flags)
                 and (f!='yes' or not any(a[s] for s in flags if s!='repeat')),'RUBRIC')
            key=(i,t)
            votes=[f]+[a[s] for s in flags]
            need(seen.setdefault(key,votes)==votes,'CONSISTENCY')
            try:
                arr=json.loads(t)
                ok=isinstance(arr,list) and len(arr)==3 and all(isinstance(v,str) and v.strip()
                    for v in (arr[:2] if arr[2] is None else arr))
            except ValueError:ok=False
            later={s['write'][0] for s in b['steps'] if s['t']>56}
            left=min(j for j,v in enumerate(y) if v==2 and j not in later)
            expected[m]=dict(text=t,end=y.index(2),legal=ok,binding=tag,left56=left,yes=f=='yes',joint=ok and f=='yes')
            vals.append(dict(expected[m],partial=f in ['yes','partial'],unclear=f in ['yes','unclear'],
                             **{s:a[s] for s in flags}))
        group='short' if vals[0]['end']<8 else 'long'
        d={s:vals[1][s]-vals[0][s] for s in vals[0] if s not in ['text','binding']}
        if d['yes']==1:gains.append(i)
        if d['yes']==-1:losses.append(i)
        for s in flags+['partial','unclear','yes']:data[s][seq].append(d[s])
        for s in [group,k['kind']]:data[s][seq].append(d['yes'])
        bins=['all']
        if trig:
            bins+=['trigger',group+'_trigger']
            expected['promote']=raw['early']['steps'][0]['write']
            gaps=[]
            for q in range(8):
                scores=[r[3][1]-r[3][3] for rank in (raw['root'],raw['natural']['steps'][1]['rank'],
                         raw['early']['steps'][1]['rank']) for r in rank if r[0]==q]
                if len(scores)==3:gaps.append([q,*scores])
            expected['gaps']=gaps
            for s in bins[1:]:
                for name,a,b in [('contrast',3,2),('promoted',3,1),('eos',2,1)]:
                    data[s+'_'+name][seq].append(fmean(x[a]-x[b] for x in gaps))
        for s in bins:
            for name in ['yes','joint','left56','legal','end']:data[s+'_metrics.'+name][seq].append(d[name])
        compare(expected,item)
    out=dict(rescued=gains,damaged=losses)
    for name,groups in data.items():
        if '.' in name:
            a,b=name.split('.')
            out.setdefault(a,{})[b]=stats(groups)
        else:out[name]=stats(groups)
    main=out['yes']
    decision='HOLD'
    if main['mean']<=0:decision='STOP_PULSE'
    elif (main['mean']>=.1 and main['sign'][0]>=4 and min(main['loo'])>0 and main['exclude33_50']>0
          and all(out[x]['mean']<=0 for x in ['stale','invented'])
          and all(out[x]['mean']>0 for x in ['partial','unclear'])):decision='REPLICATE_ONLY'
    out['decision']=decision
    compare(out,result['metrics'])
    need(set(result)=={'rows','metrics'},'REPORT')
    return decision


if __name__=='__main__':
    w=Path(sys.argv[1])
    public(w,sys.argv[2])
    print(check(w,lines(Path(sys.argv[3])),read(Path(sys.argv[4]))))
