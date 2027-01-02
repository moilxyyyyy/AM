"""Cold verifier, independent budget/source construction and re-signed negatives."""
import sys,copy,tempfile,subprocess,ast
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runner as r
from protocol import *
import contrasts as S
from fractions import Fraction
from types import SimpleNamespace as NS

def control(official):
    """Actual pinned outer loop only, replacing the inner decoder with a block fixture."""
    import numpy as np
    need(filehash(Path(official))==C.UP,'UPSTREAM')
    tree=ast.parse(Path(official).read_bytes())
    fn=next(t for t in tree.body if getattr(t,'name',None)=='var_generate')
    class Array(np.ndarray):
        def clone(self):return self.copy()
    def block(model,x,**kw):
        need(kw['steps']==kw['gen_length']==kw['block_length']==32 and kw['temperature']==kw['cfg_scale']==0
             and kw['mask_id']==5 and kw['remasking']=='low_confidence' and kw['end_think_context_start']==2
             and kw['end_think_total_gen_length']==640 and kw['end_think_token_ids'] is None,'BLOCK_ARGS')
        starts.append(x.shape[1])
        return np.concatenate((x,np.full((1,32),2 if len(starts)==stop else 7)),axis=1)
    scope={'generate':block,'torch':NS(no_grad=lambda:lambda f:f)}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),str(official),'exec'),scope)
    for stop in [1,2,20,21]:
        starts=[]
        tok=NS(decode=lambda ids,**kw:'!' if 2 in ids else '')
        out=scope['var_generate'](None,tok,np.array([[1,8]]).view(Array),stop_tokens=['!'],**C.GEN)
        need(starts==[2+32*i for i in range(min(stop,20))] and out.shape==(1,2+32*len(starts)),'V_LOOP')
    print('V_OUTER_CONTROL_OK 1 2 20 CAP')

