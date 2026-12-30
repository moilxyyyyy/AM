"""Independent public replay. Reads only fixed files, no opening imports or model."""
import csv, hashlib, json, math, re, sys
from pathlib import Path
from collections import Counter
import numpy as np
assert not sys.flags.optimize
ROOT = Path(__file__).resolve().parents[4]
V = ROOT/'experiment_artifacts/memory_value_generation_01'
A = ROOT/'gmem_research/audits/memory_value_generation_01/advisor/rounds.csv'
D = ROOT/'experiment_artifacts/memory_opening_01'
REF = 'ad29a0254d213cb3fb7db5155273f53711d8f5a0'
BASE = 'de68dd70fb038bdaff7189141a04ec22f507ccd1'
MOUNT = 'da4ac33c402382b8cfcf77fcbfc82e05a2857581657b5f69d968139827a03510'
H = lambda b: hashlib.sha256(b).hexdigest()
def stamp(x):
    return H(json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode())
def read(path,sha):
    b=path.read_bytes()
    assert H(b)==sha, path
    return b
def manifest(path,sha):
    return {l[66:]:l[:64] for l in read(path/'MANIFEST.sha256',sha).decode().splitlines()}
def panel():
    old=manifest(V,'89680120bbeb3e80a85390a4f5250ca0f179f1f59d54f3c13b57dbcdb4555e52')
    data=lambda s: read(V/s,old[s])
    plan=json.loads(data('plan.json'))
    assert plan['special']==[0,1,2,6] and plan['eos']==2
    pairs={c['id']:(c,json.loads(b)) for c,b in zip(plan['rows'],data('blind.jsonl').splitlines(),strict=True)}
    assert len(pairs)==384
    lines=read(A,'48079effd4833d5e0e3458ba251093e91acb388a0fd1a4967ad65d35fdbf1b60').decode('utf-8-sig').splitlines()
    keys=[r for r in csv.DictReader(lines) if r['arm']=='V' and r['panel']=='new']
    assert [(int(k['seq']),int(k['target']),k['kind']) for k in keys]==[
        (s,t,p) for s in (6,13,18,26,29,31,36,37,40,44,51,56) for t in (0,1) for p in ('front','near')]
    assert len(set(k['id'] for k in keys))==48
    jobs={}
    for k in keys:
        i=k['id']
        c,b=pairs[i]
        assert i==b['id']==H((b['content']+'\n1').encode())[:24] and b['n']==1
        prefix=c['prefix']+c['headers'][0]
        off=len(prefix)
        v=json.loads(data('runs/'+i+'.json'))
        assert v['id']==i and v['mount']==MOUNT and v['arm']=='TRI' and v['canvas']==stamp(c)
        assert v['spans']==[[off,off+95]] and len(v['trace'])==64 and 5 not in prefix
        state=prefix+[5]*96
        before={}
        pref=[]
        trace={}
        for n,z in enumerate(v['trace'][:52],1):
            assert z['t']==n and stamp(state)==z['x_sha256']
            before[n]=state.copy()
            order=z['rank']
            assert sorted(q for q,w,h in order)==[q for q,u in enumerate(state) if u==5]
            assert order==sorted(order,key=lambda u:(float.fromhex(u[2]),u[0]))
            assert z['commits']==[a[:2] for a in order[:2 if n<=32 else 1]]
            p0=next((w for q,w,h in order if q==off),state[off])
            assert int(k['p0_'+str(n)])==p0
            if 38<=n<=40: pref.append(p0)
            trace[n]=z
            for q,w in z['commits']: state[q]=w
            assert stamp(state)==z['z_sha256']
        x=before[40]
        f=pref[-1]
        q,w=trace[40]['commits'][0]
        eligible=x[off]==5 and q!=off and w==2 and f not in (2,7257) and pref==[f]*3
        states={'X':x}
        if eligible:
            assert q==off+24 and x[off:]==[5]*25+[2]*71
            assert [trace[t]['commits'] for t in range(40,52)]==[[[off+64-t,2]] for t in range(40,52)]
            for tag,edits in [('D',{24:2}),('F',{0:f}),('FD',{0:f,24:2}),
                              ('L',{}),('near',{13:5}),('far',{24:5})]:
                y=(before[52] if tag in ('L','near','far') else x).copy()
                for pos,token in edits.items():
                    assert y[off+pos]!=token
                    y[off+pos]=token
                states[tag]=y
            assert states['D']==before[41] and states['near']==before[51]
        jobs[i]=(k,off,states,trace)
    return jobs

