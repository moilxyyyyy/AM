"""Post-seal descriptive trace, not used for routing."""
import csv,json,sys
from pathlib import Path
from collections import Counter
A=Path(__file__).resolve().parent
root=A.parents[3]
def records(k,names):
    for name in names:
        yield from json.loads((root/f'experiment_artifacts/memory_opening_0{k}/{name}.json').read_bytes())['records']
cache={(r['id'],r['tag']):r['rank'] for r in records(1,['root','pilot','rest'])}
rows=[]
res=json.loads(Path(sys.argv[1]).read_bytes())['rows']
for x,r in zip(records(2,['pilot','rest']),res,strict=True):
    assert x['id']==r['id']
    if not x['paths']:continue
    tokens,text=x['E']
    end=tokens.index(2)
    assert tokens[end:]==[2]*(96-end)
    assert (x['T']==x['E'])==('T' in x['paths'])
    cache.update({(x['id'],z['tag']):z['rank'] for z in x['fresh']})
    hist=[]
    steps=x['paths']['E']
    for t,(tag,q,w) in enumerate(steps[1:],41):
        rank=cache[x['id'],tag]
        top={p:u for p,u,*_ in rank}
        if 1 in top:
            hist.append((t,top[1],q,w,sum(1 for p,u in top.items() if p<=7 and u!=2)))
    row={k:r[k] for k in ['id','seq','target','placement','f']}
    row.update(focus=r['E']['focus'],fact=r['E']['fact'],length=end,
        R41_top1=hist[0][1],R41_1to7=sum(z[0]<=7 and z[1]!=2 for z in cache[x['id'],'F']),
        P1_nonEOS_rounds=sum(v!=2 for _,v,*_ in hist),P1_last_nonEOS=max([t for t,v,*_ in hist if v!=2] or [0]),
        P1_write=hist[-1][0],P1_token=hist[-1][1],
        next_content=min([t for t,(_,p,w) in enumerate(steps,40) if p!=0 and w!=2] or [0]),
        first_eos_write=next(t for t,(_,p,w) in enumerate(steps,40) if p==end),
        P1_trace=' '.join(str(v) for t,v,*_ in hist))
    rows.append(row)
out=Path(sys.argv[2])
with out.open('w') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
for size in (True,False):
    group=[r for r in rows if (r['length']==1)==size]
    for k in ['R41_top1','R41_1to7','P1_write','P1_last_nonEOS','next_content']:
        print('single',size,k,Counter(r[k] for r in group))
ev={int(r['seq']):{} for r in res}
for z in csv.DictReader((root/'valuegen/evidence.tsv').open(),delimiter='\t'):
    if int(z['seq']) in ev:ev[int(z['seq'])][int(z['target'])]=list(map(int,z['E'].split(',')))
print('later evidence',sum(min(a[1])>max(a[0]) for a in ev.values()),len(ev))
print('both active pairs',[(r['seq'],r['placement'],r['E']['focus'],s['E']['focus']) for r in res for s in res
    if r['seq']==s['seq'] and r['placement']==s['placement'] and r['target']=='0' and s['target']=='1' and r['f'] and s['f']])
import hashlib
p=A.parents[1]/'memory_value_generation_01/advisor/votes.csv'
assert hashlib.sha256(p.read_bytes()).hexdigest()=='97835b62db3510d5aa40bd883e8aa12824d3530dc8df6776f3981a0cefa11693'
hist=[x for x in csv.DictReader(p.open(encoding='utf-8-sig')) if x['panel']=='new']
for arm in 'ABV':
    h=[x for x in hist if x['arm']==arm]
    assert len(h)==48 and all((x['target']=='1')==(x['category']=='correction') for x in h)
    print(arm,Counter((x['target'],x['focus']) for x in h))
    if arm in 'AB':
        for r in res:
            if r['E']['scores']['useful']:
                v,=[x for x in h if (x['seq'],x['target'],x['kind'])==(str(r['seq']),r['target'],r['placement'])]
                assert v['fact']=='partial' and v['focus']=='target'
                print('prior partial',arm,r['seq'],r['placement'],v['atoms'])
