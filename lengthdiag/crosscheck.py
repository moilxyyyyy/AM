"""Independent checks on primary contrasts and routing, reading raw records by ID."""
import sys,json
from pathlib import Path
from statistics import mean
from collections import defaultdict
from inspect_run import need,lines,read,public,P,stamp

def check(w,result,labels=None):
    def verify(a,xs):
        groups=defaultdict(list)
        for i,x in xs:groups[i].append(x)
        vals={str(i):mean(t) for i,t in groups.items()}
        need({str(i):j for i,j in a['sources'].items()}.keys()==vals.keys() and all(abs(vals[str(i)]-j)<1e-10 for i,j in a['sources'].items()) and len(vals)==a['n']
             and abs(a['mean']-mean(vals.values()))<1e-10,'EFFECT')
        z=list(vals.values())
        remaining=[mean(z[:i]+z[i+1:]) for i in range(len(z))]
        positive=sum(v>0 for v in z)
        need(a['lines']==[positive>=4 and min(remaining)>0 and mean(z)+1e-12>=x for x in [.05,.1,.15]],'LINES')
    key=lines(P/'choice/panel/key.jsonl')
    keys={(k['seq'],k['target'],k['rotation'],k['kind']):k for k in key}
    targets=[(4,0),(7,1),(12,1),(14,0),(20,0),(23,0),(25,1),(33,1),(35,1),(42,0),(45,1),(50,1)]
    data=lines(w/'evidence/input.jsonl')
    for arm in ('AR','TRI'):
        summary=result['evidence'][arm]
        observed={r['id']:r for r in summary['rows']}
        need(len(observed)==len(summary['rows'])==352,'COUNT')
        picks={}
        letters=defaultdict(list)
        toy=[]
        def one(i,k,view,root):
            row=observed[i]
            scores=read(root/arm/(i+'.json'))['scores']
            order=k['order']
            sel=next((order[j] for j,x in enumerate(scores) if all(y<x for t,y in enumerate(scores) if j!=t)),-1)
            need((row['seq'],row['target'],row['rotation'],row['view'],row['pick'],row['correct'])==
                 (k['seq'],k['target'],k['rotation'],view,sel,sel==(0 if view in ('toy','full-','full+') else 3)),'RESCORE')
            letters[view].append(order.index(sel) if sel>=0 else -1)
            if view=='toy':toy.append(sel==0)
            picks[k['seq'],k['rotation'],view]=sel
        for k in key[-16:]:one(k['id'],k,'toy',w/'evidence')
        for n,(i,j) in enumerate(targets):
            for r in range(4):
                for kind,name in [('within','full+'),('empty','empty+')]:
                    k=keys[i,j,r,kind]
                    one(k['id'],k,name,P/'choice')
                for h,name in enumerate(['full-','empty-','other+','other-','alt-']):
                    one(data[16+n*20+5*r+h]['id'],keys[i,j,r,'within'],name,w/'evidence')
        for field,left,right,option in [('old','other+','other-',1),('abstain','other-','other+',3),
             ('candidate','alt-','empty-',1),('form','empty-','other-',3),('empty_old','empty+','empty-',1),
             ('full','full-','full+',0),('candidate_abstain','alt-','empty-',3)]:
            verify(summary[field],[(i,int(picks[i,r,left]==option)-int(picks[i,r,right]==option))
                  for i,j in targets for r in range(4)])
        ok=sum(toy)>=12
        for name,ls in letters.items():
            if name!='toy':
                ok=ok and ls.count(-1)<=6 and all(ls.count(i)<=30 for i in range(4))
        verify(summary['direct'],[(i,int(picks[i,r,'other+']==1)-int(picks[i,r,'other-']==1))
                                   for i in [4,14,25,33,42,45,50] for r in range(4)])
        supported=summary['direct']['mean']>0
        for key0 in ('old','abstain'):
            s=summary[key0]
            supported=supported and s['lines'][1] and sum(x for k,x in s['sources'].items() if int(k) not in [33,50])>0
        route='INTERFACE_HOLD' if not ok else ('CHECK_OLD_CONTEXT' if supported else 'UNRESOLVED')
        need(summary['interface_ok']==ok and summary['route']==route,'EVIDENCE_ROUTE')
    byid={x['id']:x for x in result['rows']}
    need(len(byid)==len(result['rows'])==48,'PAIRS')
    effects,local,success,loss,changes=[],[],[],[],[]
    flags=['yes','partial','unclear','invented','stale','omission','fragment','wrong_topic','repeat']
    if labels is not None:
        lab={x['binding']:x for x in labels}
        need(len(lab)==len(labels)==96,'LABELS')
    else:need('facts' not in result,'NO_LABELS')
    for k in lines(P/'free/panel/key.jsonl'):
        i=k['id']
        raw=read(w/'length/TRI'/(i+'.json'))
        obs=byid[i]
        need(all(k[n]==obs[n] for n in k),'FREE_KEY')
        probe=raw['natural']['probe']
        diffs=[(b[1]-b[3])-(a[1]-a[3]) for q,a,b in probe['pairs']]
        need(diffs==obs['delta'] and obs['changed']==(probe['before']!=probe['after']),'DELTA')
        if obs['changed']:local.append((k['seq'],mean(diffs)))
        pair=[]
        for m in ['natural','floor']:
            y=raw[m]
            n=next((q for q,t in enumerate(y['tokens']) if t==2),96)
            bind=stamp([i,m,y['tokens'],y['text']])
            need((n,bind,y['text'])==(obs[m]['end'],obs[m]['binding'],obs[m]['text']),'BODY')
            pair.append(n)
        effects.append((k['seq'],pair[1]-pair[0]))
        if labels is not None:
            def state(mode,key):
                z=lab[obs[mode]['binding']]
                return int(z['fact'] in {'yes',key} if key in flags[:3] else z[key])
            change={f:state('floor',f)-state('natural',f) for f in flags}
            changes.append((k['seq'],change))
            if change['yes']==1:success.append(i)
            if change['yes']==-1:loss.append(i)
    verify(result['length'],effects)
    verify(result['probe'],local)
    if labels is not None:
        facts=result['facts']
        for f in flags:verify(facts[f],[(i,d[f]) for i,d in changes])
        need(facts['rescued']==success and facts['damaged']==loss,'TRANSITIONS')
        route='UNRESOLVED'
        if len(success)<=len(loss):route='STOP_LENGTH'
        elif (facts['yes']['lines'][1] and sum(d['yes'] for i,d in changes if i not in (33,50))>0
              and all(sum(d[f] for _,d in changes)<=0 for f in ('invented','stale'))
              and all(sum(d[f] for _,d in changes)>0 for f in ('partial','unclear'))):route='REPLICATE_ONLY'
        need(facts['decision']==route,'ROUTE')

if __name__=='__main__':
    w=Path(sys.argv[1])
    public(w,sys.argv[2])
    check(w,read(Path(sys.argv[3])),lines(Path(sys.argv[4])) if len(sys.argv)==5 else None)
    print('primary raw contrasts verified')
