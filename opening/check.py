"""Independent state construction and record checks. No model or producer imports."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import json
import math
import re
import numpy as np
from panel import (BASE, SOURCE, COUNTS, MOUNT, WIDTH, BAN, STAGES, inputs, need,
                   digest, sha, stamp, encode)

BIND = '65f5d8d2853fb4c504c0ff17e5b76dda78937dd4901d4fa695ba17745208ef07'
LIMIT = (48,72,210)
PRIVATE = (1200,1648,4224)
HEX = r'[a-f0-9]{64}'


def reference(rows):
    roots, forks = [], []
    for r in rows:
        off = len(r['prefix'])
        trace = r['trace']
        seq = r['picks']
        def restore(n):
            committed = [(q-off,w) for s in trace[:n-1] for q,w in s['commits']]
            v = dict(committed)
            y = [v.get(q,5) for q in range(96)]
            need(len(v)==len(committed) and stamp(r['prefix']+y)==trace[n-1]['x_sha256'], 'REPLAY')
            return y
        x = restore(40)
        roots.append((r,'X',x,40))
        if x[0]!=5 or len(set(seq))!=1 or seq[0] in {2,7257} or trace[39]['rank'][0][1]!=2:
            continue
        need(all(next(w for q,w,h in trace[t]['rank'] if q==off)==seq[0] for t in (37,38,39)), 'STABILITY')
        d, late, near = map(restore, (41,52,51))
        need(x==[5]*25+[2]*71 and d==[5]*24+[2]*72 and late==[5]*13+[2]*83
             and near==[5]*14+[2]*82, 'BOUNDARY')
        forks.extend([(r,'D',d,41),(r,'F',[seq[0]]+x[1:],None),
                      (r,'FD',[seq[0]]+d[1:],None),(r,'L',late,52),
                      (r,'near',near,51),(r,'far',late[:24]+[5]+late[25:],None)])
    full = roots+forks
    need(stamp([[r['id'],tag,stamp(r['prefix']+slot)] for r,tag,slot,_ in full])==BIND, 'BIND')
    need([sum(r['seq']==s and t=='D' for r,t,_,_ in full) for s in SOURCE]==COUNTS, 'PANEL')
    return full


def private_row(raw, item):
    q,top,h,key,e,j,b=item
    need(len(raw)==4*WIDTH and sha(raw)==key,'PRIVATE_SHA')
    z = np.frombuffer(raw, dtype='<f4').astype(np.float64)
    need(np.isfinite(z).all() and z[2]==e,'EOS_SCORE')
    z[[0,1,5,6]]=-np.inf
    need(int(z.argmax())==top,'ARGMAX')
    d = z[np.isfinite(z)]-z.max()
    with np.errstate(under='ignore'):
        p = np.exp(d)
    total = p.sum()
    ent = math.log(total)-float(np.sum(d*p))/total
    need(abs(ent-float.fromhex(h))<1e-4,'ENTROPY')
    z[2]=-np.inf
    need(int(z.argmax())==j and z[j]==b,'BEST_OTHER')


def record(obj, spec, private=None):
    r,tag,slot,t = spec
    need(set(obj)=={'id','tag','state','rank'} and (obj['id'],obj['tag'])==(r['id'],tag), 'PAIR')
    need(obj['state']==stamp(r['prefix']+slot), 'STATE')
    rank = obj['rank']
    need(type(rank)==list and sorted(v[0] for v in rank)==[p for p,w in enumerate(slot) if w==5], 'FREE')
    keys = []
    for q,top,h,key,e,j,b in rank:
        ent = float.fromhex(h)
        need(type(q)==type(j)==type(top)==int and 0<=j<WIDTH and j not in BAN|{2}
             and re.fullmatch(HEX,key) and 0<=ent<=12 and h==ent.hex(), 'ROW')
        need(all(type(v)==float and math.isfinite(v) and abs(v)<=3.403e38 and float(np.float32(v))==v
                 for v in (e,b)), 'SCORE')
        need(top==(2 if e>b or (e==b and j>2) else j),'WINNER')
        keys.append((ent,q))
    need(keys==sorted(keys),'ORDER')
    if t:
        old=r['trace'][t-1]
        need(obj['state']==old['x_sha256'] and rank[0][3]==old['row'] and
             [[q+len(r['prefix']),w,h] for q,w,h,*_ in rank]==old['rank'], 'HISTORY')
    if private is not None:
        with (private/(r['id']+'-'+tag+'.f32')).open('rb') as f:
            for row in rank:
                private_row(f.read(WIDTH*4),row)
            need(not f.read(1),'SURPLUS')


def manifest(folder,names):
    return ''.join(digest(folder/p)+'  '+p+'\n' for p in sorted(names)).encode()


def lock(folder,k,ref,doc):
    stage=STAGES[k]
    return dict(stage=stage,ref=ref,doc=doc,base=BASE,plan=BIND,
                previous=digest(folder/(STAGES[k-1]+'.lock')) if k else None,
                forwards=LIMIT[k],rows=PRIVATE[k],files={s+'.json':digest(folder/(s+'.json')) for s in STAGES[:k+1]})


def verify(folder, ref, doc, specs, k=2, private=None, final=True):
    need(all(re.fullmatch('[0-9a-f]{40}',s) for s in (ref,doc)) and ref!=BASE, 'REF')
    names=[s+ext for s in STAGES[:k+1] for ext in ('.lock','.json')]
    allowed=set(names)|({'MANIFEST.sha256'} if final else set())
    need(not folder.is_symlink() and {p.name for p in folder.iterdir()}==allowed and
         all(not p.is_symlink() and p.is_file() for p in folder.iterdir()),'SCOPE')
    if final:
        need(k==2 and (folder/'MANIFEST.sha256').read_bytes()==manifest(folder,names),'MANIFEST')
    if private is not None:
        need(not private.is_symlink() and {p.name for p in private.iterdir()}==
             {r['id']+'-'+t+'.f32' for r,t,_,_ in specs[:LIMIT[k]]} and
             all(not p.is_symlink() and p.is_file() for p in private.iterdir()), 'PRIVATE_SET')
    start=0
    previous=None
    result=[]
    for n,stage in enumerate(STAGES[:k+1]):
        need((folder/(stage+'.lock')).read_bytes()==encode(lock(folder,n,ref,doc))+b'\n','LOCK')
        raw=(folder/(stage+'.json')).read_bytes()
        v=json.loads(raw)
        need(raw==encode(v)+b'\n' and set(v)==set('stage gpu device name mount exit_mount layers peak forwards records'.split()),'FORMAT')
        need(v['stage']==stage and type(v['forwards'])==int and v['forwards']==LIMIT[n]-start==len(v['records']),'COUNT')
        need(v['mount']==v['exit_mount']==MOUNT and v['layers']==224,'MOUNT')
        gpu=(v['gpu'],v['device'],v['name'])
        need(re.fullmatch(HEX,gpu[0]) and type(gpu[1])==int and gpu[1]>=0 and
             re.fullmatch(r'NVIDIA A100[A-Za-z0-9. -]*',gpu[2]) and type(v['peak'])==int and
             v['peak']>0 and (not previous or gpu==previous),'DEVICE')
        previous=gpu
        for rec,spec in zip(v['records'],specs[start:LIMIT[n]],strict=True):
            record(rec,spec,private)
            result.append(rec)
        start=LIMIT[n]
    need(sum(len(o['rank']) for o in result)==PRIVATE[k],'ROW_COUNT')
    return result


if __name__=='__main__':
    need(len(sys.argv)==4 and not sys.flags.optimize,'ARGS')
    data=verify(Path(sys.argv[1]),sys.argv[2],sys.argv[3],reference(inputs()[0]))
    print('PUBLIC requests=48 triggered=27 sources=10 states=',len(data),'rows=4224')
