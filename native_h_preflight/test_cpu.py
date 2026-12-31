"""No installed tokenizer needed. Temporary schedule fixtures are never field observations."""
import copy,json,tempfile,sys,subprocess,math,random
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import preflight as P
from preflight import L,need,wire,sha
failures=[]
def reject(name,why,fn):
    try:fn()
    except ValueError as e:
        if str(e)!=why:raise
        failures.append(name)
        return
    raise AssertionError(name)
class Tiny:
    # Separate UTF-8 byte IDs, a single terminal and an optional broken template.
    bos_token_id=None
    eos_token_id=2
    eos_token='[stop]'
    all_special_ids=[2,5]
    all_special_tokens=['[stop]']
    def __init__(self,mode='ok'):self.mode=mode
    def __len__(self):return 300
    def encode(self,s,**kw):
        if s.endswith('[stop]'):return self.encode(s[:-6])+[2]
        return [n+8 for n in s.encode()]
    def decode(self,ids,**kw):
        if ids[-1]==2:return self.decode(ids[:-1])+'[stop]'
        return bytes(n-8 for n in ids).decode()+('?' if self.mode=='baddecode' else '')
    def apply_chat_template(self,m,tokenize,add_generation_prompt):
        s='^'+m[0]['content']+'#'
        if not add_generation_prompt:s+=m[1]['content']+self.eos_token*int(self.mode!='noeos')
        return self.encode(s)+([9] if self.mode=='wrongprefix' else []) if tokenize else s
def objective():
    import numpy as np
    import loss
    need(loss.verify()=='PASS','LOSS')
    # Unequal micros, partial last chunk, blank middle micro, p/answer/EOS; no gradients from a model.
    rng=np.random.default_rng(310)
    lengths=[9,4,137]
    B=sum(lengths)
    z=rng.normal(size=(B,12))
    y=rng.integers(6,12,B)
    g=np.repeat([0,1,2],lengths)
    m=np.ones(B,dtype=bool)
    m[1:3]=False
    m[g==1]=False
    y[[8,12,-1]]=2
    p=np.array([.021,.49,.85])[g]
    def ce(U):
        parts=[]
        for j in range(3):
            sel=np.where((g==j)&m)[0]
            for k in range(0,len(sel),128):
                ix=sel[k:k+128]
                parts.append(np.sum(np.logaddexp.reduce(U[ix],axis=1)-U[ix,y[ix]])/(p[ix[0]]*B))
        return math.fsum(parts)
    a=loss.oracle(z,y,m,p,g)
    need(abs(a-ce(z))<1e-10 and abs(a-loss.objective(z,y,m,p,g,128))<1e-5,'REDUCE')
    grad=np.exp(z)/np.exp(z).sum(1,keepdims=True)
    grad[np.arange(B),y]-=1
    grad*=m[:,None]/(B*p[:,None])
    delta=rng.normal(size=z.shape)
    fd=(ce(z+delta*1e-5)-ce(z-delta*1e-5))/2e-5
    need(abs((grad*delta).sum()-fd)<1e-7 and not np.any(grad[g==1]),'DIRECTION')
    for wrong in [a*B/m.sum(),a/3,a*B/(B-4),a*B/65536,loss.oracle(z,np.roll(y,1),m,p,g),
                  loss.oracle(z,y,m&(y!=2),p,g),loss.oracle(z,y,m,np.ones_like(p),g)]:
        need(abs(a-wrong)>1e-5,'NEGATIVE_LOSS')
def fixture(rows,old):
    x=copy.deepcopy(old)
    for i,((a,b),r) in enumerate(zip(rows,x)):
        if a['y']!=b['y']:
            r['y']=max(1,r['y']+(-11 if i%2 else 7))
            r['seq']=L.digest(['fake',i])
            r['target']=L.digest(['fake-answer',i])
    return x
