"""One changed position decision, never a forced token. No keys or previous outputs."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(1,str(Path(__file__).resolve().parents[1]/'basediag'))
from run_local import stamp,sha,require


def snapshot(row,ban,path):
    a=np.asarray(row,dtype='<f4')
    require(a.shape==(155136,) and np.isfinite(a).all(),'ROW')
    b=a.tobytes()
    with path.open('xb') as f:
        f.write(b)
    x=a.copy()
    x[list(ban|{2})]=-np.inf
    j=int(x.argmax())
    return [sha(b),float(a[2]),j,float(x[j])]


def run(x0,forward,choose,decode,ban,folder):
    folder.mkdir(parents=True)
    start=len(x0)-96

    def evaluate(x,t,arm):
        z=forward(x)
        candidates=[]
        for q in range(start,start+96):
            if x[q]!=5:continue
            h,j=choose(z[q])
            row=z[q].float().cpu().numpy()
            info=snapshot(row,ban,folder/f'{arm}-{t}-{q-start}.f32')
            candidates.append([q-start,j,h.hex(),info])
        candidates.sort(key=lambda v:(float.fromhex(v[2]),v[0]))
        require(len(candidates)==65-t,'REMAINING')
        return candidates

    shared=evaluate(x0,49,'root')
    alt=next((v for v in shared if v[0]<8 and v[1]!=2),None)
    branch=shared[0][:2]==[16,2] and alt is not None
    def finish(arm,first):
        x=x0.copy()
        steps=[]
        for t in range(49,65):
            ranked=shared if t==49 else evaluate(x,t,arm)
            q,j=(first if t==49 else ranked[0])[:2]
            before=stamp(x)
            x[start+q]=j
            steps.append(dict(t=t,before=before,rank=None if t==49 else ranked,
                              write=[q,j],after=stamp(x)))
        tokens=x[start:]
        return dict(steps=steps,tokens=tokens,text=decode(tokens[:(tokens+[2]).index(2)]))
    natural=finish('natural',shared[0])
    early=finish('early',alt) if branch else None
    return dict(root=shared,natural=natural,early=early)
