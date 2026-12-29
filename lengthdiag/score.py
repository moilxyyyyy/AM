"""Post-delivery only. Source is the unit of resampling."""
import json
import numpy as np
from collections import Counter,defaultdict
from inspect_run import P,need,read,lines,public,stamp,v

TARGETS={4:0,7:1,12:1,14:0,20:0,23:0,25:1,33:1,35:1,42:0,45:1,50:1}
DIRECT={4,14,25,33,42,45,50}
MODES=('natural','floor')
VIEWS=('full-','empty-','other+','other-','alt-')
def summary(pairs):
    group=defaultdict(list)
    for i,x in pairs:group[i].append(float(x))
    a={i:float(np.mean(group[i])) for i in sorted(group)}
    if not a:return None
    z=np.array(list(a.values()))
    draws=np.random.Generator(np.random.PCG64(2701)).integers(0,len(z),(10000,len(z)))
    lo,hi=np.quantile(z[draws].mean(1),[.025,.975])
    loo=[float(np.delete(z,j).mean()) for j in range(len(z))] if len(z)>1 else []
    clean=[x for i,x in a.items() if i not in (33,50)]
    pos=int(sum(z>0))
    return dict(n=len(a),sources=a,mean=float(z.mean()),interval=[float(lo),float(hi)],
                sign=[pos,int(sum(z==0)),int(sum(z<0))],loo=loo,
                exclude33_50=sum(clean)/len(clean) if clean else None,
                lines=[bool(z.mean()+1e-12>=q and pos>=4 and loo and min(loo)>0) for q in (.05,.10,.15)])

def legal(t,end):
    try:j=json.loads(t)
    except ValueError:return False
    return end<96 and type(j)==list and len(j)==3 and all(
        (n==2 and u is None) or (type(u)==str and bool(u.strip())) for n,u in enumerate(j))

def length(w):
    rows=[]
    for k in lines(P/'free/panel/key.jsonl'):
        r=read(w/'length/TRI'/(k['id']+'.json'))
        off=read(P/'free/TRI'/(k['id']+'.json'))['spans'][0][0]
        u=r['natural']['probe']
        changes=[(b[1]-b[3])-(a[1]-a[3]) for q,a,b in u['pairs']]
        row=dict(**k,changed=u['before']!=u['after'],delta=changes,
                 probe_positions=[[q-off,a[1]-a[3],b[1]-b[3],a[2],b[2]] for q,a,b in u['pairs']],
                 edits=[[s['t'],q-off,j,info[1]-info[3]] for s in r['floor']['rounds']
                        for z,(q,j,info) in zip(s['rank'],s['write']) if z[1]!=j])
        for m in MODES:
            y=r[m]
            n=(y['tokens']+[2]).index(2)
            row[m]=dict(end=n,legal=legal(y['text'],n),text=y['text'],binding=stamp([k['id'],m,y['tokens'],y['text']]))
        rows.append(row)
    def metric(f):return summary((r['seq'],f(r)) for r in rows)
    def contrast(row):
        # A negative value indicates a lower EOS advantage after the single edit.
        return float(np.mean(row['delta']))
    return dict(rows=rows,short_probe=summary((r['seq'],contrast(r)) for r in rows if r['changed'] and r['natural']['end']<8),
                long_probe=summary((r['seq'],contrast(r)) for r in rows if r['changed'] and r['natural']['end']>=8),
                probe=summary((r['seq'],np.mean(r['delta'])) for r in rows if r['changed'] and r['delta']),
                length=metric(lambda r:r['floor']['end']-r['natural']['end']),
                legal=metric(lambda r:r['floor']['legal']-r['natural']['legal']))

