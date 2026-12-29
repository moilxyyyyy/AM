"""CPU-only source reconstruction. Public scores and original, unchanged ties."""
import sys,json
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(1,str(ROOT/'lengthdiag'))
from inspect_run import v,read,lines,digest,need,stamp,OLD,P,MOUNTS,public as previous
D=ROOT/'experiment_artifacts/memory_length_evidence_01'
DOC='3b17a19443488bf21375c3c2b6b59565d6de3522'
PLAN=D/'length/TRI/plan.json'


import functools
@functools.lru_cache(maxsize=1)
def parent():
    need(digest(D/'MANIFEST.sha256')=='52dacf1096bc26b91f1b31725c0ee8e927d392b4b37c97256353b618434537f2','PARENT')
    previous(D,DOC)


def scan():
    rows=[]
    for c in read(PLAN)['rows']:
        i=c['id']
        y=read(D/'length/TRI'/(i+'.json'))['natural']
        offset=len(c['prefix'])+len(c['headers'][0])
        written={}
        track=[]
        for s in y['rounds']:
            rank=[(q-offset,j) for q,j,_ in s['rank']]
            for q,j,_ in s['write']:written[q-offset]=j
            track.append([s['t'],min((q for q,j in written.items() if j==2),default=96),
                          sum(j==2 for j in written.values()),sum(j!=2 for q,j in rank if q<8)])
        s=y['rounds'][48]
        targets=[[q-offset,j] for q,j,_ in s['rank'] if q<offset+8 and j!=2]
        eligible=s['write'][0][:2]==[offset+16,2] and bool(targets)
        rows.append(dict(id=i,end=y['tokens'].index(2),eligible=eligible,first=targets[:1],
            non_eos=sum(j!=2 for q,j,h in s['rank']),track=track))
    return rows


def selections():
    for a in ['TRI','AR']:
        d=D/'evidence'/a
        for n,c in enumerate(read(d/'plan.json')['rows']):
            x=read(d/(c['id']+'.json'))
            s=x['scores']
            order=[(z+(n-16)%20//5)%4 for z in [0,1,3,2]]
            view='toy' if n<16 else ['full-','empty-','other+','other-','alt-'][(n-16)%5]
            best=sorted(s,reverse=True)
            yield dict(arm=a,id=c['id'],view=view,gap=best[0]-best[1],
                winners=sorted(order[j] for j,t in enumerate(s) if t==best[0]) if n>=16 else [],
                letters=c['letters'],scores=s,row=x['row'],top=x['top'])


def main():
    parent()
    rows=scan()
    print('short eligible',Counter((r['end']<8,r['eligible']) for r in rows))
    print('pilot eligible',sum(r['eligible'] for r in rows[:8]))
    for short in [True,False]:
        selected=[r for r in rows if (r['end']<8)==short]
        print('short',short,'left at 48,56',*[Counter(r['track'][t-1][1] for r in selected) for t in (48,56)])
        print('first EOS',Counter(next(s[0] for s in r['track'] if s[2]) for r in selected))
        print('first non-EOS',Counter(next(s[0] for s in r['track'] if s[2]<(2*s[0] if s[0]<=32 else 32+s[0])) for r in selected))
        print('nonEOS at 49',Counter(r['non_eos'] for r in selected))
        print('top promoted',Counter(tuple(r['first'][0]) for r in selected if r['eligible']))
    for a in ['TRI','AR']:
        for name in ['full-','empty-','other+','other-','alt-']:
            z=[q for q in selections() if q['arm']==a and q['view']==name]
            print(a,name,'tie/near<=0.125 incl ties',sum(x['gap']==0 for x in z),sum(x['gap']<=.125 for x in z),
                  'ties',Counter(tuple(x['winners']) for x in z if x['gap']==0))
    need(stamp(rows)=='3e3230f5662216c273ca6e73b090cf7d9abec568834f7f6351596551e166bbeb','TRACK')
    print('track digest',stamp(rows))


if __name__=='__main__':main()
