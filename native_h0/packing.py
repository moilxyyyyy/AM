"""CPU-only layout and stochastic supervision audit. Half-open coordinates."""
import random, bisect, math, collections
from audit import need, dig,sha
WIDTH=8192
EPOCHS=12
SEED=42
def layout(lengths,e):
    order=list(range(len(lengths)))
    random.Random(SEED+e).shuffle(order)
    split=random.Random(1000042+e)
    end=sum(lengths)
    cuts=[0];nwin=0
    for a in range(0,end,WIDTH):
        nwin+=1
        if a+WIDTH<=end and split.random()<.30:
            cuts.append(a+split.randrange(1,WIDTH))
        cuts.append(min(a+WIDTH,end))
    return order,cuts,nwin

def geometry(lengths):
    need(len(lengths)==309 and all(type(x)==int and 1<=x<=WIDTH for x in lengths),'LENGTH')
    hist=[0]*len(lengths); trace=[];rows=[]
    for e in range(EPOCHS):
        order,cuts,w=layout(lengths,e)
        need(sorted(order)==list(range(309)) and cuts==sorted(set(cuts)) and cuts[0]==0 and cuts[-1]==sum(lengths),'LAYOUT')
        # Independent check: mark each source hit by a non-boundary cut.
        pos=0;starts=[];good=[]
        for i in order:
            starts.append(pos)
            last=pos+lengths[i]-1
            if bisect.bisect_right(cuts,pos)==bisect.bisect_right(cuts,last):
                good.append(i);hist[i]+=1
            pos=last+1
        boundary=set(starts)
        bad={order[bisect.bisect_left(starts,c)-1] for c in cuts[1:-1] if c not in boundary}
        need(set(good)==set(order)-bad and pos==cuts[-1],'EXPOSURE')
        trace.append([order,cuts])
        rows.append(dict(epoch=e+1,windows=w,segments=len(cuts)-1,updates=(w+7)//8,intact=len(good)))
    zero=hist.count(0);ge3=sum(x>=3 for x in hist)
    return dict(tokens=sum(lengths),hist={str(k):v for k,v in sorted(collections.Counter(hist).items())},intact=sum(hist),
                total=sum(map(len,[a for a,b in trace])),zero=zero,ge3=ge3,
                gate=zero==0 and ge3>=279,layout_sha=dig(trace),epochs=rows,per_source=hist)
def mask(n,rng):
    # Probability is per independently attended segment. No fallback on an empty mask.
    p=1e-3+(1.-1e-3)*rng.random()
    return p,bytes(rng.random()<p for _ in range(n))
def probes(pairs,ids=None):
    lens=[p+y+1 for p,y in pairs]
    geo=geometry(lens)
    if ids is not None:
        need(len(ids)==309 and all(len(a)==n and a[-1]==2 and 5 not in a for a,n in zip(ids,lens)),'CLEAN')
    stats=collections.Counter();events=[];fulladd=[0]*309
    for e in range(EPOCHS):
        order,cuts,w=layout(lens,e)
        rng=random.Random(2000042+e)
        masks=[];pos=0
        for l,r in zip(cuts,cuts[1:]):
            p,flags=mask(r-l,rng)
            stats['empty_segments']+=int(not any(flags))
            stats['segments']+=1
            events.append([p.hex(),sha(flags)])
            masks.append(flags)
        whole=b''.join(masks)
        for i in order:
            a=pos; b=a+pairs[i][0]; c=b+pairs[i][1];pos=c+1
            intact=cuts[bisect.bisect_right(cuts,a)]>=pos
            for key,x,y in [('prompt',a,b),('answer',b,c),('eos',c,pos)]:
                stats[key]+=y-x;stats[key+'_masked']+=whole.count(1,x,y)
            n=whole.count(1,b,c)
            if intact:
                fulladd[i]+=int(n>0)
                stats['intact_answer_masked']+=n
            stats['answer_masked_with_prompt']+=whole.count(1,b,min(c,cuts[bisect.bisect_right(cuts,a)]))
            if bisect.bisect_right(cuts,b)!=bisect.bisect_right(cuts,c):
                stats['broken_reply_with_eos']+=1
            if ids is not None:
                noisy=[5 if m else v for m,v in zip(whole[a:pos],ids[i])]
                need(noisy.count(5)==whole.count(1,a,pos) and
                     all((z==5 if m else z==v) for v,m,z in zip(ids[i],whole[a:pos],noisy)),'MASK_WRITE')
        need(pos==len(whole)==sum(lens),'MASS')
    stats['intact_no_answer_signal']=fulladd.count(0)
    stats['intact_answer_ge3']=sum(x>=3 for x in fulladd)
    return dict(stats=dict(stats),noise_sha=dig(events),per_source=fulladd)
