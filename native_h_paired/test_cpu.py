"""No inference. All private/public examples in this file are synthetic."""
import math,contextlib,io,copy,tempfile,inspect,subprocess,runpy,sys,os
from pathlib import Path
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runner as F, after_seal
from paired import *
REF='a'*40
DOC='b'*40
rejected=[]
def reject(name,expected,fn):
    try:fn()
    except ValueError as exc:
        need(str(exc)==expected,'unexpected '+name+': '+str(exc))
        rejected.append(name)
        return
    raise AssertionError(name)
def fixture(plan):
    old,docs,batches,targets,hist=plan
    meta=static(REF,DOC,hist)
    steps=[dict(s,loss_e6=10,norm_e6=13,checkpoint=dig(['mock',s['t']]) if s['t']==1 or s['t']%19==0 else None) for s,_ in batches]
    req=[];queue=[];private=[]
    for i,h in enumerate(hist,1):
        capped=i==57
        n=640 if capped else 32
        ids=[7]*n if capped else [7]*(n-1)+[2]
        raw='[]' if capped else '[]<EOS>'
        a=dict(key=dig(['pair',i]),seq=i,text='[]',capped=capped,residual=False)
        r=dict(key=a['key'],seq=i,control=dig(h),arm=ARM,prefix=h['prefix'],uid=h['uid'],calls=n,
            tokens=expected_calls(n,old[308+i]['p']),model=steps[-1]['checkpoint'],queue_digest=dig(a),
            ids=dig(ids),raw_text=dig(raw),eos=not capped)
        req.append(r);queue.append(a);private.append([r,a,ids,raw])
    queue.reverse()
    meta.update(adapter=steps[-1]['checkpoint'],training_s=30,eval_s=50,peak_mib=12500,eval_count=sum(x['calls'] for x in req),
                eval_tokens=sum(x['tokens'] for x in req),starts=starts(batches,req),
                ledger=sha(C.jl(private).encode()),queue_sha=sha(C.jl(queue).encode()))
    return (meta,steps,req,queue),private
def history_oracle(plan):
    old,docs,batches,targets,hist=plan
    # Compare the complete training function to the pinned historical one.
    insertion='    check_init(frozen_digest,initial)\n'
    actual=inspect.getsource(F.train)
    need(actual.count(insertion)==1 and actual.replace(insertion,'')==inspect.getsource(F.H.train)
         and actual.index(insertion)<actual.index('meter.call('),'LOOP')
    sys.path.insert(0,str(P.parent.parent/'native_h_preflight'))
    import layout
    for e in range(12):
        seq=[b for s,b in batches[e*19:e*19+19]]
        ids=[[i-1 for i,_,_ in ms] for ms in seq]
        tape={i-1:(p,m) for ms in seq for i,p,m in ms}
        layout.oracle(e,ids,docs,old,tape,'paired')
    first=batches[0][0]
    need(first['tokens']==65536 and first['micros']==16 and first['answer']==956,'FIRST')
    need(max((v['p']+v['y']+1,i) for i,v in enumerate(docs,1))==(7600,176)
         and next(s['t'] for s,m in batches if 176 in [x[0] for x in m])==14,'LONGEST')
    # Frozen CPU finite-difference, AdamW and upstream wrapper checks.
    tests=runpy.run_path(str(R/'native_h1/test_cpu.py'))
    tests['oracle']()
    tests['bridge']()
    sys.path.insert(0,str(R/'native_h0'))
    import loss, audit
    loss.verify()
    rs=audit.check(audit.read())
    need([v['uid'] for v in rs['dev']]==[h['uid'] for h in hist],'DEV_ORDER')
    need(all(M.dig(v['y'])==t['original'] for v,t in zip(rs['fit'],targets,strict=True)),'SOURCE_ORDER')
    # Self-comparison through the historical primary scoring code.
    keys={a['key'] for a in hist}
    q=[a for a in lines(OLD/'queue.jsonl') if a['key'] in keys]
    votes=[v for v in lines(A/'judgments.jsonl') if v['key'] in keys]
    for i,v in enumerate(votes,1):v['index']=i
    eq=after_seal.primary(q,hist,votes,hist)
    need(eq['ties']==57 and eq['delta']==0 and eq['interval']==(0,0) and eq['sensitivity']==(0,0),'SELF')
    votes[0]['text_sha']='0'*64
    reject('vote_rebind','VOTE_BINDING',lambda:after_seal.primary(q,hist,votes,hist))
    reject('missing_vote','VOTES',lambda:after_seal.primary(q,hist,votes[:-1],hist))
