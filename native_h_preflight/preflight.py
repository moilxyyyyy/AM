"""Offline CPU only. Invoke with python -I -B. No training backend."""
import os,sys,tempfile,json,platform,re,csv
from pathlib import Path
os.environ.update(CUDA_VISIBLE_DEVICES='',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',
    TOKENIZERS_PARALLELISM='false',USE_TORCH='0',USE_TF='0',USE_FLAX='0',HF_HUB_DISABLE_TELEMETRY='1')
D=Path(__file__).resolve().parent
R=D.parent
sys.path.insert(0,str(D))
import layout as L
from layout import need,wire,digest,sha

def sources():
    data=(D/'sources.json').read_bytes()
    need(sha(data)=='9cbb5310dc1242ed0ced710f1d8f1e30530101eea41c484cb1cf2218cab40706','LOCK')
    for name,h in json.loads(data).items():
        path=R/name
        need(path.resolve()==path and sha(path.read_bytes())==h,name)
    for root in ['native_h0','native_h_repair','native_h1']:
        sys.path.insert(0,str(R/root))
    import contract as C, materialize as M,field as F
    for k in ['contract','materialize','field','audit','packing','panel','local','loss']:
        need(Path(sys.modules[k].__file__).resolve().relative_to(R).as_posix() in json.loads(data),'IMPORT')
    d=M.load()
    targets,tbl=M.build(*d)
    need(tbl==(M.D/'targets.csv').read_bytes() and sha(M.blob(targets))==
         (M.D/'full.sha256').read_text().strip()=='4a5b129d739d60053a36df9e47a8c578e0dde59bd9871514935b9a081bd9aebb','FULL')
    f,t,q,_,_=d
    orig={r['uid']:r for r in t}
    qual={r['uid']:r for r in q}
    a=json.loads((R/'native_h0/inputs.json').read_bytes())
    meta={k:(R/a[k][0]).read_text(encoding='utf8') for k in ['fp','common','full']}
    meta['fp']=json.loads(meta['fp'])
    old=[json.loads(x) for x in (R/'experiment_artifacts/native_h0/lengths.jsonl').read_bytes().splitlines()][:309]
    rows=[]
    for i,(v,r,b) in enumerate(zip(f,targets,old),1):
        u=r['uid']
        ev=qual[u]
        need(u==v['uid']==b['uid'] and b['part']=='fit' and b['fits'] and b['template_exact'],'BIND')
        x=dict(O=v['old_items'])
        for k,tag in [('H','old_dialogue'),('N','new_dialogue')]:
            x[k]=[[z['role'],z['text']] for z in v[tag]]
        for k in x:need(F.dig(x[k])==ev[k+'_sha256'],'VISIBLE')
        x['D']=[]
        m=dict(uid=u,x=x,cap=ev['L_max_illada'])
        rows.append((dict(**m,y=orig[u]['target']),dict(**m,y=r['target'])))
    need(len(rows)==309 and sum(x['y']==y['y'] for x,y in rows)==36,'COHORT')
    base=C.schedule(old)
    trained=list(map(json.loads,(R/'experiment_artifacts/native_h1/steps.jsonl').read_bytes().splitlines()))
    need(len(trained)==len(base)==228 and all(all(r[k]==v for k,v in spec.items()) for r,(spec,_) in zip(trained,base)),'TRAINED')
    return rows,old,base,meta

def material(tok,d,r):
    import field,contract
    rec,ids=field.material(r,d,tok)
    rec['part']='fit'
    contract.verify_ids(rec,ids)
    need(all(type(t)==int and 0<=t<len(tok) for t in ids),'ID_RANGE')
    need(tok.eos_token_id==2 and tok.eos_token and tok.encode(tok.eos_token,add_special_tokens=False)==[2],'EOS')
    p=rec['p']
    need(json.loads(tok.decode(ids[p:-1],skip_special_tokens=False,clean_up_tokenization_spaces=False))==r['y'],'TARGET_TEXT')
    need(tok.decode(ids[p:],skip_special_tokens=False,clean_up_tokenization_spaces=False)==
         tok.decode(ids[p:-1],skip_special_tokens=False,clean_up_tokenization_spaces=False)+tok.eos_token,'EOS_TEXT')
    return rec,ids
