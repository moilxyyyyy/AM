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

from score import analyze
if __name__=='__main__':
    if len(sys.argv)==1:out=historical()
    else:
        need(len(sys.argv) in (3,4),'ARGS')
        out=analyze(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]) if len(sys.argv)==4 else None)
    print(json.dumps(out,ensure_ascii=False,allow_nan=False))
