"""CPU-only. No backend import, training, CUDA call or real prediction."""
import copy,hashlib,os,shutil,subprocess,sys,tempfile
from pathlib import Path
import numpy as np
import audit_run as ar
import stage_comp as dispatch, blind_tri as worker
from audit_run import (HERE,P,PANEL,STEPS,MOUNT,LIMIT,verify,lock,stamp,read,need,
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
    # Fabricated neutral trace for testing only. Same length as its paired control.
    r=copy.deepcopy(r)
    r.update(id=c['id'],canvas=stamp(c))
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
        folder=path/'competitionrun'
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
    plan=ar.source()
    ids=[c['id'] for c in plan['rows']]
    origin={k:p['id'] for p in read(PANEL/'pairs.json') for k in (p['neutral'],p['id'])}
    assert len(origin)==96 and len(set(origin.values()))==48
    print('PASS frozen PREP3, both placements, 48 historical control traces')
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        w=root/'private'
        dispatch.begin(w,'plan',PIN)
        refuse('REENTRY',lambda:dispatch.begin(w,'plan',PIN))
        d=w/'public'
        dispatch.build(d,PIN)
        worker.check_input(d,ar.digest(PANEL/'blind.jsonl'),ar.digest(PANEL/'plan.json'))
        refuse('FROZEN_INPUT',lambda:worker.check_input(d,'0'*64,ar.digest(PANEL/'plan.json')))
        refuse('MODE',lambda:verify(d,'plan',PIN,seal=True))
        refuse('SCOPE',lambda:verify(d,'plan',PIN))
        publish(d/'plan.lock',lock(d,ids,0,PIN))
        assert verify(d,'plan',PIN)==[0,0,0]
        refuse('CONTEXT',lambda:verify(d,'plan','a'*40))
        refuse('SCOPE',lambda:verify(d,'pilot',PIN))
        for j in (1,2):
            step=STEPS[j]
            dispatch.begin(w,step,PIN)
            refuse('REENTRY',lambda:dispatch.begin(w,step,PIN))
            items=worker.jobs(step,d,w)
            which=[c['id'] for c,b in items]
            assert which==ids[LIMIT[j-1]:LIMIT[j]]
            for c,b in items:
                i=c['id']
                ref=read(P/'TRI'/(origin[i]+'.json'))
                r=ref if origin[i]==i else rebind(c,ref)
                publish(d/'runs'/(i+'.json'),r)
            refuse('EXISTS',lambda:worker.jobs(step,d,w))
            publish(d/(step+'.json'),record(step,which))
            publish(d/(step+'.lock'),lock(d,ids,j,PIN))
            print('simulated',step,verify(d,step,PIN))
        p=read(d/'pilot.json')
        r=read(d/'rest.json')
        for key,val,rule in [('gpu_hash','c'*64,'GPU_CHANGE'),('exit_mount','x','SESSION_MOUNT'),
                             ('ids',which[::-1],'SESSION_IDS'),('forwards',5119,'SESSION_IDS')]:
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
        assert dispatch.export(d,result,PIN)==[48,96,6144]
        assert len([p for p in result.rglob('*') if p.is_file()])==105
        print('PASS public fixture: 105 files, 96 traces, 6144 rounds')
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

if __name__=='__main__':main()