def pair(tok,d,rows,old):
    for (a,b),ref in zip(rows,old,strict=True):
        try:
            x,m=material(tok,d,a)
            need(x==ref,'REFERENCE')
            y,n=material(tok,d,b)
            need(x['p']==y['p'] and m[:x['p']]==n[:y['p']],'PREFIX_CHANGED')
            need((m==n)==(a['y']==b['y']),'PAIR')
        except Exception as err:
            err.add_note('failed uid='+a['uid'])
            raise
        yield y

def validate(rows,old,new):
    need(len(new)==len(rows)==len(old)==309,'COUNT')
    for i,((a,b),x,r) in enumerate(zip(rows,old,new),1):
        need(set(r)==set(x) and r['part']=='fit' and r['uid']==x['uid']==b['uid'],'IDENTITY')
        need(type(r['p'])==type(r['y'])==int and r['p']==x['p'] and 0<r['y']<=100000,'LENGTH')
        need(all(type(r[k])==bool for k in ('fits','template_text','template_exact','inline')),'FLAGS')
        need(all(type(r[k])==str and re.fullmatch('[0-9a-f]{64}',r[k]) for k in ('prefix','target','seq')),'HASH')
        need(r['prefix']==x['prefix'],'PREFIX')
        fits=r['p']+640<=min(8192,b['cap']) and r['y']+1<=640
        need(r['fits']==fits,'FITS')
        if a['y']==b['y']:need(r==x,'CONTROL')
        else:need(x['target']!=r['target'] and x['seq']!=r['seq'],'CHANGED')
def findings(rows,new):
    bad={}
    for i,((_,b),x) in enumerate(zip(rows,new),1):
        def flag(key,p):
            if p:bad.setdefault(key,[]).append(i)
        flag('TEMPLATE',not all(x[k] for k in ['template_exact','template_text','inline']))
        flag('ANSWER',x['y']+1>640)
        flag('CAP',x['p']+640>min(8192,b['cap']) or x['p']+x['y']+1>8192)
    return bad
def report(rows,old,base,new):
    validate(rows,old,new)
    bad=findings(rows,new)
    stats={}
    files={}
    # A template or capacity conflict stops the schedule, never silently truncates.
    if not bad:
        stats,files=L.compare(old,new,base)
        for k in ('steps.csv','coverage.csv'):
            need(files.pop('old_'+k)==(R/'native_h0b'/k).read_bytes(),'0B_'+k)
        for mode,v in stats.items():
            if v['updates']!=228:bad[mode+'_UPDATES']=v['updates']
            if v['weak']:bad[mode+'_SIGNAL']=v['weak']
            if v['no_answer_steps']:bad[mode+'_BLANK']=v['no_answer_steps']
    delta=[b['y']-a['y'] for a,b in zip(old,new)]
    info=dict(n=309,old_answer=sum(x['y'] for x in old),new_answer=sum(x['y'] for x in new),
        prompt=sum(x['p'] for x in old),delta=L.stats(delta),shorter=sum(v<0 for v in delta),
        equal=sum(v==0 for v in delta),longer=sum(v>0 for v in delta),exact_controls=36,
        answer_eos_max=1+max(x['y'] for x in new),template_counts={k:sum(r[k] for r in new)
        for k in ('fits','inline','template_exact','template_text')},issues=bad,
        state='HOLD' if bad else 'WAIT_INDEPENDENT_REVIEW',schedules=stats)
    files['comparison.json']=wire(info)+b'\n'
    return files
