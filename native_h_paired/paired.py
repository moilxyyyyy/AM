"""Deterministic paired tape, historical evidence and public transfer contract. No ML imports."""
import csv, json, hashlib, random, sys, re
from collections import Counter
from fractions import Fraction
from pathlib import Path
D=Path(__file__).resolve().parent
R=D.parent
OLD=R/'experiment_artifacts/native_h1'
P=R/'experiment_artifacts/native_h_preflight'
A=R/'gmem_research/audits/native_h1/advisor'
OUT=R/'experiment_artifacts/native_h_paired'
PARENT='070e4aee41c74fe9bfad4e6be7c8790af6008a62'
LOCK='94f349fa451ec5c369ed9a82ba0b8e84a7dab14db4b0a308efbc82d99184d2db'
TRACE='d4279121b95883fb34396bec7c4589087ebeab0dc158a7789f7c7bdd4378c0b3'
BASE='ea537fa5819181bb157ac9a773cbeb2547a0d3ce8b1f31f92b0892fe2b6beb94'
INIT='a9227d9a2dd2b9ac80c04c0d7b0bf04a0ceea36543d4d1e82636dfde5e29343e'
FINAL='33c3f53f9ac89f80a94cf2bd72decb810ed79804f1b1b2b5c7c334d78252b3a1'
FULL='4a5b129d739d60053a36df9e47a8c578e0dde59bd9871514935b9a081bd9aebb'
TRAIN_LIMIT=21600
EVAL_LIMIT=28800
EVAL_MAX=36480
POSITIONS=150801920
ARM='PAIRED'
def need(ok,k):
    if not ok:raise ValueError(k)
