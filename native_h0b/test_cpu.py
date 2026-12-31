"""Synthetic attention algebra and same-position loss. No model or autograd."""
import sys, json, math, copy, hashlib
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan,bind,replay
from bind import check,D,h

def close(a,b,reason):
    check(np.allclose(a,b,rtol=1e-10,atol=1e-11),reason)
def soft(q,k,v,allowed):
    x=q@k.T/2
    x=np.where(allowed,x,-np.inf)
    w=np.exp(x-x.max(1,keepdims=True))
    return (w/w.sum(1,keepdims=True))@v
def fixture():
    g=np.array([0]*7+[1]*3+[2]*5+[-1]*2)
    pos=np.r_[0:7,0:3,0:5,-1,-1]
    allowed=(g[:,None]==g)&(g>=0)
    y=np.array([6,7,8,9,6,10,2,9,7,2,6,8,8,8,2,0,0])
    mask=np.zeros(17,bool)
    mask[[0,1,4,6,7,8,13]]=True
    prob=np.array([.32]*7+[.87]*3+[.07]*5+[1]*2)
    return dict(pos=pos,allowed=allowed,y=y,mask=mask,prob=prob,
                denom=[15]*3,ids=np.where(mask,5,y))
def arrays(d):
    return {k:np.array(v) for k,v in d.items()}
def attention(d):
    rng=np.random.default_rng(43)
    q,k,v=rng.normal(size=(3,17,4))
    # Each microbatch has fresh positions and no shared state.
    spans=[slice(0,7),slice(7,10),slice(10,15)]
    local=[]
    for s in spans:
        n=s.stop-s.start
        pos=np.arange(n)[:,None]
        close(d['pos'][s],pos[:,0],'position')
        local.append(soft(q[s]+pos/5,k[s]-pos/7,v[s],np.ones((n,n),bool)))
    t=d['pos'][:,None]
    def combined(value):
        return soft(q[:15]+t[:15]/5,k-t/7,value,d['allowed'][:15])
    out=combined(v)
    close(out,np.vstack(local),'isolation')
    for s in spans+[slice(15,17)]:
        other=np.ones(17,bool)
        other[s]=False
        alt=v.copy()
        alt[s]+=1e4
        close(out[other[:15]],combined(alt)[other[:15]],'interference')
    check(not d['allowed'][15:].any(),'pad query')
def objective(d,z,chunk):
    active=d['mask']
    check(not active[15:].any(),'mask padding')
    check(np.array_equal(d['ids'],np.where(active,5,d['y'])),'write')
    check(all(d['y'][i]==2 for i in [6,9,14]) and not np.any(d['y'][:15]==5),'clean')
    loss=0.
    grad=np.zeros_like(z)
    for j,(a,b) in enumerate([(0,7),(7,10),(10,15)]):
        for offset in range(a,b,chunk):
            idx=np.arange(offset,min(offset+chunk,b))
            idx=idx[active[idx]]
            if not len(idx):continue
            w=z[idx]-z[idx].max(1,keepdims=True)
            e=np.exp(w)
            norm=e.sum(1)
            target=d['y'][idx]
            denom=d['prob'][idx]*d['denom'][j]
            loss+=sum((np.log(norm)-w[np.arange(len(idx)),target])/denom)
            grad[idx]=e/norm[:,None]
            grad[idx,target]-=1
            grad[idx]/=denom[:,None]
    return loss,grad
