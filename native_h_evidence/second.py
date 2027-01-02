"""Reverse check from sealed cards, raw map and unordered action sets."""
import csv, json, hashlib, re
from statistics import median
from collections import Counter, defaultdict
from pathlib import Path
D=Path('native_h_evidence')
B=Path('experiment_artifacts/ab_maskfix_b13')
def records(p,sep=','):
    return list(csv.DictReader(p.read_text().splitlines(),delimiter=sep))
def index(p,sep=','):
    rr=records(p,sep)
    out={int(r['seq']):r for r in rr}
    assert len(out)==len(rr)
    return out
def digest(b):
    return hashlib.sha256(b).hexdigest()
def encode(v):
    return json.dumps(v,separators=(',',':'),ensure_ascii=False).encode()
def audit():
    assert __debug__
    dev=[json.loads(s) for s in (B/'infer/inputs.jsonl').read_bytes().splitlines()]
    ids=json.loads((B/'maps/infer.json').read_text())
    meta=index(D/'screen.csv')
    last=index(D/'direct.tsv','\t')
    cards=index(D/'cards.tsv','\t')
    prior=index(Path('native_h_local/development.csv'))
    raw=records(Path('native_h0b/panel.csv'))
    rows=records(D/'cells.csv')
    assert len(meta)==len(dev)==57 and len(rows)==80 and len(prior)==44
    assert len(set(ids[x['request_id']]['group_key'] for x in dev))==57
    prompts=Path('gmem_research/prompts/v3')
    prefix=(prompts/'common.txt').read_bytes()+b'\n\nTASK=T2 MODE=FULL\n'+(prompts/'full.txt').read_bytes()+b'\nDATA\n'
    sizes=[]
    stats=Counter()
    scores=defaultdict(Counter)
    pair=defaultdict(list)
    for i,r in meta.items():
        src=dev[i-1]
        assert ids[src['request_id']]['uid']==r['uid']
        actions=[x for x in raw if x['seq']==str(i)]
        ks,rs,us=[{int(x['action'].split(':')[1]) for x in actions if x['semantic']==s and not x['action'].startswith('ADD')} for s in ['KEEP','REMOVE','UNCERTAIN']]
        assert ks|rs|us==set(range(len(src['O'])))
        assert r['mask']==''.join('R' if j in rs else 'K' if j in ks else 'U' for j in range(len(src['O'])))
        assert int(r['add'])==sum(x['semantic']=='ADD' for x in actions)
        assert int(r['prior44'])==(i in prior)
        assert int(r['plan_match'])==(set(src['plan']['drop'])==rs)
        if set(src['plan']['drop'])!=rs: stats['drop_diff']+=1
        decision=('none' if not rs else 'multiple' if len(rs)>1 else 'no_keep' if not ks else
                  'uncertain' if us else 'move' if max(ks)>max(rs) else 'inspect')
        assert r['gate']==decision and (i in last)==(decision=='inspect')
        stats[decision]+=1
        if i in last:
            assert int(r['add'])==2
            j=int(last[i]['start'])
            assert src['N'][j][0]=='user' and 'assistant' in [t[0] for t in src['N'][j+1:]]
        assert (r['card']!='-')==(i in cards)
        if i not in cards: continue
        assert decision in ['inspect','move']
        c=cards[i]
        vals=[c['left'],c['right']]
        oldvals=vals if i!=24 else ['their own car','a car on hire']
        k=[src['O'][j] for j in sorted(ks)]
        tail=src['O'][next(iter(rs))][1:]
        rank=c['frame']=='rank'
        assert r['card']==c['frame']
        stats[c['frame']+'_K']+=len(k)
        stats[c['frame']+'_in44']+=i in prior
        stats[c['frame']+'_moved']+=decision=='move'
        def full(b):
            txt=c['o_template']
            value=(txt+' '+' over '.join(vals[::1-2*b])) if rank else txt.replace('{}',oldvals[b])
            return k+[[value]+tail]
        obs=[x for x in rows if int(x['seq'])==i]
        assert len(obs)==(8 if rank else 4)
        before=len(prefix+encode(dict(O=src['O'],H=src['H'],N=src['N'],D=[])).replace(b'<',br'\u003c').replace(b'>',br'\u003e'))
        after=int(obs[0]['p_bytes'])
        sizes.append((before,after,after/before))
        texts={}
        if rank:
            for a,b in [vals,vals[::-1]]:
                for rel in ['above','below']:
                    n=f"{c['n_template']} {a} {rel} {b}."
                    texts[n]=(a if rel=='above' else b,rel,str(vals.index(a)),rel)
        else:
            for a in vals:
                texts[c['n_template'].replace('{}',a)]=(a,'-','-',a)
        expected={}
        for b in (0,1):
            for n,(winner,rel,first,pivot) in texts.items():
                now=vals.index(winner)
                wire=(prefix+b'{"O":'+encode(full(b))+b',"H":[["user","Can we talk?"],["assistant","Sure."]],"N":[["user","'+n.encode()+b'"]],"D":[]}')
                pos=wire.index(n.encode())
                answer=encode(full(now))
                expected[digest(wire)]=list(map(str,[i,b,now,first,rel,len(k),pos,pos+n.index(pivot),len(wire),len(answer),digest(wire),digest(answer)]))
        assert set(expected)==set(x['prompt'] for x in obs)
        for x in obs:
            assert expected[x['prompt']]==list(x.values())
            t,b=int(x['current']),int(x['old'])
            rules={'old':b,'opposite':1-b}
            if rank:
                j=int(x['first'])
                rules.update(first=j,last=1-j,above_A=int(x['relation']=='below'),
                             order_with_relation=j^int(x['relation']=='below'))
            for rule,v in rules.items():
                scores[c['frame']][rule]+=int(v==t)
                pair[i,b,x['first'],rule].append(int(v==t))
    assert all(len(a)==2 for a in pair.values())
    print(dict(stats))
    print('Native, derived, fraction (bytes)',[(min(z),median(z),max(z)) for z in zip(*sizes)])
    print('Target bits only', {k:dict(v) for k,v in scores.items()})
    print('Both correct at fixed O and order', Counter(rule for (*_,rule),v in pair.items() if sum(v)==2))
if __name__=='__main__': audit()