def pin(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def locked():
    path=D/'sources.json'
    need(pin(path)==LOCK,'INPUT_LOCK')
    files=json.loads(path.read_bytes())
    need(len(files)==118,'SOURCES')
    for name,h in files.items():
        f=R/name
        need(f.resolve()==f and pin(f)==h,'SOURCE '+name)
locked()
for sub in ('native_h0b','native_h1','native_h_repair'):
    sys.path.insert(0,str(R/sub))
import contract as C, materialize as M, score
from contract import dig,wire,sha,hashok,expected_calls,starts,assemble
for sub,m in [('native_h1',C),('native_h_repair',M),('native_h0b',score)]:
    need(Path(m.__file__).resolve().parent==R/sub,'IMPORT')
def lines(path):return list(map(json.loads,path.read_bytes().splitlines()))
def table(path):return list(csv.DictReader(path.read_text().splitlines()))
def load(path):
    need(path.is_dir() and not path.is_symlink() and
         all(p.is_file() and not p.is_symlink() for p in path.iterdir()),'DIR')
    return {p.name:p.read_bytes() for p in path.iterdir()}
def check_init(frozen,initial):
    need(frozen==BASE and initial==INIT,'INITIAL_STATE')
def history(docs,batches):
    old=json.loads((OLD/'run.json').read_bytes())
    C.verify(load(OLD),'73ca2e10b3290a93e2d540d5941ddb2f49fa8593','186e6d625861687acb2ebf8beb2a4f66d5c5cd5b',docs,batches)
    check_init(old['frozen'],old['initial'])
    need(old['adapter']==FINAL and old['settings']==C.GEN,'HISTORY')
    b=lines(OLD/'bindings.jsonl')[57:]
    q=lines(OLD/'queue.jsonl')
    judgments=lines(A/'judgments.jsonl')
    panel=table(R/'native_h0b/panel.csv')
    need(len(q)==len(judgments)==114 and len(panel)==266 and len({x['row_key'] for x in panel})==266,'EVIDENCE')
    keyed={}
    for j,(x,v) in enumerate(zip(q,judgments,strict=True),1):
        need(v['index']==j and x['seq']==v['seq'] and v['key']==x['key'] and
             v['text_sha']==sha(x['text'].encode()),'SEAL')
        need(v['valid']==(not x['capped'] and not x['residual'] and score.parse(x['text']) is not None),'VALID')
        keyed[x['key']]=v
    cases={int(x['seq']):x for x in table(A/'sources.csv') if x['arm']=='INTACT'}
    total=Fraction()
    for i,r in enumerate(b,1):
        v=keyed[r['key']]
        need(r['arm']=='INTACT' and r['model']==FINAL and r['seq']==i and r['uid']==docs[308+i]['uid'],'HISTORY_BIND')
        rows=[x for x in panel if int(x['seq'])==i]
        stat=score.semantic(rows,v['valid'],v['hits'],v['unsafe'])
        need(int(cases[i]['index'])==v['index'] and stat['primary']==Fraction(cases[i]['primary']),'OLD_SCORE')
        total+=stat['primary']
    need(len(b)==len(cases)==57 and total==Fraction(5,2),'BASELINE')
    return b

def tape(old,docs,base):
    rows=table(P/'paired_steps.csv')
    expected=table(P/'paired_coverage.csv')
    out=[];trace=[]
    sources=[Counter() for _ in docs]
    for step,((prior,micros),fixed) in enumerate(zip(base,rows,strict=True),1):
        e,j=divmod(step-1,19)
        if not j:extra=random.Random(3000042+e)
        ids=[i for i,q,b in micros]
        need((int(fixed['epoch']),int(fixed['step']))==(e+1,j+1) and fixed['lines']==' '.join(map(str,ids)),'MEMBERS')
        new=[];counts=Counter()
        for i,q,m in micros:
            x,y=old[i-1],docs[i-1]
            need(y['p']==x['p'] and len(m)==x['p']+x['y']+1,'PREFIX_LENGTH')
            d=y['y']-x['y']
            head=m[:-1] if d>=0 else m[:d-1]
            b=head+bytes(extra.random()<q for _ in range(max(0,d)))+m[-1:]
            need(len(b)==y['p']+y['y']+1 and b[-1]==m[-1] and b[:min(len(m),len(b))-1]==m[:min(len(m),len(b))-1],'PAIR')
            a,h,z=b[:y['p']].count(1),b[y['p']:-1].count(1),b[-1]
            v=dict(prompt=a,answer=h,eos=z,signal=int(h>0),empty=int(a+h+z==0),
                   all_answer=int(h==y['y']),both=int(h>0 and z),exposures=1)
            sources[i-1].update(v)
            counts.update(v)
            counts.update(micros=1,tokens=len(b))
            trace.append([e+1,j+1,i,q.hex(),sha(b)])
            new.append((i,q,b))
        spec=dict(t=step,rate=C.lr(step).hex(),layout=dig(trace[-len(new):]),**counts)
        need(all(counts[k]==int(fixed[k]) for k in counts) and prior['rate']==spec['rate']
             and counts['answer']>0 and 12<=len(new)<=20,'STEP')
        out.append((spec,new))
    for i,(s,v) in enumerate(zip(sources,expected,strict=True)):
        need(all(s[k]==int(v[k]) for k in s) and s['exposures']==12 and s['signal']>=3 and
             [i+1,docs[i]['p'],docs[i]['y']]==[int(v[k]) for k in ('line','p','y')],'COVER')
    need(len(out)==228 and len(trace)==3708 and dig(trace)==TRACE and
         sum(x['tokens'] for x,_ in out)==14433636,'GLOBAL_TAPE')
    return out
def freeze():
    old=C.validate_tree()
    prior=C.schedule(old)
    hist=history(old,prior)
    docs=sum([lines(P/f'lengths{i}.jsonl') for i in range(3)],[])
    src=M.load()
    targets,records=M.build(*src)
    need(sha(M.blob(targets))==FULL and records==(M.D/'targets.csv').read_bytes(),'REPAIR')
    same=0
    for r,x,y in zip(targets,old[:309],docs,strict=True):
        unchanged=M.dig(r['target'])==r['original']
        need(y['uid']==x['uid']==r['uid'] and x['prefix']==y['prefix'] and unchanged==(x==y)
            and all(y[k] for k in ['fits','inline','template_text','template_exact']),'DOCUMENT')
        same+=int(unchanged)
    need(same==36 and sum(expected_calls(640,v['p']) for v in old[309:])==POSITIONS,'PAIR_CONTROL')
    return old,docs,tape(old,docs,prior),targets,hist
def static(ref,doc,hist):
    need(all(re.fullmatch('[0-9a-f]{40}',s) for s in (ref,doc)),'REF')
    return dict(ref=ref,doc=doc,task=pin(D/'TASK.md'),sources=LOCK,history=dig(hist),old_adapter=FINAL,
                frozen=BASE,initial=INIT,full=FULL,noise=TRACE,generator=C.UP,settings=dict(C.GEN),
                versions=json.loads((OLD/'run.json').read_bytes())['versions'],arm=ARM,
                train_count=3708,train_tokens=14433636,status='WAIT_INDEPENDENT_REVIEW')
def verify(data,ref,doc,plan):
    old,docs,batches,targets,hist=plan
    meta=json.loads(data['run.json'])
    steps,req,q=([json.loads(x) for x in data[key+'.jsonl'].splitlines()] for key in ['steps','bindings','queue'])
    need(data==assemble(meta,steps,req,q),'PACKAGE')
    const=static(ref,doc,hist)
    need(set(meta)==set(const)|set('adapter starts ledger queue_sha training_s eval_s eval_count eval_tokens peak_mib'.split())
         and wire({k:meta[k] for k in const})==wire(const),'META')
    need(all(hashok(meta[k]) for k in ['adapter','starts','ledger']) and meta['adapter'] not in (BASE,INIT,FINAL)
         and meta['queue_sha']==sha(data['queue.jsonl']),'HASH')
    need(all(type(meta[k])==int for k in ('training_s','eval_s','eval_count','eval_tokens','peak_mib'))
         and 0<meta['peak_mib']<=100000 and 0<=meta['training_s']<TRAIN_LIMIT and 0<=meta['eval_s']<EVAL_LIMIT,'LIMIT')
    need(len(steps)==228 and len(req)==len(q)==57,'LENGTH')
    for r,(spec,_) in zip(steps,batches):
        need(set(r)==set(spec)|{'loss_e6','norm_e6','checkpoint'} and wire({k:r[k] for k in spec})==wire(spec),'SPEC')
        need(all(type(r[k])==int and r[k]>=0 for k in ['loss_e6','norm_e6']),'NUMERIC')
        h=r['checkpoint']
        need(hashok(h) and h not in (INIT,BASE,FINAL) if r['t']==1 or r['t']%19==0 else h is None,'SNAPSHOT')
    need(steps[-1]['checkpoint']==meta['adapter'],'FINAL')
    idx={}
    for a in q:
        need(set(a)==set('key seq text capped residual'.split()) and hashok(a['key']) and type(a['text'])==str and
             type(a['seq'])==int and type(a['capped'])==type(a['residual'])==bool,'QUEUE')
        idx[a['key']]=a
    need(len(idx)==57 and not set(idx)&{r['key'] for r in hist},'KEYS')
    ns=pos=0
    for i,(r,h) in enumerate(zip(req,hist,strict=True),1):
        need(set(r)==set(h)|{'control'} and r['arm']==ARM and type(r['seq'])==int and r['seq']==i and
             r['control']==dig(h) and r['uid']==h['uid'] and r['prefix']==h['prefix'] and r['model']==meta['adapter'],'BIND')
        need(r['key'] in idx and hashok(r['ids']) and hashok(r['raw_text']),'KEY')
        a=idx.pop(r['key'])
        need(a['seq']==i and dig(a)==r['queue_digest'],'CONTENT')
        n=r['calls']
        need(type(r['tokens'])==int and expected_calls(n,old[i+308]['p'])==r['tokens'],'POSITIONS')
        need(type(r['eos'])==bool and a['capped']!=r['eos'] and (n==640 or r['eos']),'STOP')
        ns+=n;pos+=r['tokens']
    need(not idx and ns==meta['eval_count']<=EVAL_MAX and pos==meta['eval_tokens']<=POSITIONS,'COUNTS')
    need(meta['starts']==starts(batches,req),'STARTS')
    return ns