def evidence(w,a):
    original=P/'choice'/a
    new=w/'evidence'/a
    lens={c['id']:len(c['x']) for d in (original,new) for c in read(d/'plan.json')['rows']}
    old={(k['seq'],k['target'],k['rotation'],k['kind']):k for k in lines(P/'choice/panel/key.jsonl')}
    inputs=lines(w/'evidence/input.jsonl')
    rows=[]
    def add(d,k,i,view):
        rec=read(d/(i+'.json'))
        s=rec['scores']
        win=[j for j,x in enumerate(s) if x==max(s)]
        letter=win[0] if len(win)==1 else -1
        pick=k['order'][letter] if letter>=0 else -1
        truth=0 if view.startswith('full') or view=='toy' else 3
        rows.append(dict(id=i,seq=k['seq'],target=k['target'],rotation=k['rotation'],view=view,
                         pick=pick,letter=letter,correct=pick==truth,tokens=lens[i],archive=d==original))
    for n,b in enumerate(inputs):
        if n<16:
            add(new,next(x for x in old.values() if x['id']==b['id']),b['id'],'toy')
            continue
        idx,q=divmod(n-16,20)
        i,j=list(TARGETS.items())[idx]
        r,h=divmod(q,5)
        k=old[i,j,r,'within']
        add(new,k,b['id'],VIEWS[h])
        if h==0:
            for kind,view in [('within','full+'),('empty','empty+')]:
                prev=old[i,j,r,kind]
                add(original,prev,prev['id'],view)
    cells=defaultdict(list)
    for x in rows:cells[x['view'],x['seq']].append(x)
    def diff(a,b,pick,ids=TARGETS):
        def rate(c,i):return sum(x['pick']==pick for x in cells[c,i])/4
        return summary((i,rate(a,i)-rate(b,i)) for i in ids)
    tables={}
    for name in (*VIEWS,'full+','empty+','toy'):
        part=[x for x in rows if x['view']==name]
        letters=Counter(x['letter'] for x in part)
        tables[name]=dict(picks=dict(Counter(x['pick'] for x in part)),letters=dict(letters),
                          correct=sum(x['correct'] for x in part),
                          unstable=[i for i in TARGETS if name!='toy' and
                            max(Counter(x['pick'] for x in cells[name,i] if x['pick']>=0).values(),default=0)<3])
    ok=tables['toy']['correct']>=12 and all(tables[n]['letters'].get(-1,0)<=6 and
             max(tables[n]['letters'].values())<=30 for n in VIEWS+('full+','empty+'))
    ratios={}
    for i in TARGETS:
        def size(c):return sum(x['tokens'] for x in cells[c,i])/4
        ratios[i]=(size('other-')-size('empty-'))/(size('full-')-size('empty-')) if size('full-')!=size('empty-') else None
    matched=[i for i,r in ratios.items() if r is not None and .75<=r<=1.25]
    old=diff('other+','other-',1)
    abstain=diff('other-','other+',3)
    direct=diff('other+','other-',1,sorted(DIRECT))
    route='UNRESOLVED'
    if not ok:route='INTERFACE_HOLD'
    elif (old['lines'][1] and abstain['lines'][1] and direct['mean']>0 and old['exclude33_50']>0
          and abstain['exclude33_50']>0):route='CHECK_OLD_CONTEXT'
    return dict(rows=rows,counts=tables,interface_ok=ok,token_ratio=ratios,route=route,
                matched_old=diff('other+','other-',1,matched),
                reduced=diff('other+','other-',1,[i for i in TARGETS if i not in (7,12,45,33,50)]),
                old=old,direct=direct,
                abstain=abstain,empty_old=diff('empty+','empty-',1),
                form=diff('empty-','other-',3),candidate=diff('alt-','empty-',1),
                candidate_abstain=diff('alt-','empty-',3),full=diff('full-','full+',0))

FLAGS=('omission','repeat','invented','stale','wrong_topic','fragment')
def adjudicate(rows,labels):
    index={z['binding']:z for z in labels}
    need(len(index)==len(labels)==96,'LABEL_COUNT')
    seen={}
    for r in rows:
        for m in MODES:
            y=r[m]
            z=index.get(y['binding'])
            need(z and set(z)=={'binding','fact','reason',*FLAGS} and z['fact'] in ('yes','partial','no','unclear')
                 and type(z['reason'])==str and z['reason'].strip() and all(type(z[f])==bool for f in FLAGS),'LABEL')
            need(z['fact']!='yes' or not any(z[f] for f in FLAGS if f!='repeat'),'INCONSISTENT')
            key=r['id'],y['text']
            state=(z['fact'],*[z[f] for f in FLAGS])
            need(seen.setdefault(key,state)==state,'IDENTICAL_TEXT')
    def val(r,m,key):
        z=index[r[m]['binding']]
        if key in FLAGS:return int(z[key])
        return int(z['fact'] in ('yes',key))
    out={}
    for key in ('yes','partial','unclear',*FLAGS):
        def delta(r):return val(r,'floor',key)-val(r,'natural',key)
        out[key]=summary((r['seq'],delta(r)) for r in rows)
        if key=='yes':
            out['rescued']=[r['id'] for r in rows if delta(r)>0]
            out['damaged']=[r['id'] for r in rows if delta(r)<0]
            for name in ('front','near','short','long'):
                out[name]=summary((r['seq'],delta(r)) for r in rows if name in
                     (r['kind'],'short' if r['natural']['end']<8 else 'long'))
    a=out['yes']
    out['decision']=('STOP_LENGTH' if a['mean']<=0 else
        'REPLICATE_ONLY' if a['lines'][1] and a['exclude33_50']>0 and out['invented']['mean']<=0 and
        out['stale']['mean']<=0 and min(out[k]['mean'] for k in ('partial','unclear'))>0 else 'UNRESOLVED')
    return out

def analyze(w,pin,labels=None):
    public(w,pin)
    result=length(w)
    if labels is not None:result['facts']=adjudicate(result['rows'],lines(labels))
    result['evidence']={a:evidence(w,a) for a in ('TRI','AR')}
    return result
