"""Second route. Independent joins, historical scoring and cost arithmetic."""
import csv, json, hashlib
from fractions import Fraction
from collections import Counter
from pathlib import Path
D=Path(__file__).resolve().parent
R=D.parent
A=R/'experiment_artifacts'
B=A/'ab_maskfix_b13'
H=A/'native_h1'
J=R/'gmem_research/audits/native_h1/advisor'
def lines(p):return list(map(json.loads,p.read_bytes().splitlines()))
def encode(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode()
def digest(x):return hashlib.sha256(x).hexdigest()
def replay():
    assert __debug__
    def by(xs,k):
        m={x[k]:x for x in xs}
        assert len(m)==len(xs)
        return m
    doc=by(lines(A/'native_h0/lengths.jsonl'),'uid')
    inputs=lines(B/'infer/inputs.jsonl')
    groups=json.loads((B/'maps/infer.json').read_bytes())
    uids=[groups[x['request_id']]['uid'] for x in inputs]
    fit=lines(B/'freeze/train.jsonl')
    assert len(set(uids))==57 and len(set(d['group_key'] for d in groups.values()))==57
    assert len(fit)==926 and Counter(r['mode'] for r in fit)==dict(FULL=309,PLAN=309,FILL=308)
    assert Counter(r['uid'] for r in fit if r['mode']=='FULL')==Counter(k for k,x in doc.items() if x['part']=='fit')
    assert set(uids)=={k for k,x in doc.items() if x['part']=='dev'}
    bind=by([r for r in lines(H/'bindings.jsonl') if r['arm']=='INTACT'],'uid')
    assert set(bind)==set(uids)
    queue=by(lines(H/'queue.jsonl'),'key')
    votes=by(lines(J/'judgments.jsonl'),'key')
    panel=list(csv.DictReader((R/'native_h0b/panel.csv').read_text().splitlines()))
    assert len(queue)==len(votes)==114 and set(queue)==set(votes)
    total=Fraction()
    costs=[]
    for i,u in enumerate(uids,1):
        r=bind[u]
        n=doc[u]['p']
        k=r['key']
        q,v=queue[k],votes[k]
        assert i==r['seq']==q['seq']==v['seq'] and r['prefix']==doc[u]['prefix']
        assert r['model']=='33c3f53f9ac89f80a94cf2bd72decb810ed79804f1b1b2b5c7c334d78252b3a1'
        assert digest(encode(q))==r['queue_digest'] and digest(q['text'].encode())==v['text_sha']
        hits=set(v['hits'])
        a,b=[{x['row_key'] for x in panel if int(x['seq'])==i and x['semantic'] in which}
             for which in [('ADD',),('KEEP','REMOVE')]]
        if v['valid'] and not v['unsafe'] and not b-hits:total+=Fraction(len(a&hits),len(a))
        t=r['calls']
        assert t%32==0 and 32<=t<=640 and r['tokens']==t*(n+(32+t)//2)
        assert n+640<=8192
        costs.append([i,n,64*n+40960,640*(n+336),t,r['tokens'],r['prefix']])
    assert total==Fraction(5,2)
    assert sum(2*x[2]+x[3] for x in costs)==183180288
    assert digest(encode(costs))=='202f89e22872eaa1ae5856b77c9492dc6fbf620eec54050f49db1138ed3280c2'
    print('JOIN_OK 309/57 cached score',total/57,'positions',sum(2*x[2]+x[3] for x in costs))
if __name__=='__main__':replay()
