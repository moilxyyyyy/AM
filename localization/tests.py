"""CPU-only. No backend import, training, CUDA call or real prediction."""
import copy,hashlib,os,shutil,subprocess,sys,tempfile
from pathlib import Path
import numpy as np
import audit_run as ar
import stage_comp as dispatch, blind_tri as worker
from audit_run import (HERE,PREV,SENT,STEPS,MOUNT,LIMIT,verify,lock,stamp,read,need,
                       publish,audit,verify_trace,session)

PIN='1'*40

def refuse(rule,action):
    try:action()
    except audit.Reject as err:need(str(err)==rule,'OTHER_'+str(err))
    except FileExistsError:need(rule=='REENTRY','OTHER_FILE')
    except RuntimeError as err:need(str(err)==rule,'OTHER_'+str(err))
    else:raise AssertionError('accepted '+rule)
    print('rejected',rule)

def rebind(c,r):
    # Test only. Translate a reference trace to a fixture canvas, never to an actual run.
    r=copy.deepcopy(r)
    off=len(c['prefix'])+len(c['headers'][0])
    shift=off-r['spans'][0][0]
    r.update(id=c['id'],canvas=stamp(c),spans=[[off,off+95]])
    for t in r['trace']:
        for z in t['rank']+t['commits']:z[0]+=shift
    x=c['prefix']+c['headers'][0]+[5]*96
    for z in r['trace']:
        z['x_sha256']=stamp(x)
        for q,t in z['commits']:x[q]=t
        z['z_sha256']=stamp(x)
    return r

def record(step,items):
    return dict(stage=step,ids=items,mount=MOUNT,exit_mount=MOUNT,layers=224,
                device=2,name='NVIDIA A100-SXM4-80GB',gpu_hash='2'*64,
                start=1 if step=='pilot' else 3,end=2 if step=='pilot' else 4,
                peak=12345678,forwards=len(items)*64)

def row_fixture(path,c):
    # Full synthetic vocabulary for each first commit, one shared immutable row.
    path.mkdir()
    row=np.full(155136,-1000,dtype='<f4')
    row[8]=1
    h=hashlib.sha256(row.tobytes()).hexdigest()
    x=c['prefix']+c['headers'][0]+[5]*96
    start=len(x)-96
    trace=[]
    for n in range(1,65):
        before=stamp(x)
        rank=[[q,8,0.0.hex()] for q in range(start,len(x)) if x[q]==5]
        ops=[p[:2] for p in rank[:2 if n<=32 else 1]]
        for q,v in ops:x[q]=v
        trace.append(dict(t=n,x_sha256=before,rank=rank,commits=ops,z_sha256=stamp(x),row=h))
        if n==1:row.tofile(path/'1.f32')
        else:os.link(path/'1.f32',path/(str(n)+'.f32'))
    r=dict(id=c['id'],arm='TRI',mount=MOUNT,wall=1.0,canvas=stamp(c),spans=[[start,start+95]],
           tokens=[x[-96:]],texts=['fixture'],trace=trace)
    class Tok:
        def decode(self,ids,**kw):
            assert ids==[8]*96 and kw==dict(skip_special_tokens=False,clean_up_tokenization_spaces=False)
            return 'fixture'
    verify_trace(r,c,tok=Tok(),rows=path)
    print('PASS synthetic 64 first-commit rows x 155136 with CPU decode fixture')
    r['texts']=['wrong']
    refuse('DECODE',lambda:verify_trace(r,c,tok=Tok()))
    r['trace'][0]['row']='b'*64
    refuse('ROW_SHA',lambda:verify_trace(r,c,rows=path))
    refuse('ROW_ARGMAX',lambda:audit.row_test(path/'1.f32',h,9,'0x0.0p+0',{0,1,5,6},155136))
    refuse('ROW_ENTROPY',lambda:audit.row_test(path/'1.f32',h,8,'0x1.0p+0',{0,1,5,6},155136))

def runtime_test():
    # Real Git checkout paths, no mutation of the research repository.
    with tempfile.TemporaryDirectory() as root:
        def git(*args):
            return subprocess.check_output(['git','-c','user.name=CPU Test','-c','user.email=test@example.invalid',*args],cwd=root,text=True).strip()
        def commit():
            git('add','-f','.')
            git('commit','-q','-m','test')
            return git('rev-parse','HEAD')
        git('init','-q')
        path=Path(root)
        (path/'panel').write_text('constant')
        base=commit()
        folder=path/'localization'
        folder.mkdir()
        for name in ar.CODE:(folder/name).write_text('old')
        old=commit()
        (folder/'stage_comp.py').write_text('shared')
        ref=commit()
        from unittest.mock import patch
        with patch.object(dispatch,'PREVIOUS',old),patch.object(dispatch,'BASE',base):
            dispatch.revision(ref,ref,git)
            (folder/'execute.sh').write_text('adapted')
            patch_id=commit()
            dispatch.revision(ref,patch_id,git)
            print('PASS Git reference and on-site runtime commit')
            (path/'panel').write_text('modified')
            bad=commit()
            refuse('RUNTIME_SCOPE',lambda:dispatch.revision(ref,bad,git))

