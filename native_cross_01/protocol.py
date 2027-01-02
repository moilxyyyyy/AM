"""Closed evidence schema. No accelerator or ML imports."""
import sys,json,re,importlib.util,hashlib
from pathlib import Path
D=Path(__file__).resolve().parent
R=D.parent
ART=R/'experiment_artifacts'
SITE=ART/'native_cross_00/report.json'
OUT=ART/'native_cross_01'
sys.path[:0]=[str(R/'native_h1'),str(R/'gmem_research/src')]
import contract as C
from contract import need,dig,wire,sha,filehash,jl,hashok
CELLS=('FIX-V','FIX-F','INTACT-F')
LIMITS={'FIX-V':(36480,150801920,28800),'FIX-F':(3648,16189184,10800),'INTACT-F':(3648,16189184,10800)}
FILES={'requests.jsonl','queue.jsonl','run.json','MANIFEST.sha256'}
def rows(p):return list(map(json.loads,p.read_text().splitlines()))
def history():
    path=R/'native_cross_review/audit.py'
    need(filehash(path)=='b8fdd1371af0e94dc9599862549310e42524165d980fda4b36c7f90e76587387','REVIEW')
    spec=importlib.util.spec_from_file_location('review00',path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.audit()
    need(C.__file__==str(R/'native_h1/contract.py'),'CONTRACT')
    site=json.loads(SITE.read_bytes())
    run=json.loads((ART/'native_h1/run.json').read_bytes())
    old=[x for x in rows(ART/'native_h1/bindings.jsonl') if x['arm']=='INTACT']
    docs=C.validate_tree()
    need(len(old)==57 and sum(x['calls'] for x in old)==5696 and sum(x['tokens'] for x in old)==22268224,'OLD')
    for i,(x,d) in enumerate(zip(old,docs[309:],strict=True),1):
        need((x['seq'],x['uid'],x['prefix'],x['model'])==(i,d['uid'],d['prefix'],site['intact_state']),'OLD_BIND')
    return site,run['frozen'],old,docs

def target(site,cell):
    need(cell in CELLS,'NO_REGEN')
    return site['fix_common' if cell.startswith('FIX-') else 'intact_state']

def width(cell,p,j):
    need(cell in CELLS and 0<p<=7552 and 1<=j<=(640 if cell.endswith('-V') else 64),'CALL')
    return p+(32*((j-1)//32+1) if cell.endswith('-V') else 640)

def step(cell,i,p,j,n,pos):
    w=width(cell,p,j)
    cap,places,_=LIMITS[cell]
    need(1<=i<=57 and 0<=n<cap and 0<=pos<=places-w,'BUDGET')
    return [cell,i,j,w,n+1,pos+w]

def rebuild(hist,ref,doc,records,queue,stats):
    site,base,old,docs=hist
    need(re.fullmatch('[0-9a-f]{40}',ref) and re.fullmatch('[0-9a-f]{40}',doc),'REF')
    need(len(records)==len(queue)==171 and len(stats)==3,'COUNT')
    lookup={q['key']:q for q in queue}
    need(len(lookup)==171 and set(lookup)=={r['key'] for r in records}
         and not set(lookup).intersection(x['key'] for x in old),'KEY')
    ledger=hashlib.sha256()
    totals=[]
    for k,cell in enumerate(CELLS):
        n=pos=0
        v=cell.endswith('-V')
        for i,d in enumerate(docs[309:],1):
            r=records[k*57+i-1]
            key=r['key']
            q=lookup[key]
            need(set(q)=={'seq','text','residual','key','capped'} and type(q['seq'])==int and q['seq']==i
                 and type(q['text'])==str and type(q['capped'])==type(q['residual'])==bool,'QUEUE')
            t=r['calls']
            span=t if v else 640
            need(type(t)==int and (v or t==64),'ROUNDS')
            cost=C.expected_calls(t,d['p']) if v else 64*(d['p']+640)
            eos=r['first_eos']
            need(type(eos)==int and (0<=eos<span or eos==-1 and span==640)
                 and q['capped']==(eos<0) and (eos!=0 or not q['text'] and not q['residual'])
                 and (eos<0 or not v or eos>=t-32) and (v or not q['residual']),'STOP')
            need(all(hashok(r[f]) for f in ('ids','raw_text','key')),'DIGEST')
            expected=dict(cell=cell,seq=i,uid=d['uid'],prefix=d['prefix'],p=d['p'],prior=dig(old[i-1]),
                model=target(site,cell),key=key,calls=t,tokens=cost,first_eos=eos,
                ids=r['ids'],raw_text=r['raw_text'],queue_digest=dig(q))
            need(wire(r)==wire(expected),'REQUEST')
            for j in range(1,t+1):
                event=step(cell,i,d['p'],j,n,pos)
                ledger.update((wire(event)+'\n').encode())
                n,pos=event[-2:]
        s=stats[k]
        need(type(s['ms'])==type(s['peak'])==int and 0<s['ms']<LIMITS[cell][2]*1000
             and 0<s['peak']<=82*2**30,'TIME_MEMORY')
        a=target(site,cell)
        totals.append(dict(cell=cell,before=a,after=a,base=base,active=224,calls=n,positions=pos,ms=s['ms'],peak=s['peak']))
    need(wire(totals)==wire(stats),'MOUNT_COUNTS')
    meta=dict(ref=ref,doc=doc,task=filehash(D/'TASK.md'),code=filehash(D/'CODE.sha256'),
         report=filehash(SITE),versions=site['versions'],generator=C.UP,V=C.GEN,
         F=dict(width=640,rounds=64,mask=5,eos=2,policy='same-position/FP32-entropy/ban-special-except-EOS'),
         prior=dig(old),binding=site['binding'],cells=totals,ledger=ledger.hexdigest(),
         requests=171,calls=sum(s['calls'] for s in totals),positions=sum(s['positions'] for s in totals),
         training=False,status='WAIT_INDEPENDENT_REVIEW')
    return C.package({'run.json':wire(meta)+'\n','queue.jsonl':jl(queue),'requests.jsonl':jl(records)})

def verify(path,ref,doc,hist):
    need(path.is_dir() and not path.is_symlink() and {p.name for p in path.iterdir()}==FILES
         and all(p.is_file() and not p.is_symlink() for p in path.iterdir()),'SCOPE')
    meta=json.loads((path/'run.json').read_bytes())
    exp=rebuild(hist,ref,doc,rows(path/'requests.jsonl'),rows(path/'queue.jsonl'),meta['cells'])
    for k,b in exp.items():need((path/k).read_bytes()==b,'BYTES '+k)
    print('PUBLIC_OK',meta['calls'],meta['positions'],sha(exp['MANIFEST.sha256']))
