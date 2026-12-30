"""Rebuild by arm, with an independent explicit start rule. No producer imports."""
import sys, re, json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from source import (load,first,need,stamp,digest,encode,visible,BASE,FROZEN,STAGES,
                    CAP,ROWS,MOUNT,ROOT,HERE)


def replay(r,obj,decode=None,private=None):
    i=r['id']
    need(set(obj)=={'id','paths','fresh','E','T'} and obj['id']==i,'PAIR')
    c=r['cache']
    k=r['key']
    arms=[] if k['trigger']=='0' else (['E','T'] if k['T41_same']=='1' else ['E'])
    need(type(obj['paths'])==dict and list(obj['paths'])==arms and type(obj['fresh'])==list,'ARMS')
    bytag={v['tag']:v for v in obj['fresh']}
    need(len(bytag)==len(obj['fresh']),'DUPLICATE')
    required=[]
    snapshots={}
    if arms:
        f=int(k['f'])
        need((next(w for q,w,*_ in c['D'][1] if q==0)==f)==('T' in arms),'FALLBACK')
    for arm in ('E','T'):
        if arm not in arms:
            need(encode(obj[arm])==encode(r['N']),'ALIAS')
            continue
        track=obj['paths'][arm]
        need(len(track)==25,'ROUNDS')
        y=[5]*25+[2]*71
        for t,step in enumerate(track,40):
            if t==40:
                tag='X'
                q,w=(0,f) if arm=='E' else (24,2)
            elif t==41:
                tag='F' if arm=='E' else 'D'
                q,w=c[tag][1][0][:2] if arm=='E' else (0,f)
            elif t==42 and y==c['FD'][0]:
                tag='FD'
                q,w=c[tag][1][0][:2]
            else:
                need(t>=42 and y[0]==f and y.count(5)==65-t and
                     all(slot!=y for slot,_ in c.values()),'CACHE')
                if t in snapshots and snapshots[t][0]==y:
                    tag=snapshots[t][1]
                else:
                    tag=arm+str(t)
                    need(tag in bytag,'MISSING')
                    first.record(bytag[tag],(r,tag,y,None),private)
                    required.append((t,tag))
                    snapshots[t]=(y.copy(),tag)
                q,w=bytag[tag]['rank'][0][:2]
            if tag in c:
                need(c[tag][0]==y,'PRIOR')
            need(encode(step)==encode([tag,q,w]) and y[q]==5,'STEP')
            y[q]=w
            if t==41 and arm=='E':
                need((y==c['FD'][0] and 'T' in arms)==bool(int(k['merge42'])),'MERGE42')
        tokens,text=obj[arm]
        need(encode(y)==encode(tokens) and 5 not in y and type(text)==str,'TERMINAL')
        if decode:
            need(decode(visible(y))==text,'DECODE')
    need([name for _,name in sorted(required)]==list(bytag),'UNUSED')
    return sum(len(item['rank']) for item in obj['fresh'])


def manifest(d):
    return ''.join(digest(d/k)+'  '+k+'\n' for k in sorted(s+e for s in STAGES for e in ('.json','.lock'))).encode()


def lock(d,k,ref,doc,items):
    return dict(stage=STAGES[k],base=BASE,ref=ref,doc=doc,prior=FROZEN,
        previous=digest(d/'pilot.lock') if k else None,
        files={s+'.json':digest(d/(s+'.json')) for s in STAGES[:k+1]},
        ids=[r['id'] for r in items],forwards=sum(len(r['fresh']) for r in items),
        rows=sum(len(m['rank']) for r in items for m in r['fresh']))


def verify(d,ref,doc,rows,k=1,decode=None,private=None,final=True):
    need(all(re.fullmatch('[a-f0-9]{40}',v) and v!=BASE for v in (ref,doc)),'SHA')
    expected={s+ext for s in STAGES[:k+1] for ext in ('.json','.lock')}
    if final:expected.add('MANIFEST.sha256')
    need(not d.is_symlink() and {p.name for p in d.iterdir()}==expected and
         all(not p.is_symlink() and p.is_file() for p in d.iterdir()),'SCOPE')
    if final:need(k==1 and (d/'MANIFEST.sha256').read_bytes()==manifest(d),'MANIFEST')
    items=[]
    gpu=None
    files=set()
    total=0
    texts={}
    for j,s in enumerate(STAGES[:k+1]):
        raw=(d/(s+'.json')).read_bytes()
        b=json.loads(raw)
        need(encode(b)+b'\n'==raw and set(b)==set('stage device gpu name mount exit_mount peak layers forwards records'.split()),'FORMAT')
        need(b['stage']==s and b['mount']==b['exit_mount']==MOUNT and b['layers']==224,'MOUNT')
        ident=(b['device'],b['gpu'],b['name'])
        need(type(ident[0])==int and ident[0]>=0 and re.fullmatch('[a-f0-9]{64}',ident[1]) and
             re.fullmatch(r'NVIDIA A100[A-Za-z0-9. -]*',ident[2]) and (gpu is None or gpu==ident)
             and type(b['peak'])==int and b['peak']>0,'DEVICE')
        gpu=ident
        need(len(b['records'])==(4,44)[j] and type(b['forwards'])==int and
             sum(len(r['fresh']) for r in b['records'])==b['forwards'],'COUNT')
        for obj in b['records']:
            r=rows[len(items)]
            total+=replay(r,obj,decode,private)
            for tokens,text in [r['N'],obj['E'],obj['T']]:
                prefix=tuple(visible(tokens))
                need(texts.setdefault(prefix,text)==text,'TEXT')
                if decode:need(decode(list(prefix))==text,'DECODE')
            for item in obj['fresh']:
                files.add(item['id']+'-'+item['tag']+'.f32')
            items.append(obj)
        expected_lock=lock(d,j,ref,doc,items)
        counts={a:sum(m['tag'].startswith(a) for r in items for m in r['fresh']) for a in 'ET'}
        need(counts['E']==(89,598)[j] and counts['T']<=(22,66)[j] and
             expected_lock['forwards']==len(files)<=CAP[j] and total<=ROWS[j],'CAP')
        need((d/(s+'.lock')).read_bytes()==encode(expected_lock)+b'\n','LOCK')
    if private is not None:
        need(not private.is_symlink() and {p.name for p in private.iterdir()}==files and
             all(p.is_file() and not p.is_symlink() for p in private.iterdir()),'PRIVATE_SET')
    return items


if __name__=='__main__':
    need(len(sys.argv)==4 and not sys.flags.optimize,'ARGS')
    items=verify(Path(sys.argv[1]),sys.argv[2],sys.argv[3],load()[0])
    print('PUBLIC requests',len(items),'forwards',sum(len(r['fresh']) for r in items))
