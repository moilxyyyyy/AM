"""Frozen evaluation arithmetic on adjudicated ids. No automatic factual judgments."""
import json, random, itertools
from fractions import Fraction
from collections import Counter
from pathlib import Path

def need(ok,why):
    if not ok:raise ValueError(why)
def parse(text):
    try:
        rows=json.loads(text)
        if type(rows)!=list:return None
        for r in rows:
            if type(r)!=list or len(r)!=3:return None
            if not all(type(v)==str and v.strip() for v in r[:2]):return None
            if r[2] is not None and type(r[2])!=str:return None
            for v in r:
                if v is not None:v.encode('utf8')
        return rows
    except (ValueError,RecursionError,TypeError):return None
def canonical(x):
    def fold(v):return ' '.join(v.casefold().split()) if v is not None else None
    return fold(x[1]),fold(x[0]),fold(x[2])
def strict(old,gold,pred):
    valid=pred is not None
    o,g,p=[Counter(map(canonical,v)) for v in (old,gold,pred if valid else old)]
    def f(a,b):
        return 2*sum((a&b).values())/(sum(a.values())+sum(b.values())) if valid else 0
    a,r=g-o,o-g
    need(bool(a),'H requires additions')
    def delta(x,y):return Counter({(sign,k):n for sign,z in [(1,x-y),(-1,y-x)] for k,n in z.items()})
    return dict(valid=valid,new_f1=f(a,p-o),delta_f1=f(delta(g,o),delta(p,o)),state_f1=f(g,p),
        triple_exact=int(valid and g==p),retained_num=sum((p&g&o).values()),retained_den=sum((g&o).values()),
        stale_num=sum((r&(p-g)).values()),stale_den=sum(r.values()))
def semantic(rows,valid,hits,unsafe):
    # hit = required ADD/KEEP expressed or required REMOVE absent from active memory.
    # Null/invalid output is not evidence of successful retirement.
    need(type(valid)==type(unsafe)==bool and type(hits)==list and len(set(hits))==len(hits),'types')
    need(len({x['seq'] for x in rows})==1 and len({x['row_key'] for x in rows})==len(rows),'binding')
    ops={k:{x['row_key'] for x in rows if x['semantic']==k} for k in ['ADD','KEEP','REMOVE']}
    need(ops['ADD'] and set(hits)<=set.union(*ops.values()) and (valid or not hits),'hit')
    pairs={k:(len(set(hits)&v),len(v)) for k,v in ops.items()}
    raw=Fraction(*pairs['ADD'])
    usable=bool(valid and not unsafe and all(n==d for n,d in (pairs['KEEP'],pairs['REMOVE'])))
    return dict(primary=raw if usable else Fraction(0),raw=raw,counts=pairs,usable=usable)

def paired(panel,base,adapter):
    """Each arm maps 1-based seq -> valid, unsafe, hits and uncertain_present (row ids).
    For uncertain old triples, present means active. For additions, present means supported.
    Enumerate shared interpretations within each source, combine exact extrema additively.
    """
    groups={i:[x for x in panel if int(x['seq'])==i] for i in range(1,58)}
    need(set(base)==set(adapter)==set(groups) and len(panel)==266,'pairs')
    effects=[]
    lo,hi=Fraction(0),Fraction(0)
    for i,rows in groups.items():
        u={x['row_key']:x['action'].startswith('ADD') for x in rows if x['semantic']=='UNCERTAIN'}
        def score(arm,choice=None):
            r=arm[i]
            out=semantic(rows,r['valid'],r['hits'],r['unsafe'])
            seen=set(r['uncertain_present'])
            need(seen<=set(u) and (r['valid'] or not seen),'uncertainty')
            if choice is None or not out['usable']:return out['primary']
            n,d=out['counts']['ADD']
            for key,yes in zip(u,choice):
                if u[key]:
                    if yes:
                        d+=1
                        n+=int(key in seen)
                elif (key in seen)!=yes:return Fraction(0)
            return Fraction(n,d)
        effects.append(score(adapter)-score(base))
        values=[score(adapter,c)-score(base,c) for c in itertools.product((False,True),repeat=len(u))]
        lo+=min(values)
        hi+=max(values)
    rng=random.Random(42)
    twice=[int(2*x) for x in effects]
    need(all(x==Fraction(t,2) for x,t in zip(effects,twice)),'scale')
    boot=sorted(sum(twice[rng.randrange(57)] for _ in range(57)) for _ in range(10000))
    return dict(delta=sum(effects)/57,wins=sum(x>0 for x in effects),ties=effects.count(0),
                losses=sum(x<0 for x in effects),sensitivity=(lo/57,hi/57),
                interval=(Fraction(boot[249],114),Fraction(boot[9749],114)))

if __name__=='__main__':
    import csv
    d=Path(__file__).resolve().parent
    panel=list(csv.DictReader((d/'panel.csv').read_text().splitlines()))
    for t in ['{}','[] extra','[["a","b"]]','[["a",null,null]]','[[" ","b",null]]','[["a","b",2]]']:
        need(parse(t) is None,'invalid')
    need(parse('[]')==[] and parse('[["a","null",null]]')==[['a','null',None]],'wire')
    old=[['One','A',None],['Two','B',None]]
    gold=[old[0],['three','C','past']]
    need(strict(old,gold,gold)['new_f1']==1 and strict(old,gold,old)['new_f1']==0,'exact')
    need(strict(old,gold,gold+[gold[1]])['new_f1']==2/3,'multiplicity')
    need(strict(old,gold,None)['stale_num']==1 and strict(old,gold,None)['state_f1']==0,'fallback')
    for i in range(1,58):
        rs=[x for x in panel if int(x['seq'])==i]
        ids=[x['row_key'] for x in rs if x['semantic'] in ('KEEP','ADD','REMOVE')]
        need(semantic(rs,True,ids,False)['primary']==1,'full')
        need(semantic(rs,True,ids,True)['primary']==semantic(rs,False,[],False)['primary']==0,'unsafe')
        for x in rs:
            if x['semantic'] in ('KEEP','REMOVE'):
                need(semantic(rs,True,[k for k in ids if k!=x['row_key']],False)['primary']==0,'old')
        for bad in [ids+ids,['nonexistent']]:
            try:semantic(rs,True,bad,False)
            except ValueError as exc:need(str(exc) in ['hit','types'],'reason')
            else:raise AssertionError('bad hit')
    zero={i:dict(valid=False,hits=[],unsafe=False,uncertain_present=[]) for i in range(1,58)}
    full={i:dict(valid=True,hits=[r['row_key'] for r in panel if int(r['seq'])==i and r['semantic'] in ('ADD','KEEP','REMOVE')],unsafe=False,uncertain_present=[]) for i in zero}
    diff=paired(panel,zero,full)
    need(diff['delta']==diff['sensitivity'][1]==1 and diff['wins']==57 and diff['interval']==(1,1),'paired')
    need(diff['sensitivity'][0]<1 and paired(panel,full,full)['sensitivity']==(0,0),'shared')
    print('SCORE_FIXTURE_OK 57 groups')
