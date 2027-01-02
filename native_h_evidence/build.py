"""Static only. From repository root with python -I -B."""
import csv, hashlib, io, json, re, sys
from collections import Counter
from itertools import product
from pathlib import Path

D = Path('native_h_evidence')
def table(name, sep=','):
    with open(name, encoding='utf8') as f:
        return list(csv.DictReader(f, delimiter=sep))

def wire(x):
    return json.dumps(x, ensure_ascii=False, separators=(',',':')).replace('<',r'\u003c').replace('>',r'\u003e')

def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()

def emit(name, data):
    f = io.StringIO()
    w = csv.DictWriter(f, fieldnames=list(data[0]), lineterminator='\n')
    w.writeheader()
    w.writerows(data)
    out = D/name
    if sys.argv[1:]==['--build']:
        with out.open('x', encoding='utf8') as g:
            g.write(f.getvalue())
    else:
        assert out.read_bytes()==f.getvalue().encode(), name

def screen(s):
    if 'R' not in s: return 'none'
    if s.count('R')!=1: return 'multiple'
    if 'K' not in s: return 'no_keep'
    if 'U' in s: return 'uncertain'
    return 'inspect' if s.endswith('R') else 'move'

def run():
    assert __debug__
    f=json.load(open('native_h0/inputs.json'))
    def read(k):
        path,h=f[k]
        s=Path(path).read_text()
        assert sha(s)==h
        return s
    template=read('common')+'\n\nTASK=T2 MODE=FULL\n'+read('full')+'\nDATA\n'
    dev=list(map(json.loads,read('dev').splitlines()))
    m=json.loads(read('maps'))
    p=table('native_h0b/panel.csv')
    loc=table('native_h_local/development.csv')
    assert len(dev)==len({m[d['request_id']]['group_key'] for d in dev})==57
    assert len(p)==len({x['row_key'] for x in p})==266
    cards=table(D/'cards.tsv','\t')
    direct=table(D/'direct.tsv','\t')
    pool=[]; cells=[]
    for i,d in enumerate(dev,1):
        z=[x for x in p if int(x['seq'])==i]
        old={int(x['action'].split(':')[1]):x['semantic'] for x in z if not x['action'].startswith('ADD:')}
        o=d['O']
        assert len(o)==len(old) and set(old.values())<={'KEEP','REMOVE','UNCERTAIN'}
        mask=''.join(old[j][0] for j in range(len(o)))
        uid=m[d['request_id']]['uid']
        prior=[x for x in loc if int(x['seq'])==i]
        if prior: assert (prior[0]['uid'],prior[0]['mask'])==(uid,mask)
        gate=screen(mask)
        if gate=='inspect':
            a=next(x for x in direct if int(x['seq'])==i)
            tail=d['N'][int(a['start']):]
            assert tail[0][0]=='user' and any(r=='assistant' for r,_ in tail[1:])
        chosen=[x for x in cards if int(x['seq'])==i]
        assert len(chosen)<=1
        pool.append(dict(seq=i,uid=uid,mask=mask,add=sum(x['semantic']=='ADD' for x in z),
            plan_match=int(d['plan']['drop']==[j for j,v in enumerate(mask) if v=='R']),
            gate=gate,prior44=int(bool(prior)),card=chosen[0]['frame'] if chosen else '-'))
        if not chosen: continue
        c=chosen[0]
        assert gate in ('inspect','move') and d['N'][int(c['n0'])][0]=='user'
        opts=[c['left'],c['right']]
        assert len(opts[0])==len(opts[1]) and opts[0]!=opts[1] and all(x.isascii() for x in opts)
        k=[v for j,v in enumerate(o) if mask[j]=='K']
        meta=o[mask.index('R')][1:]
        rank=c['frame']=='rank'
        assert rank or c['frame']=='single'
        def target(t):
            s=c['o_template']
            if rank: s+=' '+opts[t]+' over '+opts[1-t]
            else: s=s.format((['their own car','a car on hire'] if i==24 else opts)[t])
            return k+[[s,*meta]]
        bundle=[]
        for oldbit,newbit,pos in product(range(2),range(2),range(2 if rank else 1)):
            op='above' if pos==newbit else 'below'
            if rank:
                n=' '.join([c['n_template'],opts[pos],op,opts[1-pos]])+'.'
                pivot=n.index(' '+op+' ')+1
            else:
                n=c['n_template'].format(opts[newbit])
                pivot=n.index(opts[newbit])
            assert not re.search(r"\b(no|not|never|without|instead|actually|correction|confirm|deny|false|true)\b|n.t\b",n,re.I),n
            x=dict(O=target(oldbit),H=[['user','Can we talk?'],['assistant','Sure.']],N=[['user',n]],D=[])
            y=target(newbit)
            assert x['O'][:-1]==y[:-1]==k and (y==x['O'])==(oldbit==newbit)
            prompt=template+wire(x)
            assert prompt.count(n)==1 and uid not in prompt and not re.search('<[|]',prompt)
            start=len(prompt[:prompt.index(n)].encode())
            bundle.append(dict(seq=i,old=oldbit,current=newbit,first=pos if rank else '-',
                relation=op if rank else '-',keep=len(k),n_byte=start,pivot=start+pivot,
                p_bytes=len(prompt.encode()),y_bytes=len(wire(y).encode()),prompt=sha(prompt),answer=sha(wire(y))))
        for key in ['p_bytes','y_bytes','n_byte','pivot']:
            assert len({x[key] for x in bundle})==1,(i,key)
        for key in ['old','current','answer','first','relation']:
            assert Counter(x[key] for x in bundle if x['old']==x['current'])==Counter(x[key] for x in bundle if x['old']!=x['current'])
        cells+=bundle
    assert [int(x['seq']) for x in direct]==[r['seq'] for r in pool if r['gate']=='inspect']
    assert len({r['seq'] for r in cells})==len(cards)==12
    assert len(cells)==len({r['prompt'] for r in cells})==80
    assert len({r['uid'] for r in pool})==57
    emit('screen.csv',pool)
    emit('cells.csv',cells)
    print(Counter(r['gate'] for r in pool), Counter(r['card'] for r in pool), len(cells))
if __name__=='__main__': run()
