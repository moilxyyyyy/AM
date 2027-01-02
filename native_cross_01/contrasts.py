"""For the advisor AFTER sealing only. No decoding or automatic semantic votes."""
import sys,csv,itertools,random
from pathlib import Path
from fractions import Fraction
sys.path.insert(0,str(Path(__file__).resolve().parent))
from protocol import R,need,sha
sys.path.insert(0,str(R/'native_h0b'))
import score
PANEL=list(csv.DictReader((R/'native_h0b/panel.csv').read_text().splitlines()))
GROUPS=[[x for x in PANEL if int(x['seq'])==i] for i in range(1,58)]
# column order FIX-V, FIX-F, INTACT-F, INTACT-V
W={'primary':(-1,0,0,1),'FIX_V-F':(1,-1,0,0),'INTACT_V-F':(0,0,-1,1),
   'F_INTACT-FIX':(0,-1,1,0),'interaction':(-1,1,-1,1)}
def bind(records,queue,votes):
    q={x['key']:x for x in queue}
    v={x['key']:x for x in votes}
    need(len(q)==len(queue)==len(votes)==len(v) and q.keys()==v.keys(),'BIND')
    out={}
    for i,r in enumerate(records,1):
        k=r['key']
        x=q[k]; y=v[k]
        valid=not(x['capped'] or x['residual']) and score.parse(x['text']) is not None
        need(i==x['seq']==y['seq']==r['seq'] and y['valid'] is valid and
             y['text_sha']==sha(x['text'].encode()) and y['reason'].strip(),'VOTE')
        out[i]=y
    need(len(out)==57,'MISSING')
    return out

def compute(arms):
    """Shared interpretation per obligation, shared source draws across all contrasts."""
    need(len(arms)==4 and all(set(a)==set(range(1,58)) for a in arms),'ARMS')
    vectors=[];bounds={k:[0,0] for k in W}
    for i,g in enumerate(GROUPS,1):
        u={x['row_key']:x['action'].startswith('ADD') for x in g if x['semantic']=='UNCERTAIN'}
        def values(y):
            z=score.semantic(g,y['valid'],y['hits'],y['unsafe'])
            seen=set(y['uncertain_present'])
            need(len(seen)==len(y['uncertain_present']) and seen<=u.keys() and (y['valid'] or not seen),'U')
            yield z['primary']
            for bits in itertools.product((False,True),repeat=len(u)):
                n,d=z['counts']['ADD']
                ok=z['usable']
                for (k,add),flag in zip(u.items(),bits):
                    if add and flag:d+=1;n+=int(k in seen)
                    if not add and flag!=(k in seen):ok=False
                yield Fraction(n,d) if ok else 0
        main,*alts=zip(*(values(a[i]) for a in arms))
        vectors.append(main)
        for name,w in W.items():
            changes=[sum(t*c for t,c in zip(a,w)) for a in alts]
            bounds[name][0]+=min(changes)
            bounds[name][1]+=max(changes)
    out={}
    for name,w in W.items():
        d=[sum(t*c for t,c in zip(a,w)) for a in vectors]
        doubled=[int(t*2) for t in d]
        need(all(x==2*t for x,t in zip(doubled,d)),'SCALE')
        rng=random.Random(42)
        boots=sorted(sum(doubled[rng.randrange(57)] for _ in range(57)) for _ in range(10000))
        out[name]=dict(delta=sum(d)/57,wins=sum(t>0 for t in d),ties=d.count(0),losses=sum(t<0 for t in d),
            interval=(Fraction(boots[249],114),Fraction(boots[9749],114)),
            sensitivity=tuple(Fraction(t,57) for t in bounds[name]))
    need(out['primary']==score.paired(PANEL,arms[0],arms[3]),'0B')
    return out
