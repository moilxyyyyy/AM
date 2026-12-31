"""Fixed synthetic floating arrays only. No network, model or autograd."""
import math,random
import numpy as np
from audit import need
from packing import mask

def objective(z,y,active,p,group,chunk):
    # Tensor positions in one logical optimizer batch. Divide ONCE by all nonpadding tokens.
    valid=group>=0
    need(chunk>0 and valid.sum()>0 and not np.any(active & ~valid),'VALID')
    count=int(valid.sum())
    selected=np.flatnonzero(active)
    parts=[]
    for l in range(0,len(selected),chunk):
        i=selected[l:l+chunk]
        b=z[i].astype(np.float32)
        b-=b.max(axis=-1,keepdims=True)
        ce=np.log(np.exp(b).sum(axis=1))-b[np.arange(len(i)),y[i]]
        parts.extend(ce/p[i])
    return math.fsum(parts)/count
def oracle(z,y,active,p,group):
    loss=0.
    for i in range(len(y)):
        if group[i]<0 or not active[i]:continue
        a=z[i].astype(float);m=max(a)
        loss+=(m+math.log(math.fsum(math.exp(v-m) for v in a))-a[y[i]])/float(p[i])
    return loss/sum(int(i>=0) for i in group)
def verify():
    rng=np.random.default_rng(42)
    g=np.repeat([0,1,2,-1],[7,8,4,2])
    z=rng.normal(size=(21,13)).astype(np.float32)
    y=rng.integers(6,13,21); y[[6,14,18]]=2
    z[8,3]=1000
    u=np.array([.001,.45,.999,1.],dtype=np.float32)[g]
    active=np.zeros(21,bool);active[[0,3,6,8,12,16,18]]=True
    ref=oracle(z,y,active,u,g)
    def obs(Z=z,Y=y,M=active,P=u,G=g,K=3):
        return objective(Z,Y,M,P,G,K)
    def close(x):return math.isclose(x,ref,rel_tol=2e-6,abs_tol=1e-6)
    for k in (1,2,5,32):need(close(obs(K=k)),'CHUNK')
    need(obs(M=active&False)==0,'ZERO')
    need(close(obs(Z=np.where(active[:,None],z,1e5))),'INACTIVE')
    need(close(obs(Z=z[:19],Y=y[:19],M=active[:19],P=u[:19],G=g[:19])),'PAD')
    for value in (obs(Y=np.roll(y,-1)),obs(P=np.ones_like(u)),obs(M=active&(y!=2)),
                  obs(M=active&(np.arange(21)>1)),obs()*19/active.sum()):
        need(not close(value),'NEGATIVE_CONTROL')
    r=random.Random(7)
    masked=0
    for j in range(1024):
        p,f=mask(127,r);masked+=sum(f)
        need(.001<=p<1 and len(f)==127,'NOISE')
    need(.45<masked/(127*1024)<.55,'RATE')
    return 'PASS'
if __name__=='__main__':print(verify())
