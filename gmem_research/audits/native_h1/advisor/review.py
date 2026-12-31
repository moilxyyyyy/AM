"""Run after verifying the first seal. Frozen scores vs second.py at the source level."""
from pathlib import Path
import csv,sys,json,hashlib
from collections import Counter
D=Path(__file__).resolve().parent
R=D.parents[3]
B=R/'native_h0b'
sys.path[:0]=[str(D),str(B)]
import score,bind,seal,second
def read(p):return list(map(json.loads,p.read_bytes().splitlines()))
def diagnostic(o,g,p):
    if p is None:return {}
    remain=o.copy()
    oi=[];n=[];boundary=False
    for pos,x in enumerate(p):
        if x in remain:
            remain.remove(x)
            oi.append(o.index(x))
            boundary|=bool(n)
        else:n.append(x)
    def norm(x):return tuple(v or '' for v in score.canonical(x))
    def label(x):
        l,v,t=score.canonical(x)
        return not any(norm(x)==norm(a) for a in o+g) and any(y==v and w==t and l!=z for z,y,w in map(score.canonical,o+g))
    return dict(verbatim_old=len(oi),old_reordered=int(oi!=sorted(oi)),old_after_new=int(boundary),
        new_reordered=int(list(map(norm,n))!=sorted(map(norm,n))),duplicate=len(p)-len(set(map(score.canonical,p))),
        label_only=sum(map(label,n)),whole_old=int(o==p),old_prefix=int(p[:len(o)]==o),
        all_old=int(not remain),items=len(p),old_den=len(o),multi_old=int(len(oi)>1),multi_new=int(len(n)>1))
def main():
    assert __debug__
    dev=bind.data()[2]
    ix=json.loads((R/'native_h0/inputs.json').read_text())
    gold={x['request_id']:x for x in read(R/ix['gold'][0])}
    panel=list(csv.DictReader((B/'panel.csv').read_text().splitlines()))
    legacy=json.loads((B/'summary.json').read_text())['evaluation']['legacy18']
    votes=read(D/'judgments.jsonl')
    assert votes==list(seal.check())
    queue={r['key']:r for r in read(seal.E/'queue.jsonl')}
    data={x['key']:x for x in votes}
    arms={'BASE':{},'INTACT':{}}
    values={};pairs=[]
    for b in read(seal.E/'bindings.jsonl'):
        i=b['seq'];arm=b['arm']
        v=data.pop(b['key']);q=queue.pop(b['key'])
        assert q['seq']==v['seq']==i and i not in arms[arm]
        r=arms[arm][i]=dict((k,v[k])for k in ('valid','hits','unsafe','uncertain_present'))
        p=score.parse(q['text']) if not q['capped'] and not q['residual'] else None
        assert (p is not None)==r['valid']
        src=dev[i-1];g=gold[src['request_id']]
        rows=[x for x in panel if int(x['seq'])==i]
        sem=score.semantic(rows,r['valid'],r['hits'],r['unsafe'])
        hist=score.strict(src['O'],g['gold_items'],p)
        values[arm,i]=(sem,hist)
        z=dict(seq=i,arm=arm,index=v['index'],legacy=i in legacy,primary=sem['primary'],raw=sem['raw'],
            usable=sem['usable'],complete=sem['primary']==1,unsafe=r['unsafe'],flags=v['flags'],
            partial=len(v['partial']),fragment_items=len(v['fragments']),fragment=bool(v['fragments']),
            calls=b['calls'],positions=b['tokens'],cap=q['capped'],mask=q['residual'],eos=b['eos'],
            think=q['text'].lstrip().startswith('<think>'),think_end='</think>' in q['text'],
            malformed=not q['capped'] and not q['residual'] and p is None,
            **hist,**diagnostic(src['O'],g['G'],p))
        for k,(h,d) in sem['counts'].items():
            z[k]=h;z[k+'_den']=d
        z.update(lost_keep=p is not None and z['KEEP']<z['KEEP_den'],active_stale=p is not None and z['REMOVE']<z['REMOVE_den'])
        pairs.append(z)
    assert not data and not queue
    effect=score.paired(panel,*arms.values())
    independent,contrast=second.calculate()
    for key in values:assert values[key]==independent[key],key
    assert len(values)==len(independent)==114 and contrast==effect,(contrast,effect)
    def summary(rows):
        counts=Counter()
        for x in rows:counts.update({k:v for k,v in x.items()if k not in ['seq','index','arm','flags','legacy']})
        for k in ('primary','raw','new_f1','delta_f1','state_f1'):counts[k]=float(counts[k]/len(rows))
        counts['flags']=Counter(''.join(x['flags']for x in rows))
        counts['n']=len(rows)
        counts['gates']=Counter(''.join(c for c,k in zip('KRS',('lost_keep','active_stale','unsafe')) if x[k]) or 'pass' for x in rows if x['valid'])
        counts['retire_required_valid']=sum(x['valid'] and x['REMOVE_den']>0 for x in rows)
        counts['stale_full_copy']=sum(x['active_stale'] and x['all_old'] for x in rows)
        counts['stale_with_partial']=sum(x['active_stale'] and x['partial']>0 for x in rows)
        counts['stale_no_partial']=[x['seq'] for x in rows if x['active_stale'] and not x['partial']]
        counts['positive']=[x['seq'] for x in rows if x['primary']]
        counts['raw_positive']=[x['seq'] for x in rows if x['raw']]
        counts['valid_ids']=[x['seq'] for x in rows if x['valid']]
        counts['add_den_distribution']=Counter(x['ADD_den'] for x in rows)
        return counts
    result=dict(paired=effect)
    for arm in arms:
        by=[x for x in pairs if x['arm']==arm]
        result[arm]=summary(by)
        result[arm+'_18']=summary([x for x in by if x['legacy']])
    fields=list(dict.fromkeys(k for x in pairs for k in x))
    with (D/'sources.csv').open('w') as f:
        w=csv.DictWriter(f,fields,lineterminator='\n')
        w.writeheader();w.writerows(pairs)
    print(json.dumps(result,default=str,indent=2,sort_keys=True))
if __name__=='__main__':main()
