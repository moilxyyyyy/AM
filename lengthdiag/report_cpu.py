"""CPU measurements. No semantic labels inferred from the generated strings."""
from inspect_run import *
import collections,sys

def historical():
    out=[]
    for k in lines(P/'free/panel/key.jsonl'):
        r=read(P/'free/TRI'/(k['id']+'.json'))
        a=r['spans'][0][0]
        ids=r['tokens'][0]
        v.verify_one(r,'TRI',next(x for x in read(P/'free/TRI/plan.json')['rows'] if x['id']==r['id']),[0,1,2,6])
        writes={q-a:s['t'] for s in r['trace'] for q,j in s['commits']}
        eos=[q for q,x in enumerate(ids) if x==2]
        out.append(dict(**k,end=min(eos,default=96),end_round=writes.get(min(eos,default=96)),
           left=[min([q for q in eos if writes[q]<=t],default=96) for t in range(1,65)],
           early=[[q-a,j,h,s['t']] for s in r['trace'] for q,j,h in s['rank'] if q<a+8]))
    return out

def analyze(w):
    validate(w,'evidence-rest')
    free=[]
    for k in lines(P/'free/panel/key.jsonl'):
        r=read(w/'length/TRI'/(k['id']+'.json'))
        original=read(P/'free/TRI'/(k['id']+'.json'))
        off=original['spans'][0][0]
        def end(m):
            tokens=r[m]['tokens']
            return tokens.index(2) if 2 in tokens else 96
        def gap(x):return x[1]-x[3]
        u=r['natural']['probe']
        free.append(dict(**k,same_old=r['natural']['tokens']==original['tokens'][0],
              natural=end('natural'),floor=end('floor'),probe_changed=u['before']!=u['after'],
              probe=[[q-off,gap(a),gap(b)] for q,a,b in u['pairs']],
              edits=[[s['t'],q-off,j,gap(info)] for s in r['floor']['rounds'] for z,(q,j,info)
                     in zip(s['rank'],s['write']) if z[1]!=j]))
    trials=[]
    key=[k for k in lines(P/'choice/panel/key.jsonl') if k['kind']=='within']
    targets=[(4,0),(7,1),(12,1),(14,0),(20,0),(23,0),(25,1),(33,1),(35,1),(42,0),(45,1),(50,1)]
    for a in arms('evidence'):
        for n,b in enumerate(lines(w/'evidence/input.jsonl')):
            if n<16:
                k=lines(P/'choice/panel/key.jsonl')[-16+n]
                view='toy'
            else:
                i,j=targets[(n-16)//24]
                k=next(x for x in key if (x['seq'],x['target'],x['rotation'])==(i,j,(n-16)%24//6))
                view=['full+','full-','empty+','empty-','other+','other-'][(n-16)%6]
            r=read(w/'evidence'/a/(b['id']+'.json'))
            z=k['order'][r['winner']] if r['ties']==1 else -1
            trials.append(dict(arm=a,seq=k['seq'],target=k['target'],view=view,rotation=k['rotation'],
                       pick=z,correct=z==(0 if view in ('toy','full+','full-') else 3),id=b['id']))
    return dict(free=free,trials=trials)
if __name__=='__main__':
    out=historical() if len(sys.argv)==1 else analyze(Path(sys.argv[1]))
    print(json.dumps(out,separators=(',',':')))
