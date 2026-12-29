"""Separate formulas and paired direction, no imports from generator, verifier or first scorer."""
import collections,hashlib,json,math
import numpy as np
def require(ok):
    if not ok:raise ValueError('DUAL_MISMATCH')
def check(keys,raw,labels,r):
    votes={e['binding']:e for e in labels}
    require(len(keys)==80 and len(raw)==len(votes)==len(labels)==240)
    data=[];sets=collections.defaultdict(list)
    for key in keys:
        d={'key':key}
        for arm in ('A','C','L'):
            rid=key[arm];rec=raw[rid]
            y,=rec['tokens'];t,=rec['texts']
            msg=json.dumps([rid,'natural',y,t],separators=(',',':'),ensure_ascii=False)
            v=votes.pop(hashlib.sha256(msg.encode()).hexdigest())
            end=next((i for i,x in enumerate(y) if x==2),96)
            try:
                x=json.loads(t)
                ok=isinstance(x,list) and len(x)==3 and end<96 and all((type(a)==str and len(a.strip())>0)
                      or (j==2 and a is None) for j,a in enumerate(x))
            except ValueError:ok=False
            yes=v['fact']=='yes'
            item={k:w for k,w in v.items() if k not in ('binding','reason')}
            item.update(end=end,short=end<8,legal=ok,joint=ok and yes,yes=yes,wide_p=v['fact'] in ('partial','yes'),
                        wide_u=v['fact'] in ('unclear','yes'))
            for k in ['target','mixed','other','rival']:item[k]=v['focus']==k
            d[arm]=item
        data.append(d)
        if key["seq"] not in (28,32,39,46,48):sets["less_overlap"].append(d)
        for g in ['all',key['kind'],['early_topic','late_topic'][key['target']],
                  'correction' if key['target']==1 and key['seq']!=27 else 'noncorrection',
                  ['one','two'][len(key['E'])-1],'C_long' if d['C']['end']>=8 else 'C_short']:
            sets[g].append(d)
    require(not votes and data==r['rows'])
    def same(x,y):
        if isinstance(x,dict):
            require(x.keys()==y.keys())
            for k in x:same(x[k],y[k])
        elif isinstance(x,list):
            require(len(x)==len(y))
            for a,b in zip(x,y):same(a,b)
        elif isinstance(x,float):require(math.isclose(x,y,abs_tol=1e-11))
        else:require(x==y)
    tallies={};flows={}
    for left,right in [('A','L'),('A','C'),('C','L')]:
        pair=right+left
        flow=collections.defaultdict(list)
        for d in data:
            f=['yes' if d[x]['fact']=='yes' else d[x]['focus'] for x in (left,right)]
            flow['->'.join(f)].append(d['key']['A'])
        flows[pair]=dict(flow)
        tallies[pair]={}
        for g,entries in sets.items():
            groups=collections.defaultdict(list)
            for d in entries:groups[d['key']['seq']].append(d)
            order=sorted(groups);n=len(order)
            tally=tallies[pair][g]={}
            for m in set(entries[0][left])-{'fact','focus'}:
                def means(arm):return [sum(e[arm][m] for e in groups[j])/len(groups[j]) for j in order]
                a,b=means(left),means(right);v=[y-x for x,y in zip(a,b)]
                samples=np.random.default_rng(2701).choice(v,size=(10000,n)).mean(axis=1)
                tally[m]=dict(n=len(entries),levels=[sum(a)/n,sum(b)/n],
                   total=[sum(e[x][m] for e in entries) for x in (left,right)],
                   delta=dict(mean=sum(v)/n,interval=np.percentile(samples,[2.5,97.5]).tolist(),
                              sources=dict(zip(map(str,order),v)),
                              sign=[sum(t>0 for t in v),v.count(0.),sum(t<0 for t in v)],
                              loo={str(j):(sum(v)-v[i])/(n-1) for i,j in enumerate(order)} if n>1 else {}))
    def policy(threshold):
        x=tallies['LC'];m=x['all']
        gain=lambda entry:entry['total'][1]-entry['total'][0]
        count=gain(m['yes'])
        if count<=0:return 'STOP_MARK'
        if count<threshold or sum(t>0 for t in m['yes']['delta']['sources'].values())<6:return 'HOLD'
        if count/4<=max(m['yes']['delta']['sources'].values()):return 'HOLD'
        if any(gain(x[g]['yes'])<=0 for g in ('early_topic','late_topic','front','near')):return 'HOLD'
        if min(gain(m[k]) for k in ('wide_p','wide_u','joint'))<=0:return 'HOLD'
        if gain(tallies['LA']['all']['yes'])<=0:return 'HOLD'
        if any(gain(tallies[q]['all'][k])>0 for q in ['LA','LC'] for k in ['fragment','invented','stale']):return 'HOLD'
        return 'REPLICATE_ONLY'
    same(dict(rows=data,results=tallies,transitions=flows,decision=policy(8),sensitivity=[policy(4),policy(12)]),r)