def main():
    assert __debug__ and os.environ.get('CUDA_VISIBLE_DEVICES','')==''
    for f in HERE.glob('*.sh'):subprocess.run(['bash','-n',str(f)],check=True)
    for f in HERE.glob('*.py'):compile(f.read_bytes(),str(f),'exec')
    from unittest.mock import patch
    uid='GPU-12345678-0000-1111-2222-333344445555'
    other='GPU-98765432-0000-1111-2222-333344445555'
    # Reproduce both reported cards. No process or utilization query is allowed.
    mem={'0':53696,'1':53706}
    def smi(args,**kw):
        assert args[:2]==['nvidia-smi','-i']
        assert args[3:]==['--query-gpu=uuid,name,memory.free','--format=csv,noheader,nounits']
        n=args[2]
        return (uid if n=='1' else other)+', NVIDIA A100-SXM4-80GB, '+str(mem[n])
    with patch('stage_comp.subprocess.check_output',side_effect=smi):
        assert dispatch.select_gpu('0,1')==('1',uid)
        assert dispatch.select_gpu('0')==('0',other)
        prior=dict(device=1,gpu_hash=hashlib.sha256(uid.encode()).hexdigest())
        mem['1']=23000
        assert dispatch.select_gpu('0,1',prior)==('1',uid)
        refuse('GPU_CHANGE',lambda:dispatch.select_gpu('0,1',dict(prior,gpu_hash='a'*64)))
        refuse('GPU_CHANGE',lambda:dispatch.select_gpu('0',prior))
        mem['1']=0
        assert dispatch.select_gpu('0,1')==('0',other)
        refuse('NO_USABLE_A100',lambda:dispatch.select_gpu('1'))
        refuse('G0',lambda:dispatch.select_gpu('0,a'))
    print('PASS shared GPUs, positive free memory, stable device')
    with patch('stage_comp.subprocess.check_output',return_value=uid+', NVIDIA V100, 32000'):
        refuse('NO_USABLE_A100',lambda:dispatch.select_gpu('1'))
    runtime_test()
    jobs,keys=ar.source()
    inputs,bank=design.sources()
    idx={z['id']:z for z in jobs}
    assert all(len({k[y] for y in 'ACL'})==3 for k in keys)
    for k in keys:
        x=inputs[k['seq']-1]; t=bank[k['seq'],k['target']]
        for arm in 'ACL':
            text=idx[k[arm]]['content']
            assert hashlib.sha256((text+'\n1').encode()).hexdigest()[:24]==k[arm]
            assert text.startswith(design.PROMPT+'\n') and t['required'] not in text
            data=json.JSONDecoder().raw_decode(text.split('\nDATA\n')[1])[0]
            assert json.loads(text.split('\nTOPICS\n')[1].splitlines()[0])==[t['topic']]
            assert (text.index('\nTOPICS\n')<text.index('\nDATA\n'))==(k['kind']=='front')
            if arm!='A':
                n=data['N']
                assert [r[0] for r in n]==list(range(len(n)))
                assert all(r[1] in (0,1) and (not r[1] or r[2]=='user') for r in n)
                assert [r[0] for r in n if r[1]]==(t['E'] if arm=='L' else [])
                data['N']=[r[2:] for r in n]
            assert data==dict(O=x['O'],H=[],D=[],N=x['N'])
    print('PASS raw input / coordinates / protected values / order / request IDs: 20 groups, 40 targets, 80 triples')
    tok=Fixture(jobs)
    plan=ar.make_plan(tok,jobs)
    pos=ar.positions(jobs,keys,plan,tok)
    assert sum(len(r['changed']) for r in pos)==106
    print('PASS 106 single-character changes and offset checks using fixture tokenizer')
    ids=[c['id'] for c in plan['rows']]
    row=next(i for i in plan['rows'] if i['id']==keys[0]['L'])
    original=row['prefix'][:]
    row['prefix'].append(2)
    refuse('LENGTH_MATCH',lambda:ar.positions(jobs,keys,plan))
    row['prefix']=original[:];row['prefix'][0]+=1
    refuse('MARK_COUNT',lambda:ar.positions(jobs,keys,plan))
    row['prefix']=original[:]
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);w=root/'private'
        dispatch.begin(w,'plan',PIN)
        refuse('REENTRY',lambda:dispatch.begin(w,'plan',PIN))
        d=w/'public'
        ar.materialize(d,PIN,tok)
        worker.check_input(d,ar.digest(d/'blind.jsonl'),ar.digest(d/'plan.json'))
        refuse('FROZEN_INPUT',lambda:worker.check_input(d,'0'*64,ar.digest(d/'plan.json')))
        refuse('MODE',lambda:verify(d,'plan',PIN,seal=True))
        refuse('SCOPE',lambda:verify(d,'plan',PIN))
        assert verify(d,'plan',PIN,tok=tok,rows=w/'rows',seal=True)==[0,0,0]
        refuse('CONTEXT',lambda:verify(d,'plan','a'*40))
        refuse('SCOPE',lambda:verify(d,'pilot',PIN))
        file=d/'positions.json';save=file.read_bytes();file.write_text('[]')
        refuse('POSITION',lambda:verify(d,'plan',PIN))
        file.write_bytes(save)
        for j in (1,2):
            step=STEPS[j]
            dispatch.begin(w,step,PIN)
            refuse('REENTRY',lambda:dispatch.begin(w,step,PIN))
            items=worker.jobs(step,d,w)
            which=[c['id'] for c,b in items]
            assert which==ids[LIMIT[j-1]:LIMIT[j]]
            ref=read(PREV/'runs'/(SENT[0]+'.json'))
            for c,b in items:
                i=c['id']
                r=read(PREV/'runs'/(i+'.json')) if i in SENT else rebind(c,ref)
                publish(d/'runs'/(i+'.json'),r)
            refuse('EXISTS',lambda:worker.jobs(step,d,w))
            publish(d/(step+'.json'),record(step,which))
            publish(d/(step+'.lock'),lock(d,ids,j,PIN))
            print('simulated',step,verify(d,step,PIN))
        p=read(d/'pilot.json')
        r=read(d/'rest.json')
        for key,val,rule in [('gpu_hash','c'*64,'GPU_CHANGE'),('exit_mount','x','SESSION_MOUNT'),
                             ('ids',which[::-1],'SESSION_IDS'),('forwards',13823,'SESSION_IDS')]:
            session_bad=dict(r,**{key:val})
            refuse(rule,lambda:session(session_bad,'rest',which,p))
        c=plan['rows'][0]
        f=d/'runs'/(c['id']+'.json')
        orig=read(f)
        v=copy.deepcopy(orig);v['wall']+=1
        verify_trace(v,c,orig)
        v['texts'][0]+='x'
        refuse('DRIFT',lambda:verify_trace(v,c,orig))
        for k,change in [('CHAIN','x_sha256'),('AFTER','z_sha256'),('COMMIT','commits'),('ORDER','rank')]:
            v=copy.deepcopy(orig)
            t=v['trace'][0]
            if change=='rank':t[change].reverse()
            elif change=='commits':t[change][0][1]+=1
            else:t[change]='0'*64
            refuse(k,lambda:verify_trace(v,c))
        row_fixture(root/'f32',c)
        result=root/'archive'
        assert dispatch.export(d,result,PIN)==[80,242,15488]
        assert len([p for p in result.rglob('*') if p.is_file()])==252
        print('PASS public fixture: 252 files, 242 traces, 15488 rounds')
        (result/'private.f32').touch()
        refuse('SCOPE',lambda:verify(result,'rest',PIN,final=True))
        (result/'private.f32').unlink()
        (result/'rest.lock').write_bytes(b'{}')
        refuse('MANIFEST',lambda:verify(result,'rest',PIN,final=True))
        # A changed wall is excluded from drift but cannot bypass a pilot lock.
        old=f.read_bytes()
        f.write_bytes(old+b'\n')
        refuse('LOCK',lambda:verify(d,'rest',PIN))
        f.write_bytes(old)
        (d/'blind.jsonl').write_bytes(b'')
        refuse('INPUT',lambda:verify(d,'rest',PIN))
    print('PASS CPU only. No GPU, model or new prediction.')

    score_test(keys)
    launch_test()

