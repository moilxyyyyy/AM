"""Independent reconstruction. No continuation or production imports."""
from pathlib import Path
import sys, csv, json, math, struct, re, hashlib
from collections import Counter
assert not sys.flags.optimize
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
prior=HERE.parents[1]/'memory_opening_01/advisor'
H=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert H(prior/'audit.py')=='f4217393fb0391c365855ea72bd028d333754cca8eecaec88e4c118ff955dfd7'
sys.path.insert(0,str(prior))
import audit as first
from audit import stamp,read
D=ROOT/'experiment_artifacts/memory_opening_02'
REF='8abf9df76989565b57a5e8838ce1207c711eb568'
BASE='c4aa2379eaf2d29984d837bc6a082798b7a9c259'
MAN='aaea99894bc3963917099e681b92ea0154fa3a7ece706b624a28788f168ca11c'
def check(x,rank,off):
    assert sorted(z[0] for z in rank)==[j-off for j,u in enumerate(x) if u==5],'positions'
    for q,w,h,d,e,j,b in rank:
        assert re.fullmatch('[a-f0-9]{64}',d) and 0<=float.fromhex(h)<=math.log(155132)+1e-4
        assert all(type(v)==int for v in (q,w,j)) and 3<=j<155136 and j not in (5,6)
        assert all(math.isfinite(v) and struct.unpack('f',struct.pack('f',v))[0]==v for v in [b,e])
        assert w==(j if b>e else 2),'winner'
    assert rank==sorted(rank,key=lambda z:(float.fromhex(z[2]),z[0])),'order'

def inputs():
    jobs=first.panel()
    ranks=first.replay(jobs)
    return jobs,ranks

def run(jobs,ranks,d=D,pin=True):
    assert H(ROOT/'continuation/TASK.md')=='0d2208eb5ef9b66e864c984ec693938fcc70eefd0271483d2c1c7fb9637a4467'
    m=d/'MANIFEST.sha256'
    assert not pin or H(m)==MAN
    names=sorted(s+ext for s in ('pilot','rest') for ext in ('.lock','.json'))
    assert sorted(p.name for p in d.iterdir())==sorted(names+[m.name])
    assert m.read_bytes()==''.join(H(d/f)+'  '+f+'\n' for f in names).encode()
    ids=list(jobs)
    known={stamp(y) for _,_,states,_ in jobs.values() for y in states.values()}
    assert len(known)==210
    fresh=set()
    log=[]
    route=Counter()
    last=None
    device=None
    files={}
    lines=0
    texts={}
    bindings=set()
    for stage,start,end in [('pilot',0,4),('rest',4,48)]:
        name=stage+'.json'
        files[name]=H(d/name)
        b=json.loads((d/name).read_bytes())
        assert b['stage']==stage and b['mount']==b['exit_mount']==first.MOUNT and b['layers']==224
        assert b['device']==1 and b['name']=='NVIDIA A100-SXM4-80GB' and device in (None,b['gpu'])
        device=b['gpu']
        n0,l0=len(fresh),lines
        for i,obj in zip(ids[start:end],b['records'],strict=True):
            k,off,states,trace=jobs[i]
            assert obj['id']==i,'request'
            old=json.loads((first.V/'runs'/(i+'.json')).read_bytes())
            pref=states['X'][:off]
            n=pref+[5]*96
            for t,u in enumerate(old['trace'],1):
                assert t==u['t'] and u['x_sha256']==stamp(n)
                check_order=sorted(u['rank'],key=lambda a:(float.fromhex(a[2]),a[0]))
                assert sorted(a[0] for a in check_order)==[j for j,x in enumerate(n) if x==5]
                assert u['commits']==[a[:2] for a in check_order[:1+int(t<=32)]]
                for q,w in u['commits']:n[q]=w
                assert stamp(n)==u['z_sha256']
            assert n[off:]==old['tokens'][0] and 5 not in n
            natural=[n[off:],old['texts'][0]]
            table={stamp(x):(tag,ranks[i,tag]) for tag,x in states.items()}
            active='F' in states
            live={}
            eq=None
            at=None
            f=None
            if active:
                f=states['F'][off]
                assert natural==[[2]*96,'']
                live['E']=states['X'][:]
                if next(z[1] for z in ranks[i,'D'] if z[0]==0)==f:live['T']=states['X'][:]
            assert set(live)==set(obj['paths']),'active'
            new=iter(obj['fresh'])
            for t in range(40,65):
                if t>40 and 'T' in live and live['E']==live['T'] and eq is None:eq=t
                for a,x in live.items():
                    assert x.count(5)==65-t
                    h=stamp(x)
                    if h not in table:
                        row=next(new,None)
                        assert row and h not in known|fresh and h==row['state'],'state'
                        assert row['tag']==a+str(t) and row['id']==i
                        check(x,row['rank'],off)
                        table[h]=(row['tag'],row['rank'])
                        lines+=len(row['rank'])
                        fresh.add(h)
                    tag,rank=table[h]
                    route[tag if tag in states else 'shared' if tag[0]!=a else 'new_'+a]+=1
                    q,w=rank[0][:2]
                    if (a,t) in [('E',40),('T',41)]:
                        assert next(z[1] for z in rank if z[0]==0)==f
                        q,w=0,f
                    assert obj['paths'][a][t-40]==[tag,q,w] and x[off+q]==5,'step'
                    if q==24 and a=='E':at=(t,w)
                    x[off+q]=w
            assert next(new,None) is None,'surplus'
            if 'T' in live and eq is None and live['E']==live['T']:eq=65
            for a in 'NET':
                y=natural if a=='N' else obj[a]
                assert (y[0]==live[a][off:] and len(obj['paths'][a])==25) if a in live else y==natural,'terminal'
                vis=tuple(y[0][:(y[0]+[2]).index(2)])
                assert texts.setdefault(vis,y[1])==y[1]
                bindings.add(stamp(['MEMORY_OPENING_02',i,a,*y]))
            log.append(dict(id=i,seq=k['seq'],target=k['target'],placement=k['kind'],f=f,
                T_live=int('T' in live),first_equal_input=eq,E_p24_round=at and at[0],
                E_p24_token=at and at[1],fresh=len(obj['fresh'])))
        assert len(fresh)-n0==b['forwards']<=(111 if start==0 else 553)
        assert lines-l0<=(1288 if start==0 else 6394)
        path=d/(stage+'.lock')
        assert json.loads(path.read_bytes())==dict(stage=stage,base=BASE,ref=REF,doc=REF,
            prior=H(first.D/'MANIFEST.sha256'),previous=last,files=files,ids=ids[:end],forwards=len(fresh),rows=lines)
        last=H(path)
        print(stage,len(fresh)-n0,lines-l0,round(b['peak']/2**20,1))
    assert len(bindings)==144 and 598<=len(fresh)<=664
    print('route',dict(route),'unique fresh',len(fresh),'rows',lines,'bindings',len(bindings))
    print('merge',Counter(r['first_equal_input'] for r in log if r['T_live']))
    print('p24',Counter((r['E_p24_round'],r['E_p24_token']) for r in log if r['f']))
    return log

if __name__=='__main__':
    rows=run(*inputs())
    writer=csv.DictWriter(sys.stdout,fieldnames=list(rows[0]),lineterminator='\n')
    if '--csv' in sys.argv:
        writer.writeheader()
        writer.writerows(rows)