def torch_cpu(official):
    import torch
    r.torch=torch
    torch.set_num_threads(1)
    file=R/'gmem_research/src/gmem/experiment/h_explore_eval_generate.py'
    fn=next(t for t in ast.parse(file.read_text()).body if getattr(t,'name',None)=='_choose')
    ns={'torch':torch}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),str(file),'exec'),ns)
    for dtype in (torch.float32,torch.bfloat16):
        for a in ([1,3,6,6,7,8,7,5],[4,5,-8,5,3,10,-2,1],[0]*8):
            x=torch.tensor(a,dtype=dtype)
            need(r.choose(x,torch.tensor([1,5]))==ns['_choose'](x,{1,2,5},2),'CHOOSE')
    def fake(x,attention_mask=None):
        need(attention_mask is None,'PAD')
        calls.append(tuple(x.shape))
        z=torch.zeros(1,x.shape[1],13)
        z[:,:,7 if len(calls)<=32 else 2]=9
        return NS(logits=z)
    fake.device='cpu'
    tok=NS(decode=lambda ids,**kw:'<e>' if 2 in ids.tolist() else 'x')
    for t in [32,64,640]:
        calls=[]
        out=r.H.upstream(Path(official))(fake,tok,torch.tensor([[1,8]]),stop_tokens=['<e>'] if t==64 else
             (['x'] if t==32 else ['never']),**C.GEN)
        need(calls==[(1,34+32*(j//32)) for j in range(t)] and out.tolist()==[[1,8]+[7]*32+[2]*(t-32)],'V_CPU')
    print('TORCH_CPU_OK F_REFERENCE V_1_2_20_BLOCKS')

def main():
    hist=history()
    site,base,old,docs=hist
    if len(sys.argv)==3 and sys.argv[1]=='control':return control(sys.argv[2])
    if len(sys.argv)==2:return torch_cpu(sys.argv[1])
    need(__debug__,'DEBUG')
    rejected=[]
    def reject(tag,fn,reason):
        try:fn()
        except ValueError as ex:
            need(str(ex)==reason,tag+' wrong rejection '+str(ex))
            rejected.append(tag)
        else:raise AssertionError(tag)
    # Directly feed deterministic score rows to the actual historical schedule.
    seen=[]
    def aligned(x):
        seen.append(x.count(5))
        return list(range(len(x)))
    ids=r.fixed([31,32],aligned,lambda j:(0,2 if j==2 else j+7))
    assert seen==list(range(640,0,-10)) and ids==[2]+list(range(10,649))
    tok=NS(all_special_ids=[1,2,5],eos_token='!',decode=lambda ids,**kw:''.join('!' if j==2 else 'a' for j in ids))
    assert r.boundary(tok,ids,False)[1:]==('',0,False)
    assert r.boundary(tok,[7]*640,True)[2:]==(-1,False)
    assert r.boundary(tok,[5,2]+[7]*30,True)[2:]==(1,True)
    reject('wrong-block',lambda:r.boundary(tok,[2]*64,True),'EOS_MISMATCH')
    reject('eos-text',lambda:r.boundary(NS(eos_token='!',decode=lambda *a,**kw:'z'),[2]*32,True),'EOS_MISMATCH')
    reject('tail-special',lambda:r.boundary(tok,[2]*639+[1],False),'SPECIAL')
    reject('early',lambda:r.boundary(tok,[7]*32,True),'TRUNCATED')
    reject('old-V',lambda:step('INTACT-V',1,100,1,0,0),'CALL')
    reject('over',lambda:step('FIX-V',57,7250,641,0,0),'CALL')
    reject('capacity',lambda:step('FIX-F',1,7553,1,0,0),'CALL')
    reject('n',lambda:step('FIX-F',1,7250,1,3648,0),'BUDGET')
    reject('positions',lambda:step('FIX-V',1,7250,1,0,150801920-7281),'BUDGET')
    reject('timeout',lambda:r.guard(0,10800,'INTACT-F'),'TIME')
    keys=json.loads((ART/'ab_maskfix_b13/train/FIX/provenance.json').read_bytes())['endpoint_tensor_sha256']
    names=[r.mapkey(k,True) for k in keys]
    C.check_arch(names,41943040)
    assert names==[r.mapkey(n,False) for n in names]
    reject('wrong-format',lambda:r.mapkey(names[0],True),'SUFFIX')
    args=dict(active_adapters=['default'],merged=False,disable_adapters=False,lora_A={'default':1},lora_B={'default':1},
        scaling={'default':2.},r={'default':16},lora_alpha={'default':32},lora_dropout={'default':NS(p=.05)},use_dora={'default':False})
    r.activation(NS(**args))
    for attr,value in dict(merged=True,disable_adapters=True,active_adapters=['other'],scaling={'default':1},
            lora_A={},r={'default':8},lora_alpha={'default':16},use_dora={'default':True}).items():
        reject(attr,lambda:r.activation(NS(**(args|{attr:value}))),'INACTIVE')
    audit=R/'gmem_research/audits/native_h1/advisor'
    original=S.bind(old,rows(ART/'native_h1/queue.jsonl'),rows(audit/'judgments.jsonl'))
    empty={i:dict(valid=False,unsafe=False,hits=[],uncertain_present=[]) for i in original}
    out=S.compute([empty,original,empty,original])
    assert out['primary']['delta']==Fraction(5,114) and out['primary']['wins']==4
    assert out['interaction']['delta']==Fraction(10,114) and out['FIX_V-F']['delta']==Fraction(-5,114)
    # Build a maximum-size ledger without using step, width or expected_calls.
    records=[];queue=[];stats=[];ledger=hashlib.sha256()
    ref='a'*40
    for cell in ['FIX-V','FIX-F','INTACT-F']:
        a=site['intact_state' if cell=='INTACT-F' else 'fix_common']
        n=pos=0
        for i,d in enumerate(docs[309:],1):
            p=d['p']
            lengths=[p+32*j for j in range(1,21) for _ in range(32)] if cell=='FIX-V' else [p+640]*64
            for j,l in enumerate(lengths,1):
                n+=1;pos+=l
                ledger.update((json.dumps([cell,i,j,l,n,pos],separators=(',',':'))+'\n').encode())
            q=dict(key=dig([cell,i]),seq=i,text='[]',residual=False,capped=True)
            queue.append(q)
            records.append(dict(key=q['key'],seq=i,cell=cell,p=p,uid=d['uid'],prefix=d['prefix'],model=a,first_eos=-1,
                 prior=dig(old[i-1]),ids=dig([7]*640),raw_text=dig('[]'),queue_digest=dig(q),calls=len(lengths),tokens=sum(lengths)))
        stats.append(dict(cell=cell,before=a,after=a,base=base,active=224,calls=n,positions=pos,ms=30000,peak=999))
    pack=rebuild(hist,ref,ref,records,queue[::-1],stats)
    meta=json.loads(pack['run.json'])
    assert (meta['calls'],meta['positions'],meta['ledger'])==(43776,183180288,ledger.hexdigest())
    with tempfile.TemporaryDirectory() as tmp:
        w=Path(tmp)
        r.OUT=w/'output'
        (w/'order.json').write_text(wire([q['key'] for q in queue[::-1]]))
        (w/'cells.jsonl').write_text(jl(stats))
        (w/'private.jsonl').write_text(jl([[a,b,[7]*640,'[]'] for a,b in zip(records,queue)]))
        with (w/'started.jsonl').open('w') as f:
            for k,cell in enumerate(CELLS):
                n=pos=0
                for a in records[57*k:57*(k+1)]:
                    for j in range(1,a['calls']+1):
                        e=step(cell,a['seq'],a['p'],j,n,pos)
                        n,pos=e[-2:]
                        f.write(wire(e)+chr(10))
        r.publish(hist,ref,ref,w)
        with (w/'started.jsonl').open('a') as f:f.write('[]'+chr(10))
        reject('extra-start',lambda:r.publish(hist,ref,ref,w),'STARTED')
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        for k,b in pack.items():(folder/k).write_bytes(b)
        subprocess.run([sys.executable,'-I','-B',str(D/'runner.py'),'verify',ref,ref,tmp],check=True)
        def mutate(tag,reason,action):
            a,b,c=copy.deepcopy((records,queue,meta))
            action(a,b,c)
            for x,y in zip(a,b):x['queue_digest']=dig(y)
            bad=C.package({'requests.jsonl':jl(a),'queue.jsonl':jl(b[::-1]),'run.json':wire(c)+'\n'})
            for k,v in bad.items():(folder/k).write_bytes(v)
            reject(tag,lambda:verify(folder,ref,ref,hist),reason)
        for k,v in dict(cell='INTACT-V',prefix=docs[310]['prefix'],uid=docs[310]['uid'],prior=dig(old[1]),
                  model=site['intact_state'],tokens=0,p=17).items():
            mutate(k,'REQUEST',lambda a,b,c:a[0].update({k:v}))
        mutate('short-F','ROUNDS',lambda a,b,c:a[57].update(calls=63))
        mutate('short-V','BLOCK',lambda a,b,c:a[0].update(calls=639))
        mutate('mask-F','STOP',lambda a,b,c:b[57].update(residual=True))
        mutate('capped','STOP',lambda a,b,c:b[0].update(capped=False))
        mutate('dupe','KEY',lambda a,b,c:b[0].update(key=b[1]['key']))
        mutate('arm-leak','QUEUE',lambda a,b,c:b[0].update(cell='FIX-V'))
        mutate('time','TIME_MEMORY',lambda a,b,c:c['cells'][0].update(ms=28800000))
        mutate('after','MOUNT_COUNTS',lambda a,b,c:c['cells'][0].update(after=site['intact_state']))
        mutate('starts','BYTES run.json',lambda a,b,c:c.update(ledger='0'*64))
        mutate('gen','BYTES run.json',lambda a,b,c:c['V'].update(temperature=1.))
        (folder/'extra').touch()
        reject('extra',lambda:verify(folder,ref,ref,hist),'SCOPE')
    print('CPU_OK 448 57 171 43776 183180288 REJECTED',len(rejected),*rejected)
if __name__=='__main__':main()