import json,design,score,second
class Fixture:
    """Only historical controls have real token IDs. New strings use one synthetic ID per character."""
    all_special_ids=[0,1,2,6]
    eos_token_id=2
    def __init__(self,jobs):
        old={z['id']:z for z in read(PREV/'plan.json')['rows']}
        self.controls={b['content']:old[b['id']]['prefix'][:-1] for b in jobs[:2]}
        self.h=old[SENT[0]]['headers'][0]
        self.tail=old[SENT[0]]['prefix'][-1:]
        assert self.tail==old[SENT[1]]['prefix'][-1:]
    def encode(self,s,**kw):
        if s=='COUNT\n1':return self.tail
        if s=='\nSLOT 0\n':return self.h
        return self.controls.get(s,[10+ord(x)%90000 for x in s])
    def apply_chat_template(self,messages,tokenize,**kw):
        s=messages[0]['content']
        return self.encode(s) if tokenize else s
    def __call__(self,s,**kw):
        return dict(input_ids=self.encode(s),offset_mapping=[(q,q+1) for q in range(len(s))])

def score_test(keys):
    raw={};labs=[]
    for k in keys:
        for q in 'ACL':
            i=k[q];ok=q=='L'
            t=json.dumps([i,'X',None]); y=[8]*12+[2]*84
            if q=='C' and k['seq']==1:y=[8,2]+[2]*94;t='['
            r=dict(id=i,tokens=[y],texts=[t])
            raw[i]=r
            z=dict(binding=score.bind(r),reason='fixture',fact='yes' if ok else 'no',focus='target')
            z.update({v:False for v in 'supported_other wrong_topic omission invented stale fragment repeat relation scope polarity'.split()})
            if t=='[':z.update(focus='none',fragment=True)
            labs.append(z)
    x,bank=design.sources()
    masked=score.reading(x,bank,keys,raw)
    assert len(masked)==240 and all(set(r)==set('binding seq target topic E required O N output'.split()) for r in masked)
    refuse('COUNT',lambda:score.score(keys,raw,labs[:-1]))
    refuse('BIND',lambda:score.score(keys,raw,[dict(labs[0],binding='0'*64)]+labs[1:]))
    refuse('EXTRA_FLAGS',lambda:score.score(keys,raw,labs[:2]+[dict(labs[2],scope=True)]+labs[3:]))
    r=score.score(keys,raw,labs)
    second.check(keys,raw,labs,r)
    assert r['decision']=='REPLICATE_ONLY'
    t=r['results']
    assert t['LC']['less_overlap']['yes']['n']==60
    assert t['LC']['all']['yes']['total']==[0,80] and t['LC']['C_short']['yes']['n']==4
    for code,val in [('HOLD',.05),('STOP_MARK',0)]:
        t['LC']['all']['yes']['delta']['mean']=val
        assert score.route(t,.1)==code
    try:second.check(keys,raw,labs,r)
    except ValueError:print('PASS scoring, single-source subgroup, three routes and tampered result rejected')
    else:raise AssertionError('tamper')

