"""No torch, network or model required. Regenerate every outer public hash."""
import sys,copy,tempfile,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from contract import *
import numpy as np
import field_run as fr

def fixture(ref,doc,docs,batches):
    h=lambda x:dig(['mock',x])
    steps=[dict(**s,loss_e6=2000,norm_e6=100000,checkpoint=h(s['t']) if s['t']==1 or s['t']%19==0 else None) for s,_ in batches]
    req=[];queue=[]
    for arm in ARMS:
        for i,v in enumerate(docs[309:],1):
            n=32 if i!=57 else 640
            q=dict(key=h([arm,i]),seq=i,text='[]',capped=n==640,residual=False)
            queue.append(q)
            req.append(dict(key=q['key'],seq=i,arm=arm,uid=v['uid'],prefix=v['prefix'],
                     model=h('base') if arm=='BASE' else h(228),calls=n,tokens=expected_calls(n,v['p']),
                     queue_digest=dig(q),ids=h(i),raw_text=h(i),eos=n!=640))
    queue.reverse()
    meta=dict(ref=ref,doc=doc,task=filehash(HERE/'TASK.md'),lock=LOCK,generator=UP,noise=TRACE,settings=GEN,
       adapter=h(228),initial=h('initial'),frozen=h('base'),train_count=3708,eval_count=sum(r['calls'] for r in req),
       eval_tokens=sum(r['tokens'] for r in req),training_s=100,eval_s=150,peak_mib=19000,
       versions=['3.11.18','2.6.0+cu124','4.57.0','0.17.1','0.22.2'],starts=starts(batches,req),
       ledger=h(2),queue_sha=sha(jl(queue).encode()),status='WAIT_INDEPENDENT_REVIEW')
    return meta,steps,req,queue

def oracle():
    g=np.random.default_rng(14)
    w=g.normal(size=(7,11))
    orig=w.copy()
    a=g.normal(size=(7,3))*.1
    b=np.zeros((3,11))
    xs=[g.normal(size=(n,7)) for n in [13,5,8]]
    ys=[g.integers(0,11,len(x)) for x in xs]
    targets=[[0,4,9,12],[],[1,2,7]]
    probs=[.47,.02,.75]
    n=sum(map(len,ys))
    m=np.zeros_like(b)
    v=np.zeros_like(b)
    for t in range(1,4):
        def loss(u):
            value=0.
            for x,y,ix,q in zip(xs,ys,targets,probs):
                for j in ix:
                    z=x[j]@w+2*(x[j]@a)@u
                    value+=(math.log(sum(map(math.exp,z)))-z[y[j]])/(n*q)
            return value
        grad=np.zeros_like(b)
        for x,y,ix,q in zip(xs,ys,targets,probs):
            for j in range(0,len(ix),2):
                idx=ix[j:j+2]
                z=x[idx]@(w+2*a@b)
                p=np.exp(z)
                p/=p.sum(1,keepdims=True)
                p[range(len(idx)),y[idx]]-=1
                grad+=2*(x[idx]@a).T@p/(n*q)
        d=g.normal(size=b.shape)
        fd=(loss(b+1e-6*d)-loss(b-1e-6*d))/2e-6
        need(abs(fd-(d*grad).sum())<1e-7,'FINITE_DIFF')
        grad/=max(1,np.linalg.norm(grad))
        m=.9*m+.1*grad
        v=.999*v+.001*grad**2
        before=b.copy()
        b*=1-lr(t)*.01
        b-=lr(t)*(m/(1-.9**t))/(np.sqrt(v/(1-.999**t))+1e-8)
        if t==1:need(np.allclose(b,-lr(t)*grad/(abs(grad)+1e-8)),'ADAM')
        need(np.array_equal(w,orig) and not np.array_equal(before,b),'FROZEN')
    need(lr(12)==.00005 and lr(228)>0 and all(lr(i)<lr(i+1) for i in range(1,12))
         and all(lr(i)>lr(i+1) for i in range(12,228)),'COSINE')
    for i in range(13,229):
        need(abs(lr(i)-5e-5*math.cos((i-12)*math.pi/434)**2)<5.1e-16,'RATE')

def bridge():
    # Test the actual counting wrapper with a two-block synthetic producer.
    import types,contextlib
    class Array(np.ndarray):
        def numel(self):return self.size
    def tensor(v,**kw):return np.asarray(v).view(Array)
    fr.torch=types.SimpleNamespace(device=str,tensor=tensor,no_grad=contextlib.nullcontext)
    class Model:
        config=None
        def __call__(self,input_ids,**kw):
            need(kw==dict(attention_mask=None,use_cache=False,return_dict=True),'CACHE')
    def sample(net,tok,p,**kw):
        need(kw==dict(stop_tokens=['!'],**GEN),'GEN_ARGS')
        for size in [32,64]:
            x=tensor([p[0].tolist()+[7]*size])
            for _ in range(32):net(x)
        x[0,-3:]=[2,5,5]
        return x
    tok=types.SimpleNamespace(eos_token='!',decode=lambda ids,**kw:''.join('!' if i==2 else 'x' for i in ids))
    with tempfile.TemporaryDirectory() as tmp:
        meter=fr.Meter(Path(tmp))
        meter.phase='eval'
        r,q,ids,raw=fr.decode_one(Model(),tok,[1,2,12],sample,meter,'BASE',1)
        need(meter.n==64 and r['calls']==64 and r['tokens']==32*(35+67) and r['eos'] and
             not q['residual'] and q['text']=='x'*61 and len(raw)==64,'BRIDGE')
        need(len((meter.w/'started.jsonl').read_text().splitlines())==64,'LEDGER')
    print('PASS synthetic two-block counter, EOS trim and journal')
