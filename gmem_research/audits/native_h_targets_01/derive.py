"""Derive case flags from sealed votes. Statements about old obligations only."""
import sys,csv,json
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from bind import *
CAUTION={3,32,69,134,145,174,199,206,234,255,265}
def old(v,r_active,k_held):
    k,r=v['k'],v['r']
    s=r&r_active
    m=k-k_held
    return dict(ret=len(r),keep=len(k),uncertain=len(v['u']),with_u=bool(v['u']),need_k=bool(k),
                stale=len(s),lost=len(m),stale_src=bool(s),lost_src=bool(m),both=bool(m and s))
def fit(v):
    d=v['drop'];r=v['r'];k=v['k'];a=(k|r)-d|v['e']|v['x']
    out=old(v,a,a)
    literal=bool(r-d);expressed=v['g'].isdigit()
    local=expressed and not out['stale']
    good=local and not out['lost']
    return dict(i=v['i'],typ=v['typ'],**out,planned=len(d),addition=v['added'],old=v['items'],
        literal=literal,revived=bool(v['x']),rewritten=len(v['e']),core=expressed,partial=v['g'].startswith('p'),
        missing=bool(r) and v['g']=='-',coexists=expressed and out['stale_src'],local=local,effective=good,
        joint=good and bool(k),clean=good and not v['u'],conservative=good and not v['u'] and v['i'] not in CAUTION,
        whole=not d,all_r=bool(r) and out['stale']==len(r),no_old_loss=not out['lost'])
def development_rows():
    p=load(A/'sources.csv','40c7b5c9f1c690d573a9c1920161b460c0d7c0dd26d6ed889a484b95f5b7d2ff')
    s={int(t['seq']):t for t in csv.DictReader(p.splitlines()) if t['arm']=='INTACT'}
    q=load(A/'judgments.jsonl','c546f583f788e411c12af1fd5f4575878db329439234061093a0eafe49a868a2')
    votes=[json.loads(a)for a in q.splitlines()]
    for v in development():
        i=v['i'];j=s[i];m=votes[int(j['index'])-1];valid=m['valid']
        require(m['seq']==i and str(valid)==j['valid'],i)
        held=set(m['active_old'])
        b=old(v,held,held)
        if valid:
            require(b['stale']==len(v['r'])-int(j['REMOVE']) and b['lost']==len(v['k'])-int(j['KEEP']),i)
        else:
            for z in ('lost','stale'):b[z]=0;b[z+'_src']=False
        a=(v['k']|v['r'])-v['drop']
        revised={8:{0},11:{1},32:{0},52:{2},48:{6},55:{1}}.get(i,set())
        require(revised<=v['k']&v['drop'],i)
        label=old(v,a,a|revised)
        yield dict(i=i,typ=v['typ'],**b,valid=valid,invalid=not valid,
            need_valid=valid and bool(v['r']),keep_valid=valid and bool(v['k']),
            valid_r=len(v['r'])*valid,valid_k=len(v['k'])*valid,
            copied=j['all_old']=='1',pass_old=valid and not b['stale_src'] and not b['lost_src'],
            positive=j['primary']!='0',stale_and_partial=b['stale_src'] and bool(m['partial']),
            stale_and_copy=b['stale_src'] and j['all_old']=='1',
            label_stale=label['stale'],label_lost=label['lost'],label_s=label['stale_src'],label_l=label['lost_src'],
            inherited=valid and bool(held&v['r']&a),beyond=valid and bool(held&v['r']-a),
            stale_outside=sum(1 for z in v['r']&held if z not in a),
            outside_loss=valid and bool((v['k']-held)&(a|revised)))
def stats(arr):
    def total(rows):
        return dict(n=len(rows),**{k:sum(int(r[k])for r in rows)for k in rows[0]if k not in ('typ','i')})
    return {k:total(rows) for k in ['ALL','RSET','OTHER','D','C','R','S','N','T','U'] if
            (rows:=[a for a in arr if k=='ALL' or k==a['typ'] or k==('RSET' if a['ret'] else 'OTHER')])}
def cross(dev):
    out={}
    for z in [False,True]:
        for y in [False,True]:
            v=[x for x in dev if x['valid'] and x['ret'] and x['label_s']==z and x['stale_src']==y]
            out[f'label{int(z)}_model{int(y)}']=[x['i']for x in v]
    return out
if __name__=='__main__':
    f=[fit(v)for v in decisions()]
    d=list(development_rows())
    write('training_cases.csv',f);write('development_cases.csv',d)
    target=dict(train=stats(f),dev=stats(d),cross=cross(d))
    (D/'summary.json').write_text(json.dumps(target,indent=2,sort_keys=True)+'\n')