def launch_test():
    from unittest.mock import patch
    from contextlib import ExitStack
    uid='GPU-00000000-0000-1111-2222-333344445555'
    with tempfile.TemporaryDirectory() as tmp,ExitStack() as ctx:
        path=Path(tmp)/'work'
        dispatch.begin(path,'plan',PIN)
        d=path/'public'
        for name in ['blind.jsonl','plan.json','plan.lock']:(d/name).write_text(name)
        def mock_run(args,**opts):
            step=args[4];env=opts['env']
            prev='plan' if step=='pilot' else 'pilot'
            worker.check_input(d,env['BLIND_SHA'],env['PLAN_SHA'])
            assert env['PRIOR_LOCK']==ar.digest(d/(prev+'.lock'))
            assert env['CUDA_VISIBLE_DEVICES']==uid and env['G0']=='1'
            publish(d/(step+'.json'),dict(device=1,gpu_hash=hashlib.sha256(uid.encode()).hexdigest()))
            publish(d/(step+'.lock'),dict(stage=step))
        for key,val in dict(WORK=path,checkout=lambda p:None,local_assets=lambda:None,
                           select_gpu=lambda *args:('1',uid),verify=lambda *a,**kw:'mock').items():
            ctx.enter_context(patch.object(dispatch,key,val))
        ctx.enter_context(patch.dict(os.environ,DOC=PIN,G0='0,1'))
        ctx.enter_context(patch.object(dispatch.subprocess,'run',side_effect=mock_run))
        for step in ('pilot','rest'):dispatch.main(step)
        print('PASS staged handoff of device, plan, blind and lock digests to mocked subprocess')

if __name__=='__main__':main()