def tests():
    plan=freeze()
    old,docs,batches,targets,hist=plan
    history_oracle(plan)
    # Drive the actual first-call guard without constructing weights.
    sentinel=Mock()
    sentinel.named_parameters.return_value=[]
    m=Mock()
    with patch.object(F,'load_base',return_value=sentinel),patch.object(F,'attach',return_value=(m,{})),patch.object(F,'state_hash',side_effect=[BASE,FINAL]):
        reject('train_warm_start','INITIAL_STATE',lambda:F.train(None,None,[],[],None))
        need(not m.method_calls,'PRE_INIT')
    # The old native_h0 field import clears CUDA_VISIBLE_DEVICES. Verify restoration in H.inputs.
    need('field' not in sys.modules,'COLD_FIELD')
    class Probe(Exception):pass
    import audit
    with patch.dict(os.environ,{'CUDA_VISIBLE_DEVICES':'2'}),patch.object(audit,'read',side_effect=Probe):
        try:F.H.inputs(Path('/unused'),old)
        except Probe:pass
        else:raise AssertionError('probe')
        need(os.environ.get('CUDA_VISIBLE_DEVICES')=='2' and os.environ.get('USE_TORCH')=='1','RESTORE')
    # Verify launch refuses non-user runs before model access.
    env=dict(os.environ);env.pop('PAIRED_EXECUTE',None)
    deny=subprocess.run([sys.executable,'-I','-B',str(D/'runner.py'),'run'],env=env,capture_output=True)
    need(deny.returncode!=0 and b'NOT_AUTHORIZED' in deny.stderr,'HANDOFF')
    data,private=fixture(plan)
    need(verify(assemble(*data),REF,DOC,plan)==2432,'FIXTURE')
    def mutate(label,code,fn):
        m,s,r,q=copy.deepcopy(data)
        fn(m,s,r,q)
        # Re-sign dependent queue digests, counts, starts and the package manifest.
        ix={v['key']:v for v in q}
        for b in r:
            if b['key'] in ix:b['queue_digest']=dig(ix[b['key']])
        m.update(queue_sha=sha(C.jl(q).encode()),starts=starts(batches,r),eval_count=sum(x['calls'] for x in r),
                 eval_tokens=sum(x['tokens'] for x in r))
        reject(label,code,lambda:verify(assemble(m,s,r,q),REF,DOC,plan))
    for k in ['initial','frozen','old_adapter','full','history','noise','sources','ref','doc','generator','task']:
        mutate(k,'META',lambda m,s,r,q:m.update({k:'f'*len(m[k])}))
    mutate('lr','SPEC',lambda m,s,r,q:s[0].update(rate=C.lr(2).hex()))
    mutate('denom','SPEC',lambda m,s,r,q:s[0].update(tokens=65631))
    mutate('mask_tape','SPEC',lambda m,s,r,q:s[1].update(layout=dig('flip')))
    mutate('wrong_micros','SPEC',lambda m,s,r,q:s[0].update(micros=15))
    mutate('bad_norm','NUMERIC',lambda m,s,r,q:s[0].update(norm_e6=-1))
    mutate('old_checkpoint','SNAPSHOT',lambda m,s,r,q:s[0].update(checkpoint=FINAL))
    mutate('wrong_final','FINAL',lambda m,s,r,q:s[-1].update(checkpoint=dig(1)))
    mutate('cap_train','LIMIT',lambda m,s,r,q:m.update(training_s=21600))
    mutate('cap_eval','LIMIT',lambda m,s,r,q:m.update(eval_s=28800))
    mutate('temperature','META',lambda m,s,r,q:m['settings'].update(temperature=.1))
    mutate('backend','META',lambda m,s,r,q:m['versions'].__setitem__(1,'2.7.0'))
    mutate('reuse','HASH',lambda m,s,r,q:m.update(adapter=FINAL))
    mutate('drop','LENGTH',lambda m,s,r,q:r.pop())
    mutate('dup','KEYS',lambda m,s,r,q:q.__setitem__(0,q[1]))
    for k in ('control','prefix','uid','model','arm','seq'):
        mutate('request_'+k,'BIND',lambda m,s,r,q:r[0].update({k:('BASE' if k=='arm' else 2 if k=='seq' else dig(1))}))
    mutate('position','POSITIONS',lambda m,s,r,q:r[0].update(tokens=0))
    mutate('stop','STOP',lambda m,s,r,q:q[-1].update(capped=True))
    mutate('partial_block','BLOCK',lambda m,s,r,q:r[0].update(calls=31))
    mutate('queue_seq','CONTENT',lambda m,s,r,q:q[-1].update(seq=2))
    a=copy.deepcopy(data)
    a[0]['starts']=dig('bad')
    reject('gapped_meter','STARTS',lambda:verify(assemble(*a),REF,DOC,plan))
    reject('wrong_base','INITIAL_STATE',lambda:check_init(INIT,INIT))
    reject('wrong_init','INITIAL_STATE',lambda:check_init(BASE,FINAL))
    ids=[1,7,8,2]
    t=dict(p=2,y=1,prefix=dig(ids[:2]),seq=dig(ids),target=dig([8]))
    F.check_pair(ids,ids,t,t)
    reject('same_length_answer','IDS',lambda:F.check_pair(ids,[1,7,9,2],t,t))
    reject('internal_eos','CLEAN',lambda:F.check_pair(ids,[1,7,2,2],t,t))
    reject('mask_leak','CLEAN',lambda:F.check_pair(ids,[1,5,8,2],t,t))
    other=[1,9,8,2]
    reject('same_length_prompt','PROMPT_IDS',lambda:F.check_pair(ids,other,t,dict(t,prefix=dig(other[:2]),seq=dig(other))))
    a=C.schedule(old)
    ms=a[0][1]; i,p,b=ms[0]
    ms[0]=(i,p,b[:-1]+bytes([1-b[-1]]))
    reject('eos_pair','STEP',lambda:tape(old,docs,a))
    ms[0]=(i,math.nextafter(p,0.),b)
    reject('q_pair','GLOBAL_TAPE',lambda:tape(old,docs,a))
    ms[0],ms[1]=ms[1],ms[0]
    reject('batch_order','MEMBERS',lambda:tape(old,docs,a))
    with tempfile.TemporaryDirectory() as folder:
        w=Path(folder).resolve()
        meter=F.Budget(w,plan)
        reject('train_call','MICRO',lambda:meter.call([1,1]))
        meter.phase='eval'
        meter.n=36480
        reject('one_more','CALL_ORDER',lambda:meter.call([ARM,1,1]))
        meter.n=0;meter.cost=POSITIONS
        reject('positions_cap','BUDGET',lambda:meter.call([ARM,1,1]))
        need(not (w/'started.jsonl').exists(),'PREFORWARD')
        clock=F.Budget(w,plan)
        clock.n=3708
        clock.change()
        need(clock.limit==EVAL_LIMIT and clock.n==0,'PHASE')
        clock.start-=EVAL_LIMIT
        reject('clock','WALL_CAP',lambda:clock.call([ARM,1,1]))
        need(not (w/'started.jsonl').exists(),'TIME')
        fake=F.Budget(w,plan)
        with patch.object(F.H,'append'):
            for t,i in fake.keys:fake.call([t,i])
            fake.change()
            for i,v in enumerate(old[309:],1):
                for j in range(1,641):fake.call([ARM,i,j])
                fake.finish(dict(seq=i,calls=640,tokens=expected_calls(640,v['p'])))
            need(fake.request==58 and fake.n==EVAL_MAX and fake.cost==POSITIONS,'FULL_BOUND')
        keys=[['train',j,t,i] for j,(t,i) in enumerate(meter.keys,1)]
        for r in data[2]:
            for n in range(1,r['calls']+1):keys.append(['eval',len(keys)-3707,ARM,r['seq'],n])
        for k,v in [('started',keys),('private',private),('progress',data[1])]:
            (w/(k+'.jsonl')).write_text(C.jl(v))
        (w/'completed.json').write_text(wire(data))
        out=w/'mock'
        F.OUT=out
        with contextlib.redirect_stdout(io.StringIO()): F.publish(w,REF,DOC,plan)
        for name in ['field_run','contract','paired','score','materialize']:(w/(name+'.py')).write_text('raise RuntimeError()')
        p=subprocess.run([sys.executable,'-I','-B',str(D/'runner.py'),'verify','mock',REF,DOC],
            cwd=w,check=True,capture_output=True,text=True)
        need(p.stdout.strip()=='PUBLIC_OK 2432','COLD')
        private[0][2][0]+=1
        (w/'private.jsonl').write_text(C.jl(private))
        data[0]['ledger']=pin(w/'private.jsonl')
        (w/'completed.json').write_text(wire(data))
        reject('resigned_private','PRIVATE_IDS',lambda:F.private(w,REF,DOC,plan))
        (out/'extra').write_text('bad')
        reject('extra','PACKAGE',lambda:verify(load(out),REF,DOC,plan))
    print('PASS historical arm 57/57 sum=5/2; identity score; 309 x 12 / 228; independent mask oracle; same training loop + init gate')
    print('PASS synthetic CE, AdamW, gradient, variable decoding bridge, cold CLI and private/public transfer')
    print('MUTATIONS',len(rejected),' '.join(rejected))
    print('MODEL_FORWARDS=0 REAL_TORCH_AND_CUDA=FIELD_PENDING')
if __name__=='__main__':tests()
