"""Advisor only. Descriptive summaries after independent verification. No launch."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from statistics import fmean
from collections import defaultdict
import json
import numpy as np
from check import verify, reference
from panel import inputs, need

PAIRS={'primary':('FD','D'), 'alone':('F','X'), 'D0':('D','X'), 'D1':('FD','F'),
       'swap':('F','D'), 'near':('near','L'), 'far':('far','L'), 'spatial':('near','far')}


def summary(pairs):
    groups=defaultdict(list)
    for seq,val in pairs:
        groups[seq].append(val)
    src={k:fmean(groups[k]) for k in sorted(groups)}
    x=np.array(list(src.values()))
    n=len(x)
    draws=np.random.Generator(np.random.PCG64(2701)).integers(n,size=(10000,n))
    return dict(sources=src,mean=fmean(x),positive=int(sum(x>0)),negative=int(sum(x<0)),
                zero=int(sum(x==0)),loo={k:fmean(v for j,v in src.items() if j!=k) for k in src if n>1},
                interval=np.quantile(x[draws].mean(1),[.025,.975],method='linear').tolist())


def metrics(records,rows):
    data=defaultdict(dict)
    for rec in records:
        data[rec['id']][rec['tag']]={v[0]:v for v in rec['rank']}
    result=[]
    for r in rows:
        i=r['id']
        obj=data[i]
        if 'F' not in obj:
            need(set(obj)=={'X'},'SKIP')
            continue
        out={}
        def g(v):
            return v[4]-v[6]
        def cont(v):
            return int(v[1]!=2)
        for key,(a,b) in PAIRS.items():
            for name,fn in [('g',g),('n',cont)]:
                vals=[fn(obj[a][j])-fn(obj[b][j]) for j in range(1,8)]
                out[key+'_'+name]=fmean(vals) if name=='g' else sum(vals)
                if key in ('near','far','spatial'):
                    out[key+'_p0_'+name]=fn(obj[a][0])-fn(obj[b][0])
        out['interaction']=out['primary_g']-out['alone_g']
        for t in ('L','near','far'):
            out[t+'_p0_top']=obj[t][0][1]
        result.append((r['seq'],i,r['picks'][2],out))
    need(len(result)==27 and len({s for s,*_ in result})==10,'UNITS')
    return result


def gate(table):
    p=table['primary_g']
    if p['mean']<=-0.5 and p['negative']>=8 and max(p['loo'].values())<0 and table['primary_n']['mean']>0:
        return 'REVIEW_FOR_DISCUSSION_ONLY'
    return 'HOLD'


def report(records,rows):
    items=metrics(records,rows)
    results={k:summary((s,v[k]) for s,i,f,v in items) for k in items[0][3] if not k.endswith('_top')}
    groups={name:summary((s,v['primary_g']) for s,i,f,v in items if (f==6087)==flag)
            for name,flag in [('6087',True),('others',False)]}
    excluded={str(token):fmean(summary((s,v['primary_g']) for s,i,f,v in items if f!=token)['sources'].values())
              for token in sorted({f for _,_,f,_ in items})}
    return dict(triggered=items,summary=results,token_groups=groups,exclude_token=excluded,
                token_concentration_hold=any(v>=0 for v in excluded.values()),
                numerical_gate=gate(results),phase2_authorized=False)


if __name__=='__main__':
    rows=inputs()[0]
    print(json.dumps(report(verify(Path(sys.argv[1]),sys.argv[2],sys.argv[3],reference(rows)),rows),
                     allow_nan=False))