def replay(jobs):
    read(ROOT/'opening/TASK.md','bd6a0c9b4d07a52f900097f9a2157b8ffc8f81ac2a0a6fbdbc1260dce384b9f7')
    hashes=manifest(D,'62b390a2a9d1f08a1f6869d6de8101095b44dc6b7fbd24791ecd6a23f15f75ee')
    assert len(hashes)==6 and {p.name for p in D.iterdir()}==set(hashes)|{'MANIFEST.sha256'}
    order=[(i,'X') for i in jobs]+[(i,t) for i,(_,_,states,_) in jobs.items() for t in states if t!='X']
    assert len(order)==len(set(order))==210
    bind=stamp([[i,t,stamp(jobs[i][2][t])] for i,t in order])
    assert bind=='65f5d8d2853fb4c504c0ff17e5b76dda78937dd4901d4fa695ba17745208ef07'
    records={}
    rows=natural=ties=0
    prev=gpu=None
    files={}
    for name,count,add in [('root',48,1200),('pilot',24,448),('rest',138,2576)]:
        fn=name+'.json'
        batch=json.loads(read(D/fn,hashes[fn]))
        files[fn]=hashes[fn]
        assert batch['mount']==batch['exit_mount']==MOUNT and batch['layers']==224
        identity=(batch['device'],batch['gpu'],batch['name'])
        assert identity[0]==0 and identity[2]=='NVIDIA A100-SXM4-80GB' and (not gpu or gpu==identity)
        gpu=identity
        assert batch['stage']==name and len(batch['records'])==batch['forwards']==count
        old=rows
        for item in batch['records']:
            i,t=order[len(records)]
            k,off,states,trace=jobs[i]
            x=states[t]
            assert (i,t)==(item['id'],item['tag']) and item['state']==stamp(x)
            rank=item['rank']
            assert sorted(a[0] for a in rank)==[n for n,u in enumerate(x[off:]) if u==5]
            assert rank==sorted(rank,key=lambda a:(float.fromhex(a[2]),a[0]))
            for p,b,h,d,e,j,c in rank:
                assert 0<=float.fromhex(h)<=math.log(155132)+0.0001 and re.fullmatch('[0-9a-f]{64}',d)
                assert type(j)==int and 0<=j<155136 and j not in {0,1,2,5,6}
                assert all(math.isfinite(a) and float(np.float32(a))==a for a in (e,c))
                assert b==max([2,j],key=lambda u:((e if u==2 else c),-u))
                rows+=1
                ties+=int(e==c)
            n={'X':40,'D':41,'L':52,'near':51}.get(t)
            if n:
                assert trace[n]['row']==rank[0][3]
                assert [[off+p,b,h] for p,b,h,*_ in rank]==trace[n]['rank']
                natural+=1
            records[i,t]=rank
        assert rows-old==add
        lk=name+'.lock'
        assert json.loads(read(D/lk,hashes[lk]))==dict(stage=name,ref=REF,doc=REF,base=BASE,plan=bind,
             previous=prev,forwards=len(records),rows=rows,files=files)
        prev=hashes[lk]
        print(name,len(records),rows,round(batch['peak']/2**20,2))
    assert rows==4224 and natural==129
    print('natural',natural,'ties',ties)
    return records

if __name__=='__main__':
    replay(panel())
