"""Materialize queue decisions, never load the arm table."""
from pathlib import Path
import hashlib,csv,sys,json
from collections import Counter
D=Path(__file__).resolve().parent
R=D.parent
sys.path.insert(0,str(R/'native_h0b'))
import score
E=R/'experiment_artifacts/native_h_paired'
P=R/'native_h0b/panel.csv'
def sha(b):return hashlib.sha256(b).hexdigest()
def check():
    assert sha(P.read_bytes())=='8cf95b506d107f6020e5bf69b320ecb23badec1fbc456d9b10226d1fe4b044bb'
    assert sha((E/'queue.jsonl').read_bytes())=='eed743cf1bc88f60426d38988b9dc905f219017790ac4bd6b160699b9e1094ea'
    q=list(map(json.loads,(E/'queue.jsonl').read_text().splitlines()))
    pan=list(csv.DictReader(P.read_text().splitlines()))
    assert len(set(a['row_key'] for a in pan))==len(pan)==266
    assert len({r['key'] for r in q})==57 and Counter(r['seq']for r in q)==Counter({i:1 for i in range(1,58)})
    lines=(D/'votes.txt').read_text().splitlines()
    assert len(lines)==len(q)==57
    for rec in map(json.loads,(D/'drafts.jsonl').read_text().splitlines()):
        assert rec['sha256']==sha(('\n'.join(lines[:rec['done']])+'\n').encode())
    for j,(r,line) in enumerate(zip(q,lines),1):
        i,o,a,b,c,t=line.split()
        ok=not(r['capped'] or r['residual']) and score.parse(r['text']) is not None
        assert int(i)==j and (o!='!')==ok and t and (c=='-' or set(c)<=set('CTSRF'))
        assert ok or a==c=='-'
        def nums(x):
            if x in ('-','!'):return []
            assert sorted(set(x))==list(x)
            return list(map(int,x))
        old,new,part=map(nums,(o,a,b))
        rows=[x for x in pan if int(x['seq'])==r['seq']]
        hits=[];u=[];seen=[];required=[]
        for x in rows:
            op,k=x['action'].split(':')
            k=int(k)
            s=x['semantic']
            if s=='ADD':required.append(k)
            active=k in (new if op=='ADD' else old)
            if active:seen.append(x)
            if ok and (s in ('KEEP','ADD') and active or s=='REMOVE' and not active):hits.append(x['row_key'])
            if active and s=='UNCERTAIN':u.append(x['row_key'])
        assert len(seen)==len(old)+len(new) and set(part)<=set(required)-set(new),(i,required,part)
        assert all(x['semantic'] in ('ADD','UNCERTAIN') for x in seen if x['action'].startswith('ADD'))
        yield dict(index=j,key=r['key'],seq=r['seq'],text_sha=sha(r['text'].encode()),valid=ok,
                   active_old=old,added=new,partial=part if ok else [],fragments=[] if ok else part,
                   flags='' if c=='-' else c,unsafe=c!='-',reason=t,hits=hits,uncertain_present=u)
if __name__=='__main__':
    assert __debug__
    out=''.join(json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\n' for x in check())
    assert (D/'judgments.jsonl').read_bytes()==out.encode()
    print('57 / 57 sealed',sha(out.encode()))
