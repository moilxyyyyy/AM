"""Independent post-seal route from raw artifacts and votes. Run with -IB after replay."""
import sys,csv,json,math,hashlib,collections,itertools
from pathlib import Path
import numpy as np
assert not sys.flags.optimize
A=Path(__file__).resolve().parent
root=A.parents[3]
art=root/'experiment_artifacts'
V=art/'memory_value_generation_01'
def h(b):return hashlib.sha256(b).hexdigest()
def key(*xs):return h(json.dumps(xs,ensure_ascii=False,separators=(',',':')).encode())
def votes(p,sha):
    b=p.read_bytes()
    assert h(b)==sha
    rows=list(map(json.loads,b.splitlines()))
    assert len(set(r['binding'] for r in rows))==len(rows)
    return {z['binding']:z for z in rows}
def read(p):return json.loads(p.read_bytes())
def save(p,rows):
    with p.open('w',newline='') as out:
        w=csv.DictWriter(out,list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
def features(v,tokens):
    facts=v['fact']
    yes=facts=='yes'
    units=v['atoms'].count(True)
    x={k:int(t) for k,t in v.items() if type(t)==bool}
    return dict(**x,strict=int(yes),useful=int(v['focus']=='target' and units>0 and facts in ['yes','partial']),
                units=units,target=int(v['focus']=='target'),wide_p=int(facts in ['yes','partial']),
                wide_u=int(facts in ['yes','unclear']),plain_yes=int(yes and v['plain']),
                end=next((i for i,u in enumerate(tokens) if u==2),96))
def independent():
    old=votes(A.parents[1]/'memory_value_generation_01/advisor/labels.jsonl','8eadce4e2f4f2cbd537a47b245f94c91bc584b1a8c4b429d7a393decb22a7bc2')
    new=votes(A/'labels.jsonl','a5390c5732074f14ee3c5e071413d3c34e27ece7b7ae23e283eb64cf5f5295df')
    assert len(old)==384
    paths=list(csv.DictReader((A/'paths.csv').open()))
    records=[o for s in ('pilot','rest') for o in read(art/'memory_opening_02'/(s+'.json'))['records']]
    rows=[]
    used=set()
    inds=set()
    for p,o in zip(paths,records,strict=True):
        i=p['id']
        assert o['id']==i
        hist=read(V/'runs'/(i+'.json'))
        tokens=hist['tokens'][0]
        text=hist['texts'][0]
        n=old[key(i,'natural',tokens,text)]
        r=dict(id=i,seq=int(p['seq']),target=p['target'],placement=p['placement'],trigger=str(int(bool(p['f']))),
               f=p['f'],merge42=str(int(p['first_equal_input']=='42')) if p['f'] else '')
        for arm in 'NET':
            u,t=(tokens,text) if arm=='N' else o[arm]
            if t==text:v=n
            else:
                k=key('continuation-read-2701',i,t)
                v=new[k]
                used.add(k)
            ind=key('MEMORY_OPENING_02',i,arm,u,t)
            inds.add(ind)
            r[arm]=dict(binding=ind,vote=v['binding'],focus=v['focus'],fact=v['fact'],scores=features(v,u))
        rows.append(r)
    assert sorted(used)==list(new) and len(inds)==144
    return rows
def compute(rows,a,b,m):
    mat=np.array([[r[z]['scores'][m] for z in (a,b)] for r in rows])
    src=sorted(set(r['seq'] for r in rows))
    idx=np.array([r['seq'] for r in rows])
    x=np.array([mat[idx==s].mean(axis=0) for s in src])
    delta=x[:,1]-x[:,0]
    assert len(delta)==12
    samples=np.random.default_rng(2701).choice(delta,size=(10000,len(src)))
    sums=np.sort(samples.sum(axis=1)/12)
    def pct(p):
        k=p*9999
        lo=int(k)
        return float(sums[lo]+(k-lo)*(sums[lo+1]-sums[lo]))
    totals=mat.sum(axis=0).tolist()
    return dict(totals=totals,net=totals[1]-totals[0],
        sources={str(s):float(d) for s,d in zip(src,delta)},positive=int(np.count_nonzero(delta>0)),
        mean=float(sum(delta)/12),loo={str(s):float((sum(delta)-d)/11) for s,d in zip(src,delta)},
        interval=[pct(.025),pct(.975)])
def decision(en):
    def distributed(metric,cut):
        x=en[metric]
        return x['mean']>=cut/48 and sum(z>0 for z in x['sources'].values())>=4
    if not distributed('useful',6) or any(s<=0 for s in en['units']['loo'].values()):return 'STOP_EXPANSION'
    if max(en[k]['mean'] for k in ['relation','scope','stale','polarity','invented'])>0:return 'HOLD_ERROR'
    if not distributed('strict',5) or min(en['strict']['loo'].values())<=0:return 'HOLD_FACT'
    return 'REPLICATE_ONLY'
def compare(x,y,k=''):
    if isinstance(x,dict):
        assert set(x)==set(y),(k,set(x)^set(y))
        return sum(compare(x[j],y[j],k+'/'+j) for j in x)
    if isinstance(x,list):
        assert len(x)==len(y)
        return sum(compare(a,b,k+'/'+str(j)) for j,(a,b) in enumerate(zip(x,y)))
    assert (math.isclose(x,y,abs_tol=1e-12,rel_tol=0) if isinstance(x,float) else x==y),(k,x,y)
    return 1
def summaries(rows,out):
    sub=dict(all=rows,triggered=[r for r in rows if r['f']],untriggered=[r for r in rows if not r['f']])
    for k in ('placement','target','seq'):
        for s in sorted(set(r[k] for r in rows)):sub[k+'_'+str(s)]=[r for r in rows if r[k]==s]
    for b in [True,False]:sub['6087' if b else 'other_f']=[r for r in rows if r['f'] and (r['f']=='6087')==b]
    for t in [0,1]:sub['trigger_target_'+str(t)]=[r for r in sub['triggered'] if int(r['target'])==t]
    for p in ['front','near']:sub['trigger_'+p]=[r for r in sub['triggered'] if r['placement']==p]
    changes=[]
    for pair in ['NE','NT','TE']:
        for name,rs in sub.items():
            entry=dict(second_minus_first=pair,group=name,n=len(rs),sources=len(set(r['seq'] for r in rs)))
            for m in ['strict','useful','units','target','plain','wrong_topic','fragment','invented','scope','end']:
                a,b=pair
                seq=sorted(set(r['seq'] for r in rs))
                z=[(r['seq'],r[a]['scores'][m],r[b]['scores'][m]) for r in rs]
                entry[m+'_before']=sum(i for s,i,j in z)
                entry[m+'_after']=sum(j for s,i,j in z)
                entry[m+'_source_delta']=round(float(np.mean([np.mean([j-i for s,i,j in z if s==u]) for u in seq])),8)
            changes.append(entry)
    save(out/'groups.csv',changes)
    moves=[]
    for a,b in ('NE','NT','TE'):
        for m in sorted(rows[0]['E']['scores']):
            if m in ['units','end']:continue
            freq=collections.Counter((r[a]['scores'][m],r[b]['scores'][m]) for r in rows)
            moves.append(dict(before=a,after=b,metric=m,gain=freq[0,1],loss=freq[1,0],both=freq[1,1],neither=freq[0,0]))
    save(out/'moves.csv',moves)
if __name__=='__main__':
    out=Path(sys.argv[2])
    out.mkdir(exist_ok=True)
    rs=independent()
    ans={'rows':rs}
    for name,a,b in [('primary','N','E'),('auxiliary_T_minus_N','N','T'),('diagnostic_E_minus_T','T','E')]:
        ans[name]={m:compute(rs,a,b,m) for m in rs[0]['E']['scores']}
    ans['decision']=decision(ans['primary'])
    # Read the frozen score only after all derivations.
    count=compare(ans,read(Path(sys.argv[1])))
    print('matched',count,'leaves',ans['decision'])
    summaries(rs,out)
