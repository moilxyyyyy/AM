"""Second path. Only standard library and NumPy. No imports from first path."""
from pathlib import Path
import csv,random,hashlib,json,collections
import numpy as np
D=Path(__file__).resolve().parent
def rows(p,sep=','):
    with p.open() as f:return list(csv.DictReader(f,delimiter=sep))
def verify(ok,reason):
    if not ok:raise ValueError(reason)
def digest(v):return hashlib.sha256(v).hexdigest()
def audit(steps,coverage,summary,panel):
    lines=(D.parent/'experiment_artifacts/native_h0/lengths.jsonl').read_bytes()
    verify(digest(lines)=='152c3ebba2e58580816a7cd3d929ec4e43c717094798101604043b4a7ded425e','release')
    fit=[r for r in map(json.loads,lines.splitlines()) if r['part']=='fit']
    ns=np.array([r['p']+1+r['y'] for r in fit])
    verify(len(steps)==228 and len(coverage)==309 and len(fit)==309,'size')
    keys='prompt answer eos signal empty all_answer both exposures'.split()
    totals=np.zeros((309,8),dtype=np.int64)
    weighted=np.zeros(3)
    trace=[]
    for e in range(12):
        order=list(range(309))
        random.Random(42+e).shuffle(order)
        g=random.Random(2000042+e)
        stream=np.cumsum(ns[order])
        stops=[]
        for m in range(1,20):
            anchor=int(stream[-1])*m
            r=int(np.searchsorted(stream*19,anchor))
            stops.append(r if r and anchor-stream[r-1]*19<=stream[r]*19-anchor else r+1)
        start=0
        epoch=totals.sum(0)
        for j,end in enumerate(stops):
            step=steps[e*19+j]
            ix=order[start:end]
            start=end
            verify([int(step[k]) for k in ('epoch','step','micros','tokens')]==[e+1,j+1,len(ix),sum(ns[ix])],'batch')
            verify(list(map(int,step['lines'].split()))==[i+1 for i in ix],'order')
            acc=np.zeros(8,dtype=np.int64)
            for i in ix:
                p=.001+g.random()*.999
                flags=np.fromiter((g.random() for _ in range(ns[i])),dtype=np.float64)<p
                trace.append([e+1,j+1,i+1,p.hex(),digest(flags.tobytes())])
                y=fit[i]['y']
                b=flags[-y-1:-1].sum()
                z=int(flags[-1])
                a=flags.sum()-b-z
                weighted+=np.array([a,b,z])/p
                vec=np.array([a,b,z,b>0,not flags.any(),b==y,b>0 and z,1],dtype=np.int64)
                totals[i]+=vec
                acc+=vec
            verify(np.array_equal(acc,[int(step[k]) for k in keys]),'step counts')
        verify(np.array_equal(totals.sum(0)-epoch,[summary['epochs'][e][k] for k in keys]),'epoch counts')
    verify(list(np.rint(weighted*1000000/weighted.sum()))==summary['inverse_probability_mass_ppm'],'mass')
    verify(summary['digest']==digest(json.dumps(trace,separators=(',',':')).encode()),'noise')
    for i,x in enumerate(coverage):
        verify([int(x[k]) for k in ('line','p','y')]==[i+1,fit[i]['p'],fit[i]['y']],'source')
        verify(np.array_equal(totals[i],[int(x[k]) for k in keys]),'source counts')
    verify(np.array_equal(totals.sum(0),[summary['totals'][k] for k in keys]),'totals')
    for name,col in [('signal_hist',3),('eos_hist',2)]:
        verify(dict(collections.Counter(map(str,totals[:,col])))==summary[name],'hist')
    for field in ('tokens','micros','answer','eos','signal'):
        x=[int(t[field]) for t in steps]
        verify(summary['batch'][field]==dict(min=min(x),median=np.median(x),max=max(x),total=sum(x),
                                             p95=sorted(x)[216]),'quantiles')
    old=rows(D.parent/'native_h0/actions.tsv','\t')
    y=rows(D/'judgments.tsv','\t')
    verify(len(old)==len(panel)==266 and len(y)==len(set(r['row_key'] for r in y))==73,'pool')
    review={r['row_key']:r for r in y}
    counts=collections.Counter()
    for a,b in zip(old,panel):
        k=a['row_key']
        verify((k in review)==(a['flag']=='CHECK' or a['v2']!='YES'),'selection')
        v=review[k]['vote'] if k in review else 'legacy'
        op=a['action'].split(':')[0]
        if v=='U':dest='UNCERTAIN'
        elif op=='ADD':dest='EXCLUDE' if v=='X' else 'META' if v=='M' else 'ADD'
        else:dest='KEEP' if (v=='K' or (op=='KEEP' and v!='D')) else 'REMOVE'
        verify([b[f] for f in ('seq','action','row_key','vote','semantic')]==[a['seq'],a['action'],k,v,dest],'panel')
        counts[dest]+=1
    verify(counts==summary['evaluation']['semantic'],'denominators')
    print('REPLAY_OK',len(trace),len(panel),summary['digest'])
if __name__=='__main__':
    audit(rows(D/'steps.csv'),rows(D/'coverage.csv'),json.loads((D/'summary.json').read_text()),rows(D/'panel.csv'))