def package(d):
    need('MANIFEST.sha256' not in d,'NEST')
    manifest=''.join(sha(v)+'  '+k+'\n' for k,v in sorted(d.items()))
    return dict(d,**{'MANIFEST.sha256':manifest.encode()})
def meta(ref,doc,versions):
    need(all(re.fullmatch('[0-9a-f]{40}',x) for x in [ref,doc]),'REF')
    need(type(versions)==list and len(versions)==4 and all(type(v)==str and re.fullmatch('[0-9.]{1,25}',v) for v in versions)
        and versions[0].startswith(('3.11.','3.12.')) and versions[1:3]==['4.57.0','0.22.2'],'VERSIONS')
    return dict(ref=ref,doc=doc,task=sha((D/'TASK.md').read_bytes()),versions=versions,
                lock=sha((D/'sources.json').read_bytes()),forwards=0,fit_pairs=309,dev=0)
def records(new,env):
    out={'runtime.json':wire(env)+b'\n'}
    for i in range(3):out['lengths%d.jsonl'%i]=b''.join(wire(x)+b'\n' for x in new[103*i:103*(i+1)])
    return out
def parse(data,ref,doc,rows,old):
    need(package({k:v for k,v in data.items() if k!='MANIFEST.sha256'})==data,'MANIFEST')
    env=meta(ref,doc,json.loads(data['runtime.json'])['versions'])
    new=[json.loads(l) for i in range(3) for l in data['lengths%d.jsonl'%i].splitlines()]
    validate(rows,old,new)
    blobs=records(new,env)
    need(all(data[k]==v for k,v in blobs.items()),'CANONICAL')
    return new,blobs
def verify(data,ref,doc,inputs):
    rows,old,base,d=inputs
    new,blobs=parse(data,ref,doc,rows,old)
    need(data==package({**blobs,**report(rows,old,base,new)}),'REPLAY')
def read_dir(out):
    allowed={'MANIFEST.sha256','runtime.json','comparison.json'}|{'lengths%d.jsonl'%i for i in range(3)}
    allowed|={s+'_'+f+'.csv' for s in ('dynamic','fixed','paired') for f in ('steps','coverage')}
    need(out.is_dir() and not out.is_symlink() and all(p.name in allowed and p.is_file() and
         not p.is_symlink() and p.stat().st_size<=100000 for p in out.iterdir()),'FILES')
    return {p.name:p.read_bytes() for p in out.iterdir()}
def field_run(inputs,out,ref,doc,tokdir):
    import field,transformers,tokenizers,numpy
    rows,old,base,d=inputs
    env=meta(ref,doc,[platform.python_version(),transformers.__version__,tokenizers.__version__,numpy.__version__])
    need(not out.exists() and not out.is_symlink(),'EXISTS')
    need(not any(k in sys.modules for k in ['torch','tensorflow','jax']),'BACKEND')
    with tempfile.TemporaryDirectory() as tmp:
        tok=field.native(tokdir,Path(tmp),d)
        new=list(pair(tok,d,rows,old))
    need(not any(k in sys.modules for k in ['torch','tensorflow','jax']),'BACKEND')
    data=package({**records(new,env),**report(rows,old,base,new)})
    out.mkdir(parents=True,exist_ok=False)
    for name,b in data.items():
        with (out/name).open('xb') as f:f.write(b)
    need(data==read_dir(out),'WRITE')
    return data
if __name__=='__main__':
    os.umask(0o077)
    mode,path,ref,doc,*extra=sys.argv[1:]
    need((mode=='run' and len(extra)==1) or (mode=='verify' and not extra),'ARGS')
    inputs=sources()
    out=Path(path)
    if mode=='run':
        data=field_run(inputs,out,ref,doc,Path(extra[0]))
    else:
        data=read_dir(out)
        verify(data,ref,doc,inputs)
    print(json.loads(data['comparison.json'])['state'],'MANIFEST',sha(data['MANIFEST.sha256']),'forwards=0')