def start():
    inputs=P.sources()
    rows,old,base,meta=inputs
    objective()
    import contract
    r=dict(x={'N':['a<b>']},uid='fixture',cap=8192,y=[['填[stop]','a',None]])
    tok=Tiny()
    h,ids=P.material(tok,meta,r)
    need(h['inline'] and h['template_exact'] and h['template_text'] and ids[-1]==2,'TOKEN')
    need(list(P.pair(tok,meta,[(r,r)],[h]))==[h],'MOCK')
    need(not P.material(Tiny('noeos'),meta,r)[0]['template_exact'],'EOS_CHECK')
    reject('template','PREFIX',lambda:P.material(Tiny('wrongprefix'),meta,r))
    reject('roundtrip','ANSWER_DECODE',lambda:P.material(Tiny('baddecode'),meta,r))
    reject('old-hash','REFERENCE',lambda:list(P.pair(tok,meta,[(r,r)],[dict(h,seq='a'*64)])))
    reject('equal-length','IDS',lambda:contract.verify_ids(h,[ids[0]+1]+ids[1:]))
    reject('embedded-eos','CLEAN',lambda:contract.verify_ids(h,ids[:-2]+[2,2]))
    reject('no-eos','CLEAN',lambda:contract.verify_ids(h,ids[:-1]+[7]))
    reject('mask-id','CLEAN',lambda:contract.verify_ids(h,[5]+ids[1:]))
    need(L.groups([0,1,2],[35000,10000,35000])==[[0],[1,2]],'TIE')
    # Exercise both real prompt constructions for every source, with byte IDs, never report these as tokens.
    for a,b in rows:
        orig,_=P.material(tok,meta,a)
        z=next(P.pair(tok,meta,[(a,b)],[orig]))
        need(z['template_exact'] and z['inline'] and z['template_text'],'ALL_TEMPLATE_FIXTURES')
    docs=fixture(rows,old)
    ref,doc='a'*40,'b'*40
    env=P.meta(ref,doc,['3.11.18','4.57.0','0.22.2','2.4.6'])
    def build(x):
        return P.package({**P.records(x,env),**P.report(rows,old,base,x)})
    valid=build(docs)
    s=json.loads(valid['comparison.json'])
    need(not s['issues'] and len(valid)==12,'FIXTURE')
    a=s['schedules']
    need(a['dynamic']['shift']['moved']>0 and a['fixed']['shift']['same_batch']==228 and
         a['dynamic']['shift']['q_equal']<3708 and a['paired']['shift']['q_equal']==3708 and
         a['paired']['shift']['same_B']<228 and a['paired']['totals']['prompt']==7019654,'SENSITIVITY')
    need(a['old']['inverse_q_ppm']==[968814,30924,261] and a['old']['normalized_ppm']==[968794,30945,262],'PPM')
    i=next(j for j,(x,y) in enumerate(rows) if x['y']!=y['y'])
    c=next(j for j,(x,y) in enumerate(rows) if x['y']==y['y'])
    def damaged(why,label,idx=i,**patch):
        z=docs[:]
        z[idx]=dict(z[idx],**patch)
        # Fresh manifest and runtime hash before every negative public test.
        blobs=P.package(P.records(z,env))
        reject(label,why,lambda:P.parse(blobs,ref,doc,rows,old))
    damaged('IDENTITY','uid',uid=old[i+1]['uid'])
    damaged('IDENTITY','split',part='dev')
    damaged('IDENTITY','field',private='oops')
    damaged('LENGTH','bool',p=True)
    damaged('LENGTH','length',p=old[i]['p']+1)
    damaged('PREFIX','prefix',prefix='0'*64)
    damaged('HASH','badsha',target='1')
    damaged('FITS','capacity',y=640)
    damaged('FLAGS','flagtype',inline=1)
    damaged('CHANGED','old-answer',target=old[i]['target'])
    damaged('CONTROL','control',c,seq='1'*64)
    reject('gap','COUNT',lambda:P.parse(P.package(P.records(docs[:-1],env)),ref,doc,rows,old))
    reject('runtime','CANONICAL',lambda:P.parse(valid,doc,ref,rows,old))
    reject('env','VERSIONS',lambda:P.meta(ref,doc,['3.11.2','4.58.0','0.22.2','2.4.6']))
    z=copy.deepcopy(docs)
    z[i].update(y=639,fits=True)
    P.validate(rows,old,z)
    need(not P.findings(rows,z),'LIMIT')
    z[i].update(y=640,fits=False,inline=False)
    hold=build(z)
    need(json.loads(hold['comparison.json'])['issues']=={'ANSWER':[i+1],'TEMPLATE':[i+1]} and len(hold)==6,'HOLD')
    for key in ('template_text','inline','template_exact'):
        z[i]=dict(docs[i],**{key:False})
        need(P.findings(rows,z)=={'TEMPLATE':[i+1]},key)
    reject('extra','REPLAY',lambda:P.verify(P.package({**P.records(copy.deepcopy(z),env),'extra':b'1'}),ref,doc,inputs))
    draw=L.stream(old,docs,False)[0]
    order=list(draw)
    cuts=L.groups(order,[r['p']+r['y']+1 for r in docs])
    def check(groups):L.oracle(0,groups,docs,old,draw,'dynamic')
    reject('last','UPDATES',lambda:check([order]))
    bad=copy.deepcopy(cuts)
    bad[1].insert(0,bad[0].pop())
    reject('boundary','CUT',lambda:check(bad))
    bad[0].reverse()
    reject('order','ORDER',lambda:check(bad))
    q,m=draw[order[0]]
    draw[order[0]]=q,m[:-1]+bytes([1-m[-1]])
    reject('eos_mask','NOISE',lambda:check(cuts))
    draw[order[0]]=q/2,m
    reject('q','NOISE',lambda:check(cuts))
    tiny=[[{0:(.5,b'\1\0\1')}]]
    def red(B,a,w):
        L.audit_loss([dict(p=1)],tiny[0],[dict(epoch=1,lines='1',tokens=B,micros=1,prompt=1,answer=a,eos=1)],w)
    reject('denominator','DENOM',lambda:red(2,0,[]))
    reject('region','PARTS',lambda:red(3,1,[]))
    reject('weights','WEIGHT',lambda:red(3,0,[[1,0,1]]))
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        out=tmp/'out'
        out.mkdir()
        for k,v in valid.items():(out/k).write_bytes(v)
        for mod in ['field','contract','audit','layout','materialize','preflight']:(tmp/(mod+'.py')).write_text('raise Exception()')
        cmd=[sys.executable,'-I','-B',str(D/'preflight.py'),'verify','out',ref,doc]
        subprocess.run(cmd,cwd=tmp,check=True,capture_output=True)
        (out/'extra').write_bytes(b'X')
        reject('filesystem','FILES',lambda:P.read_dir(out))
        raw={k:v for k,v in valid.items() if k!='MANIFEST.sha256'}
        raw['dynamic_steps.csv']=raw['dynamic_steps.csv'].replace(b'epoch',b'epOch')
        raw['comparison.json']=raw['comparison.json'].replace(b'3708',b'3709')
        reject('rehashed_summary_steps','REPLAY',lambda:P.verify(P.package(raw),ref,doc,inputs))
    print('CPU only | historical 309 x 12, 228 updates, step/coverage bytes, actual published schedule, inverse-q and normalized weights PASS')
    print('SYNTHETIC only | layout shift, paired noise, 639/640, HOLD, CE/directional derivative, cold public CLI PASS')
    print(len(failures),'rejections:',*failures)
    print('No actual revised token lengths. forwards=0')
if __name__=='__main__':start()
