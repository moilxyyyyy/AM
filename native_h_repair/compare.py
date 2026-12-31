"""Route A statistics. Recompute from joined data and check each field against route B."""
import json,sys,csv
from pathlib import Path
from collections import Counter
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import materialize as m
def size(v):return len(m.wire(v).replace('<','\\u003c').replace('>','\\u003e').encode())
def tally():
    inputs=m.load()
    rows,ledger=m.build(*inputs)
    m.require(ledger==(D/'targets.csv').read_bytes() and m.sha(m.blob(rows))==(D/'full.sha256').read_text().strip(),'SEAL')
    times=[json.loads(t) for t in m.read(m.R/'experiment_artifacts/native_h0/lengths.jsonl','152c3ebba2e58580816a7cd3d929ec4e43c717094798101604043b4a7ded425e')]
    lengths={z['uid']:z for z in times if z['part']=='fit'}
    src,full,_,old,ed=inputs
    original={x['uid']:x for x in full}
    by={}
    counts=Counter()
    detail=list(csv.DictReader((D/'cases.csv').read_text().splitlines()))
    m.require(len(detail)==309,'N')
    for f,t,h,mark,test,edit in zip(src,rows,old,csv.DictReader(ledger.decode().splitlines()),detail,ed):
        i=int(h['i'])
        a=original[t['uid']]
        l=lengths[t['uid']]
        o=f['old_items']
        v=a['target']
        w=t['target']
        r,k,u,d,e,x=[m.ids(h[z]) for z in ('r','k','u','drop','e','x')]
        rem=set(t['plan']['drop'])
        refs=mark['target_refs'].split('.')
        z=mark['G']
        core0=h['g'].isdigit()
        core1=bool(r) and ('Z' if h['g']=='-' else 'G'+h['g'][-1]) in refs
        active={j for j,b in enumerate(o) if m.norm(b)[1] in {m.norm(a)[1] for a in w}}
        s0=len(r-d|x)
        l0=len(k&d-e)
        s1=len(active&r)
        l1=len(k-active)
        m.require(not s1 and not l1 and active==set(range(len(o)))-rem and (not r or core1),'OBLIGATIONS')
        before=core0 and not s0 and not l0
        after=core1 and not s1 and not l1
        b0=size(v)
        b1=size(w)
        checks=dict(i=i,typ=h['typ'],R=len(r),K=len(k),plus=len(u-rem),minus=len(u&rem),
          stale0=s0,lost0=l0,core0=int(core0),effective0=int(before),core1=int(core1),stale1=s1,lost1=l1,
          A=z.count('A'),W=z.count('W'),X=z.count('X'),M=z.count('M'),Z=refs.count('Z'),B=sum(j.startswith('B') for j in refs),
          n0=a['plan']['n'],n1=t['plan']['n'],items0=len(v),items1=len(w),same=int(v==w),
          bytes0=b0,bytes1=b1,p=l['p'],y0=l['y'])
        m.require({j:str(b) for j,b in checks.items()}==test,'B DIFF '+str(i))
        flags=dict(n=1,needK=bool(k),stale_source0=bool(s0),lost_source0=bool(l0),effective1=after,
            joint0=before and bool(k),joint1=after and bool(k),local0=core0 and not s0,
            coexist0=core0 and bool(s0),U_sources=bool(u),unambiguous_good0=before and not u,
            unambiguous_good1=after and not u,conservative0=before and not u and i not in CAUTION,
            conservative1=after and not u and i not in CAUTION,whole0=not d,whole1=not rem,
            same_plan=a['plan']==t['plan'],new_longer=b1>b0,over639_bytes=b1>639,old_over639_bytes=b0>639,
            unknown_old_kept=sum(o[j][2]=='unknown' for j in active),
            time_only=0,content_change=0,label_change=0,anchor_ancillary=sum(c.isdigit() for c in edit.split()[1]))
        oldg=v[len(o)-len(d):]
        for j,c in enumerate(z):
            if c!='W':continue
            t1=w[refs.index('G'+str(j))]
            flags['time_only']+=t1[:2]==oldg[j][:2]
            flags['content_change']+=t1[0]!=oldg[j][0]
            flags['label_change']+=t1[1]!=oldg[j][1]
        flags.update({a:b for a,b in checks.items() if a not in ['i','typ']})
        for g in ['all',h['typ'],'replacement' if r else 'other']:
            by.setdefault(g,Counter()).update(flags)
        counts['max_bytes']=max(counts['max_bytes'],b1)
        counts['max_p_plus_bytes_plus_eos']=max(counts['max_p_plus_bytes_plus_eos'],l['p']+b1+1)
    by['proxy']=counts
    return by
CAUTION={3,32,69,134,145,174,199,206,234,255,265}
if __name__=='__main__':print(json.dumps(tally(),sort_keys=True,indent=2))
