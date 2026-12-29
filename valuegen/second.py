"""Separate formulas and paired direction, no imports from generator, verifier or first scorer."""
import collections,hashlib,json,math
import numpy as np
def require(ok):
    if not ok:raise ValueError('DUAL_MISMATCH')
def check(keys,raw,labels,r):
    votes={e['binding']:e for e in labels}
    require(len(keys)==128 and len(raw)==len(votes)==len(labels)==384)
    data=[];sets=collections.defaultdict(list)
    for key in keys:
        d={'key':key}
        for arm in ('A','B','V'):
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
            item={k:w for k,w in v.items() if k not in ('binding','reason','value','atoms')}
            item.update(end=end,short=end<8,legal=ok,joint=ok and yes,yes=yes,wide_p=v['fact'] in ('partial','yes'),
                        wide_u=v['fact'] in ('unclear','yes'))
            for k in ['target','mixed','other','rival']:item[k]=v['focus']==k
            item.update(units=v['atoms'].count(True),full=False not in v['atoms'],
                        chars=len(''.join(v['value'].split())),plain_yes=yes and v['plain'])
            d[arm]=item
        data.append(d)
        panel='old' if key['history']!='new' else 'new'
        sets[panel].append(d)
        names=[key['kind'],['early','late'][key['target']],
               'correction' if key['target']==1 and key['seq']!=27 else 'noncorrection']
        if panel=='old':names+=[key['history']]
        for g in names:sets[panel+'_'+g].append(d)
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
    for left,right in [('A','B'),('A','V'),('B','V')]:
        pair=right+left
        flow=collections.defaultdict(list)
        for d in data:
            f=['yes' if d[x]['fact']=='yes' else d[x]['focus'] for x in (left,right)]
            flow[('new_' if d['key']['history']=='new' else 'old_')+'->'.join(f)].append(d['key']['A'])
        flows[pair]=dict(flow)
        tallies[pair]={}
        for g,entries in sets.items():
            groups=collections.defaultdict(list)
            for d in entries:groups[d['key']['seq']].append(d)
            order=sorted(groups);n=len(order)
            tally=tallies[pair][g]={}
            for m in set(entries[0][left])-{'fact','focus'}:
                if right=='V' and m in ('legal','joint'):continue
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
        vb=tallies['VB']
        def diff(m,g='new',code='VB'):
            a,b=tallies[code][g][m]['total']
            return b-a
        if (diff('plain')<12 or vb['new']['plain']['total'][1]<24
            or tallies['BA']['new']['legal']['total'][1]<12):return 'FORMAT_HOLD'
        count=diff('yes')
        if count<=0:return 'STOP_VALUE'
        net=vb['new']['yes']['delta']['sources']
        if count<threshold or sum(v>0 for v in net.values())<4 or count<=4*max(net.values()):return 'HOLD'
        if min(diff('yes','new_'+s) for s in ('early','late','front','near'))<=0:return 'HOLD'
        for code in ('VA','VB'):
            if min(diff(m,code=code) for m in ('yes','wide_u','units'))<=0:return 'HOLD'
            if max(diff(m,code=code) for m in ('fragment','invented','stale','scope','relation','polarity'))>0:return 'HOLD'
        if min(diff('yes','old'),diff('units','old'))<=0:return 'HOLD'
        if vb['new']['plain_yes']['total'][1]<=vb['new']['yes']['total'][0]:return 'HOLD'
        return 'REPLICATE_ONLY'
    same(dict(rows=data,results=tallies,transitions=flows,decision=policy(5),sensitivity=[policy(3),policy(8)]),r)
