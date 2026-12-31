"""INTACT CPU accounting only, no training backend."""
import sys,csv,json,math,random,io
from pathlib import Path
from collections import Counter
from itertools import accumulate
sys.path.insert(0,str(Path(__file__).resolve().parent))
from bind import D,check,h,sealed

def wire(x):return json.dumps(x,separators=(',',':'),sort_keys=True,ensure_ascii=False).encode()
def emit(rows):
    buf=io.StringIO()
    w=csv.DictWriter(buf,fieldnames=list(rows[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()
def dist(v):
    v=sorted(v)
    return dict(min=v[0],median=(v[len(v)//2]+v[(len(v)-1)//2])/2,p95=v[math.ceil(.95*len(v))-1],max=v[-1],total=sum(v))
def group(order,sizes):
    edges=list(accumulate((sizes[i] for i in order),initial=0))
    n=math.ceil(edges[-1]/65536)
    cuts=[min(range(len(edges)),key=lambda k:abs(edges[k]*n-j*edges[-1])) for j in range(n+1)]
    check(all(a<b for a,b in zip(cuts,cuts[1:])),'empty batch')
    return [order[a:b] for a,b in zip(cuts,cuts[1:])]
def simulate(fit):
    sz=[r['p']+r['y']+1 for r in fit]
    check(len(sz)==309 and max(sz)<=8192 and sum(sz)==1206382,'length')
    mass=[]
    src=[Counter() for _ in fit]
    batches=[]; trace=[]; epochs=[]; by_source=[]
    for e in range(12):
        order=list(range(309))
        random.Random(42+e).shuffle(order)
        groups=group(order,sz)
        check(len(groups)==19 and sum(groups,[])==order,'layout')
        rng=random.Random(2000042+e)
        stat=Counter()
        for j,ids in enumerate(groups,1):
            n=sum(sz[i] for i in ids)
            s=Counter()
            for i in ids:
                r=fit[i]
                p=.001+.999*rng.random()
                flags=bytes(rng.random()<p for _ in range(sz[i]))
                a=flags.count(1,0,r['p'])
                b=flags.count(1,r['p'],-1)
                z=flags[-1]
                check(a+b+z==sum(flags),'split')
                mass.append((a/p,b/p,z/p))
                trace.append([e+1,j,i+1,p.hex(),h(flags)])
                vals=dict(prompt=a,answer=b,eos=z,signal=int(b>0),empty=int(not(a+b+z)),
                          all_answer=int(b==r['y']),both=int(b>0 and z),exposures=1)
                for target in [src[i],s,stat]:target.update(vals)
            batches.append(dict(epoch=e+1,step=j,micros=len(ids),tokens=n,**s,
                                lines=' '.join(str(i+1) for i in ids)))
        epochs.append(dict(epoch=e+1,**stat))
    for i,v in enumerate(src):
        by_source.append(dict(line=i+1,p=fit[i]['p'],y=fit[i]['y'],**v))
    sums={k:sum(v[k] for v in src) for k in src[0]}
    wt=[math.fsum(col) for col in zip(*mass)]
    summary=dict(inverse_probability_mass_ppm=[round(n*1000000/sum(wt)) for n in wt],totals=sums,token_opportunities=dict(prompt=sum(r['p'] for r in fit)*12,
                 answer=sum(r['y'] for r in fit)*12,eos=3708),updates=len(batches),
                 digest=h(wire(trace)),padded=0,epochs=epochs,
                 signal_hist=dict(Counter(v['signal'] for v in src)),eos_hist=dict(Counter(v['eos'] for v in src)),
                 eos_zero=[i+1 for i,x in enumerate(src) if not x['eos']],
                 all_complete=sum(v['exposures']==12 for v in src),
                 former_zero={str(i):by_source[i-1] for i in (59,159,218,269)},
                 short_answer=[dict(max_y=t,n=len(g),signal_min=min(v['signal'] for v in g),
                     zero_eos=sum(not v['eos'] for v in g)) for t in (64,128,330)
                     for g in [[v for v in by_source if v['y']<=t]]],
                 batch={k:dist([x[k] for x in batches]) for k in ('micros','tokens','answer','eos','signal')},
                 over_nominal=sum(b['tokens']>65536 for b in batches),
                 tail={k:dist([x[k] for x in batches if x['step']==19]) for k in ('micros','tokens')},
                 squared_lengths=12*sum(x*x for x in sz))
    check(all(s['exposures']==12 and s['signal']>=3 for s in src),'coverage')
    check(all(x['answer']>0 for x in batches),'no answer batch')
    return summary,batches,by_source

def adjudicate(table,labels):
    votes={x['row_key']:x['vote'] for x in labels}
    ledger=[]; counts=Counter()
    for r in table:
        k=r['row_key']
        mode=r['action'].split(':')[0]
        v=votes.get(k,'legacy')
        check(v!='legacy' or r['v2']=='YES','legacy')
        dest={'K':'KEEP','D':'REMOVE','P':'ADD','X':'EXCLUDE','M':'META','U':'UNCERTAIN'}.get(v,mode)
        counts[mode+'_'+v]+=1
        ledger.append(dict(seq=r['seq'],action=r['action'],row_key=k,vote=v,semantic=dest))
    groups={i:[x for x in ledger if int(x['seq'])==i] for i in range(1,58)}
    totals=dict(Counter(x['semantic'] for x in ledger))
    parts={k:[i for i,rows in groups.items() if any(x['semantic']==k for x in rows)] for k in totals}
    old18=[i for i in groups if all(r['v2']=='YES' for r in table if int(r['seq'])==i)]
    check(len(old18)==18,'sensitivity')
    return dict(counts=dict(counts),semantic=totals,with_action={k:len(v) for k,v in parts.items()},
                no_add=sorted(set(groups)-set(parts['ADD'])),legacy18=old18),ledger

def outputs():
    check(h((D/'SEAL.sha256').read_bytes())=='f494e966758d6c7cc973fe474c754822ee48def641a9fe2572baacf03b658660','seal')
    table,labels,fit=sealed()
    summary,steps,sources=simulate(fit)
    evaluation,ledger=adjudicate(table,labels)
    summary['evaluation']=evaluation
    return {'summary.json':json.dumps(summary,indent=2,sort_keys=True)+'\n','steps.csv':emit(steps),
            'coverage.csv':emit(sources),'panel.csv':emit(ledger)}
if __name__=='__main__':
    for name,text in outputs().items():
        if sys.argv[1:]==['--write']:
            with (D/name).open('x') as f:f.write(text)
        check((D/name).read_bytes()==text.encode(),name)
        print(name,h(text.encode()))