def test():
    docs=validate_tree()
    batches=schedule(docs)
    ref,doc='a'*40,'b'*40
    orig=fixture(ref,doc,docs,batches)
    checked=lambda v:verify(v,ref,doc,docs,batches)
    need(checked(assemble(*orig))==4864,'MOCK')
    need(sum(sum(v['p']+32*j for j in range(1,21))*64 for v in docs[309:])==301603840,'CAP')
    need(sum(sum((v['p']+32)*32 for v in docs[309:]) for _ in ARMS)==sum(expected_calls(32,v['p']) for v in docs[309:])*2,'MIN')
    need(trim('[]<e>junk','<e>')=='[]' and trim('bad','<e>')=='bad','TRIM')
    check_arch(names:=[f'base.model.layers.{i}.'+('self_attn' if t in TARGETS[:4] else 'mlp')+
        f'.{t}.lora_{s}.default.weight' for i in range(32) for t in TARGETS for s in 'AB'],41943040)
    failed=[]
    def bad(label,why,fn):
        try:fn()
        except ValueError as e:
            need(str(e)==why,(label,str(e)))
            failed.append(label)
        else:raise AssertionError(label)
    for label,group,k,v,reason in [
        ('ref',0,'ref',doc,'VERSION'),('step-cap',0,'train_count',3709,'TRAIN_COUNT'),
        ('time',0,'eval_s',EVAL_CAP,'WALL_CAP'),('budget',0,'eval_count',72961,'TOTAL'),
        ('starts',0,'starts','1'*64,'STARTS'),('generator',0,'generator','0'*64,'VERSION'),
        ('boost',0,'settings',{**GEN,'end_think_logit_boost':100},'VERSION'),
        ('rate',1,'rate',0,'STEP_SPEC'),('denom',1,'tokens',65536,'STEP_SPEC'),
        ('gas',1,'micros',15,'STEP_SPEC'),('omitted',1,'checkpoint',None,'CKPT'),
        ('adapter',2,'model',dig('other'),'BIND'),('arm',2,'arm','INTACT','BIND'),
        ('uid',2,'uid',docs[308]['uid'],'BIND'),('prompt',2,'prefix',dig([0]),'BIND'),
        ('length',2,'calls',31,'BLOCK'),('tokens',2,'tokens',2,'BUDGET'),('stop',2,'eos',False,'STOP'),
        ('queue',3,'text','{}','CONTENT'),('key',3,'key',orig[3][1]['key'],'DUP')]:
        data=copy.deepcopy(orig)
        if group:data[group][0][k]=v
        else:data[0][k]=v
        data[0]['queue_sha']=sha(jl(data[3]).encode())
        bad(label,reason,lambda:checked(assemble(*data)))
    ids=[7,11,2]
    rec=dict(prefix=dig([7]),target=dig([11]),seq=dig(ids),p=1,y=1)
    verify_ids(rec,ids)
    need(corrupt(ids,b'\1\0\1')==[5,11,5],'WRITE')
    bad('same-length','IDS',lambda:verify_ids(rec,[7,12,2]))
    bad('eos','CLEAN',lambda:verify_ids(rec,[7,11,3]))
    bad('mask','MASK',lambda:corrupt(ids,b'\1\2\1'))
    bad('base-param','PARAM',lambda:check_arch(names[1:]+['lm_head.weight'],41943040))
    bad('duplicate-param','MODULES',lambda:check_arch(names[1:]+[names[1]],41943040))
    bad('rank','COUNT',lambda:check_arch(names,1))
    rows=list(csv.DictReader((B/'steps.csv').read_text().splitlines()))
    bad('tail','BATCHES',lambda:schedule(docs,rows[:-1]))
    rows[0]['lines']=' '.join(reversed(rows[0]['lines'].split()))
    bad('order','ORDER',lambda:schedule(docs,rows))
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)
        for k,b in assemble(*orig).items():(p/k).write_bytes(b)
        bad('foreign-code','UPSTREAM',lambda:fr.upstream(p/'run.json'))
        result=subprocess.check_output([sys.executable,'-I','-B',str(HERE/'field_run.py'),'verify',tmp,ref,doc],cwd=tmp,text=True)
        need(result.strip()=='PUBLIC_OK 4864','COLD')
    oracle()
    bridge()
    print('PASS 228 steps / 3708 exposures / 114 synthetic bindings / cold public replay / LoRA finite difference + AdamW algebra')
    print('REJECT',len(failed),' '.join(failed))
if __name__=='__main__':test()