def verify(d):
    attention(d)
    rng=np.random.default_rng(42)
    z=rng.normal(size=(17,12))
    z[0,7]=110.
    def oracle(a):
        terms=[]
        for i,y,p in [(0,6,.32),(1,7,.32),(4,6,.32),(6,2,.32),(7,9,.87),(8,7,.87),(13,8,.07)]:
            terms.append((math.log(math.fsum(math.exp(v) for v in a[i]))-a[i,y])/p)
        return math.fsum(terms)/15
    for chunk in [1,3,17]:
        loss,grad=objective(d,z,chunk)
        close(loss,oracle(z),'loss')
        for vec in [rng.normal(size=z.shape),np.eye(17,12)]:
            step=1e-5
            slope=(oracle(z+vec*step)-oracle(z-vec*step))/(2*step)
            check(abs((grad*vec).sum()-slope)<1e-8,'direction')
    empty=copy.deepcopy(d)
    empty['mask'][:]=False
    empty['ids']=d['y'].copy()
    l,g=objective(empty,z,3)
    check(l==0 and not g.any(),'empty')
def envelope(obj):
    body=plan.wire(obj)
    return body,h(body)
def unpack(pair):
    body,tag=pair
    check(h(body)==tag,'outer')
    return json.loads(body)
def tests():
    ok=[]
    def reject(name,reason,obj,call):
        try:call(unpack(envelope(obj)))
        except ValueError as e:
            check(str(e)==reason,(name,str(e)))
            ok.append(name)
        else:raise AssertionError(name)
    valid=fixture()
    verify(valid)
    for name,key,index,value,reason in [
        ('cross','allowed',(0,7),True,'isolation'),('causal','allowed',(0,6),False,'isolation'),
        ('pad-key','allowed',(8,16),True,'isolation'),('pad-query','allowed',(16,0),True,'pad query'),
        ('position-carry','pos',7,7,'position'),('offset','pos',12,1,'position'),
        ('padding','mask',16,True,'mask padding'),('write','ids',1,7,'write'),
        ('clean-eos','y',6,3,'clean'),('target-shift','y',1,8,'loss'),
        ('inv-p','prob',0,1.,'loss'),('per-sample-mean','denom',slice(None),[21,9,15],'loss'),
        ('include-pad','denom',slice(None),[17]*3,'loss'),('masked-mean','denom',slice(None),[7]*3,'loss'),
        ('divide-GAS-again','denom',slice(None),[45]*3,'loss')]:
        bad=fixture()
        bad[key][index]=value
        reject(name,reason,{k:np.asarray(v).tolist() for k,v in bad.items()},lambda a:verify(arrays(a)))
    for name,idx in [('drop-prompt',0),('drop-body',4),('drop-eos',6)]:
        bad=fixture()
        bad['mask'][idx]=False
        bad['ids'][idx]=bad['y'][idx]
        reject(name,'loss',{k:np.asarray(v).tolist() for k,v in bad.items()},lambda a:verify(arrays(a)))
    inputs=[replay.rows(D/'steps.csv'),replay.rows(D/'coverage.csv'),json.loads((D/'summary.json').read_text()),replay.rows(D/'panel.csv')]
    for name,idx,key,val,reason in [('step-size',0,'tokens','65536','batch'),('swap',0,'lines',' '.join(reversed(inputs[0][0]['lines'].split())),'order'),
                                    ('same-length-role',0,'answer','1024','step counts'),('drop-tail',0,None,None,'size'),
                                    ('source-count',1,'answer','0','source counts'),('panel-vote',3,'semantic','REMOVE','panel')]:
        a=copy.deepcopy(inputs)
        if key:a[idx][0][key]=val
        else:a[idx].pop()
        reject(name,reason,a,lambda x:replay.audit(*x))
    _,todo,dev,_=bind.data()
    labels=replay.rows(D/'judgments.tsv','\t')
    for key,value,reason in [('row_key',labels[1]['row_key'],'identity'),('vote','D','vote'),('evidence','N999','turn')]:
        bad=copy.deepcopy(labels)
        bad[0][key]=value
        reject(key,reason,bad,lambda x:bind.validate(x,todo,dev))
    print('PASS CPU algebra, isolation, position, CE/p, directional differences, empty mask')
    print('REJECT',len(ok),' '.join(ok))
if __name__=='__main__':tests()
