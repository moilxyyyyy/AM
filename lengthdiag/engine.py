"""Single unshifted mask canvas. No reference text or historical predictions."""
import numpy as np
from run_local import stamp,sha,require

def evidence_row(row,ban,path):
    a=np.array(row,dtype='<f4',copy=True)
    require(a.shape==(155136,) and np.isfinite(a).all(),'LOGITS')
    buf=a.tobytes()
    with path.open('xb') as f:f.write(buf)
    a[list(ban|{2})]=-np.inf
    j=int(a.argmax())
    return [sha(buf),float(row[2]),j,float(a[j])]

def generate(c,mode,forward,choose,decode,ban,folder):
    folder.mkdir(parents=True)
    x=c['prefix']+c['headers'][0]
    start=len(x)
    x+=[5]*96
    rounds=[]
    probe=None
    for t in range(1,65):
        free=[q for q in range(start,start+96) if x[q]==5]
        k=(len(free)+64-t)//(65-t)
        z=forward(x)
        ranked=[]
        for q in free:
            h,j=choose(z[q])
            ranked.append([q,j,h.hex()])
        ranked.sort(key=lambda a:(float.fromhex(a[2]),a[0]))
        if mode=='natural' and t==57:
            changed=x.copy()
            for q in range(start+8,start+17):
                if x[q]==2:changed[q]=5
            other=forward(changed)
            pairs=[]
            for q in free:
                if q<start+8:
                    pairs.append([q]+[evidence_row(y[q].float().cpu().numpy(),ban,folder/f'p-{q}-{n}.f32')
                                       for n,y in enumerate((z,other))])
            probe=dict(before=stamp(x),after=stamp(changed),pairs=pairs)
            del other
        commits=[]
        before=stamp(x)
        for q,j,_ in ranked[:k]:
            info=evidence_row(z[q].float().cpu().numpy(),ban,folder/f'{q}.f32')
            write=info[2] if mode=='floor' and q-start<8 and j==2 else j
            commits.append([q,write,info])
            x[q]=write
        del z
        rounds.append(dict(t=t,before=before,rank=ranked,write=commits,after=stamp(x)))
    ids=x[start:]
    return dict(rounds=rounds,probe=probe,tokens=ids,text=decode(ids[:ids.index(2)] if 2 in ids else ids))
