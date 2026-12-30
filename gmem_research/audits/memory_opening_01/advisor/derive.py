"""Direct state totals, followed by contrasts. No imports from frozen implementation."""
import sys, csv, json, subprocess, math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit import ROOT,D,REF,panel,replay,np,Counter
from fractions import Fraction as Q

def table(data):
    src=sorted(set(i for i,v in data))
    x=[sum(v for i,v in data if i==k)/sum(i==k for i,v in data) for k in src]
    n=len(x)
    rng=np.random.Generator(np.random.PCG64(2701))
    b=np.asarray(list(map(float,x)))[rng.choice(n,(10000,n),replace=True)].mean(axis=1)
    b.sort()
    def quant(q):
        y=q*9999
        j=int(y)
        return b[j]+(b[j+1]-b[j])*(y-j)
    return dict(sources=dict(zip(src,map(float,x))),mean=float(sum(x)/n),positive=sum(v>0 for v in x),
                zero=sum(v==0 for v in x),negative=sum(v<0 for v in x),
                loo={k:float((sum(x)-w)/(n-1)) for k,w in zip(src,x) if n>1},
                interval=[quant(.025),quant(.975)])

def derive(jobs,records):
    items=[]
    detail=[]
    heads=[]
    for i,(k,off,states,trace) in jobs.items():
        seq=int(k['seq'])
        trigger='F' in states
        f=states['F'][off] if trigger else None
        row=dict(seq=seq,target=k['target'],placement=k['kind'],id=i,trigger=int(trigger),f=f)
        detail.append(row)
        if not trigger:continue
        s={}
        for t in states:
            u={p:(Q(e)-Q(c),int(b!=2),b) for p,b,h,d,e,j,c in records[i,t]}
            s[t]={key:sum(u[q][n] for q in range(1,8))/div for n,key,div in [(0,'g',7),(1,'n',1)]}
            s[t]['n']=int(s[t]['n'])
            if t in ('near','far','L'):
                s[t].update(p0_g=u[0][0],p0_n=u[0][1])
                row[t+'_top']=u[0][2]
            heads.append(dict(id=i,tag=t,G=float(s[t]['g']),N=s[t]['n'],
                       p0_g=float(u[0][0]) if 0 in u else '',p0_top=u[0][2] if 0 in u else '',
                       top_position=records[i,t][0][0],top_token=records[i,t][0][1],
                       ties=sum(u[q][0]==0 for q in range(1,8))))
        a={}
        for spec in ['FD D primary','F X alone','D X D0','FD F D1','F D swap','near L near','far L far','near far spatial']:
            x,y,tag=spec.split()
            for m in s[x]:
                a[tag+'_'+m]=s[x][m]-s[y][m]
        a['interaction']=a['D1_g']-a['D0_g']
        for t in ('L','near','far'):a[t+'_p0_top']=row[t+'_top']
        items.append((seq,i,f,a))
        row.update({k:float(v) for k,v in a.items() if not k.endswith('top')})
        # Exploratory deterministic next-write audit, no new model evaluation.
        e=states['F'].copy()
        p,b=records[i,'F'][0][:2]
        e[off+p]=b
        d=states['D'].copy()
        same=next(w for q,w,*_ in records[i,'D'] if q==0)==f
        if same:d[off]=f
        else:
            j,w=records[i,'D'][0][:2]
            d[off+j]=w
        row.update(E41=f'{p}/{b}',T41_same=int(same),merge42=int(e==d),
                   FD42='/'.join(map(str,records[i,'FD'][0][:2])))
    assert len(items)==27 and len({r[0] for r in items})==10
    summary={k:table([(s,x[k]) for s,i,f,x in items]) for k in items[0][3] if not k.endswith('top')}
    groups={name:table([(s,x['primary_g']) for s,i,f,x in items if (f==6087)==flag])
                 for name,flag in [('6087',True),('others',False)]}
    exc={str(z):table([(s,x['primary_g']) for s,i,f,x in items if f!=z])['mean'] for z in sorted(set(r[2] for r in items))}
    def passes(k):
        g=summary[k+'_g']
        return g['mean']<=-.5 and g['negative']>=8 and all(v<0 for v in g['loo'].values()) and summary[k+'_n']['mean']>0
    print('primary, spatial',passes('primary'),passes('spatial'))
    for k,v in summary.items():
        print(k,*[round(x,5) for x in (v['mean'],*v['interval'],min(v['loo'].values()),max(v['loo'].values()))],
              v['positive'],v['zero'],v['negative'])
    print('groups',[(k,v['mean']) for k,v in groups.items()],'exclude',exc)
    for rows,name in [(detail,'requests.csv'),(heads,'states.csv')]:
        with open(name,'w',newline='') as h:
            writer=csv.DictWriter(h,fieldnames=list(dict.fromkeys(k for x in rows for k in x)),lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
    return dict(triggered=items,summary=summary,token_groups=groups,exclude_token=exc,
                token_concentration_hold=max(exc.values())>=0,
                numerical_gate='REVIEW_FOR_DISCUSSION_ONLY' if passes('primary') else 'HOLD',phase2_authorized=False)

def compare(a,b):
    if isinstance(a,dict):
        assert set(a)==set(b)
        return sum(compare(v,b[k]) for k,v in a.items())
    if isinstance(a,list):
        return sum(compare(v,w) for v,w in zip(a,b,strict=True))
    if type(a) in (float,int):assert abs(a-b)<1e-12,(a,b)
    else:assert a==b,(a,b)
    return 1

if __name__=='__main__':
    jobs=panel()
    out=derive(jobs,replay(jobs))
    own=json.loads(json.dumps(out,default=float,allow_nan=False))
    subprocess.run([sys.executable,'-IB',str(ROOT/'opening/check.py'),str(D),REF,REF],check=True)
    other=json.loads(subprocess.check_output([sys.executable,'-IB',str(ROOT/'opening/review.py'),str(D),REF,REF]))
    print('DUAL',compare(own,other))
    with open('statistics.json','w') as h:
        json.dump({k:v for k,v in own.items() if k!='triggered'},h,indent=2,sort_keys=True)
        h.write('\n')
