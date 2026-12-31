"""Zero-forward schedule comparison. Inputs are lengths and the pinned INTACT plan."""
import random, math, json, hashlib, csv, io
from itertools import accumulate
from collections import Counter
from bisect import bisect_left
def need(b,k):
    if not b:raise ValueError(k)
def sha(b):return hashlib.sha256(b).hexdigest()
def wire(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,allow_nan=False,separators=(',',':')).encode()
def digest(x):return sha(wire(x))
def table(rows):
    s=io.StringIO()
    w=csv.DictWriter(s,fieldnames=list(rows[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
    return s.getvalue().encode()
def groups(order,L):
    edges=list(accumulate((L[i] for i in order),initial=0))
    total=edges[-1]
    k=(total+65535)//65536
    cuts=[min(range(len(edges)),key=lambda t:abs(k*edges[t]-j*total)) for j in range(k+1)]
    need(all(a<b for a,b in zip(cuts,cuts[1:])),'EMPTY_BATCH')
    return [order[a:b] for a,b in zip(cuts,cuts[1:])]
def stream(old,docs,paired):
    # Generator A. Mask bytes have values 0 or 1. Only paired extends the old random tape.
    result=[]
    for e in range(12):
        rng=random.Random(2000042+e)
        extra=random.Random(3000042+e)
        seq=list(range(309))
        random.Random(42+e).shuffle(seq)
        epoch={}
        for i in seq:
            p=docs[i]['p']
            y=docs[i]['y']
            q=.001+.999*rng.random()
            n=p+(old[i]['y'] if paired else y)+1
            m=bytes(rng.random()<q for _ in range(n))
            if paired:
                m=m[:min(n-1,p+y)]+bytes(extra.random()<q for _ in range(p+y-n+1))+m[-1:]
            need(len(m)==p+y+1,'MASK_LEN')
            epoch[i]=(q,m)
        result.append(epoch)
    return result
def oracle(e,ids,docs,old,mask,mode):
    # Independent replay B from raw doubles. No mask bytes or cut decisions reused.
    import numpy as np
    order=list(range(1,310))
    random.Random(e+42).shuffle(order)
    order=[j-1 for j in order]
    need(sum(ids,[])==order and all(ids),'ORDER')
    sizing=docs if mode in ('dynamic','old') else old
    edges=[0]
    for i in order:edges.append(edges[-1]+sizing[i]['p']+sizing[i]['y']+1)
    k=math.ceil(edges[-1]/65536)
    need(k==len(ids),'UPDATES')
    end=0
    for j,b in enumerate(ids,1):
        end+=len(b)
        ix=bisect_left(edges,j*edges[-1]/k)
        want=ix-1 if (edges[ix]+edges[ix-1])*k>=2*j*edges[-1] else ix
        need(end==want,'CUT')
    lengths=[(old if mode=='paired' else docs)[i]['p']+(old if mode=='paired' else docs)[i]['y']+1 for i in order]
    r=random.Random(e+2000042)
    samples=np.fromiter(iter(r.random,None),dtype=np.float64,count=sum(lengths)+309)
    extra=random.Random(e+3000042)
    pos=0
    for i,n in zip(order,lengths):
        q=.001+.999*float(samples[pos])
        m=samples[pos+1:pos+1+n]<q
        pos+=n+1
        if mode=='paired':
            t=docs[i]['p']+docs[i]['y']
            add=[extra.random()<q for _ in range(max(0,t-n+1))]
            m=np.concatenate((m[:-1][:t],np.asarray(add,dtype=bool),m[-1:]))
        need(mask[i][0]==q and mask[i][1]==m.tobytes(),'NOISE')
def stats(x):
    x=sorted(x)
    return [x[0],(x[len(x)//2]+x[(len(x)-1)//2])/2,x[-1]]
def ppm(seq):
    u=[math.fsum(a) for a in zip(*seq)]
    return [round(1e6*x/math.fsum(u)) for x in u]
def audit_loss(docs,draws,steps,scaled):
    # Independently accumulate inverse sampling weights at the step level from emitted IDs.
    import numpy as np
    sums=[]
    for row in steps:
        den=0
        expected=[]
        for idx in map(int,row['lines'].split()):
            i=idx-1
            q,b=draws[row['epoch']-1][i]
            p=docs[i]['p']
            z=np.frombuffer(b,dtype=np.uint8)
            den+=len(z)
            expected.append([np.count_nonzero(z[:p]),np.count_nonzero(z[p:-1]),int(z[-1]),q])
        need(den==row['tokens'] and len(expected)==row['micros'],'DENOM')
        vals=np.array(expected)
        need(vals[:,:3].sum(0).tolist()==[row[k] for k in ('prompt','answer','eos')],'PARTS')
        sums.append(np.average(vals[:,:3]/vals[:,3:],axis=0)*len(vals)/den)
    need(np.allclose(np.sum(sums,axis=0),np.sum(scaled,axis=0),rtol=1e-12,atol=1e-12),'WEIGHT')
    return [round(math.fsum(col)*1e9) for col in zip(*sums)]
def analyze(mode,docs,old,base,draws):
    sizes=[r['p']+r['y']+1 for r in docs]
    src=[Counter() for r in docs]
    trace=[];steps=[];mass=[];scaled=[];change=Counter();ratios=[]
    changed_sources=set()
    for e in range(12):
        baseline=base[19*e:19*e+19]
        oldmap={i-1:(j,q,m) for j,(_,bb) in enumerate(baseline,1) for i,q,m in bb}
        order=list(draws[e])
        layout=groups(order,sizes) if mode in ('old','dynamic') else [[i-1 for i,q,m in b] for _,b in baseline]
        oracle(e,layout,docs,old,draws[e],mode)
        for j,ids in enumerate(layout,1):
            B=sum(sizes[i] for i in ids)
            totals=Counter()
            chunk=[]
            for i in ids:
                p=docs[i]['p']
                q,m=draws[e][i]
                j0,q0,m0=oldmap[i]
                if j!=j0:changed_sources.add(i+1)
                change.update(moved=int(j!=j0),q_equal=int(q==q0),prompt_equal=int(m[:p]==m0[:p]),
                    eos_flip=int(m[-1]!=m0[-1]),common_answer_mask_equal=int(m[p:min(len(m),len(m0))-1]==m0[p:min(len(m),len(m0))-1]))
                a,b,z=m[:p].count(1),m[p:-1].count(1),m[-1]
                v=dict(prompt=a,answer=b,eos=z,signal=int(b>0),empty=int(not (a+b+z)),all_answer=int(b==docs[i]['y']),
                       both=int(b>0 and z),exposures=1)
                totals.update(v)
                src[i].update(v)
                chunk.append([e+1,j,i+1,q.hex(),sha(m)])
                mass.append([c/q for c in (a,b,z)])
                scaled.append([c/(q*B) for c in (a,b,z)])
                ratios.append(baseline[j0-1][0]['tokens']/B)
            trace.extend(chunk)
            step=dict(epoch=e+1,step=j,micros=len(ids),tokens=B,**totals,lines=' '.join(str(i+1) for i in ids))
            steps.append(step)
            if mode=='old':
                spec=baseline[j-1][0]
                need(spec['layout']==digest(chunk) and spec['tokens']==B and all(spec[k]==v for k,v in totals.items()),'BASE_STEP')
            if j<=19:
                prev=baseline[j-1]
                change.update(same_batch=int([i+1 for i in ids]==[i for i,q,m in prev[1]]),
                              same_B=int(B==prev[0]['tokens']))
    per=[dict(line=i+1,p=x['p'],y=x['y'],**src[i]) for i,x in enumerate(docs)]
    totals={k:sum(s[k] for s in src) for k in src[0]}
    need(all(s['exposures']==12 for s in src) and sum(s['tokens'] for s in steps)==12*sum(sizes),'EXPOSURE')
    need(all(sum(s[k] for s in steps)==totals[k] for k in totals),'MASS')
    if mode=='paired':
        need(change['q_equal']==change['prompt_equal']==change['common_answer_mask_equal']==3708
            and not change['eos_flip'] and change['same_batch']==228,'PAIR')
    signal=[s['signal'] for s in src]
    eos=[s['eos'] for s in src]
    weak=[s['line'] for s in per if s['signal']<3]
    blank=[j+1 for j,s in enumerate(steps) if not s['answer']]
    summary=dict(mode=mode,tokens_per_epoch=sum(sizes),length_range=stats(sizes),squared_lengths=12*sum(n*n for n in sizes),
        opportunities=[sum(s[k] for s in docs)*12 for k in ('p','y')]+[3708],totals=totals,
        noise=digest(trace),updates=len(steps),per_epoch=len(steps)//12,
        batch={k:stats([s[k] for s in steps]) for k in ('micros','tokens','answer','signal','eos')},
        over_nominal=sum(s['tokens']>65536 for s in steps),tail=stats([s['tokens'] for s in steps[len(steps)//12-1::len(steps)//12]]),
        normalized_mass_e9=audit_loss(docs,draws,steps,scaled),inverse_q_ppm=ppm(mass),normalized_ppm=ppm(scaled),
        shift=dict(change),distinct_moved=len(changed_sources),old_B_over_new_B_ppm=stats([round(r*1e6) for r in ratios]),
        signal_hist=dict(Counter(signal)),eos_hist=dict(Counter(eos)),eos_zero=[s['line'] for s in per if not s['eos']],
        weak=weak,no_answer_steps=blank)
    return summary,steps,per
def compare(old,docs,base):
    out={}
    results={}
    seq=stream(old,docs,False)
    for mode in ('old','dynamic','fixed','paired'):
        x=old if mode=='old' else docs
        tape=seq if mode in ('dynamic','fixed') else stream(old,x,mode=='paired')
        s,steps,src=analyze(mode,x,old,base,tape)
        results[mode]=s
        out[mode+'_steps.csv']=table(steps)
        out[mode+'_coverage.csv']=table(src)
    need(out['dynamic_coverage.csv']==out['fixed_coverage.csv'],'BOUNDARY_NOISE')
    need(results['old']['noise']=='e02ecf740e8d57d03be98b2abe5e5b57855766cfcfd044ae620996c72e660617','ORIGINAL')
    return results,out
