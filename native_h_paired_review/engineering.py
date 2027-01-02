"""Reconstruct from 0B batches, source lengths and the two published runs. Stdlib only."""
from pathlib import Path
import hashlib,random,csv,json,math
from collections import Counter
assert __debug__
D=Path(__file__).resolve().parent
R=D.parent
E=R/'experiment_artifacts'
P=E/'native_h_preflight'
O=E/'native_h1'
N=E/'native_h_paired'
def jl(p):return [json.loads(z) for z in p.read_bytes().splitlines()]
def wire(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def dig(x):return sha(wire(x))
def rows(p):return list(csv.DictReader(p.open()))
def run():
 for root,lock in [(N,'bfb05c77f0828d83c9df7ae951f212d67cf8664ebd8f87d8b758413b220065b0'),(O,'4b2fc1847e4634e12348edfbf1dd53a1cb29d372cc355094e0ce440d34e8c868')]:
  m=root/'MANIFEST.sha256'
  assert sha(m.read_bytes())==lock
  for line in m.read_text().splitlines():
   a,b=line.split('  ')
   assert sha((root/b).read_bytes())==a
 a,b=[json.loads((r/'run.json').read_bytes()) for r in (O,N)]
 assert b['ref']==b['doc']=='ae8d89b348b17ea161d12c4279efa7578bc01372'
 assert all(a[k]==b[k] for k in ('frozen','initial','settings','versions','generator'))
 assert a['adapter']==b['old_adapter']!=b['adapter']
 old=jl(E/'native_h0/lengths.jsonl')
 new=sum([jl(P/f'lengths{i}.jsonl') for i in range(3)],[])
 assert len(new)==309 and len(old)==366 and sum(x==y for x,y in zip(old,new))==36
 log=jl(N/'steps.jsonl')
 prior=jl(O/'steps.jsonl')
 plan=rows(R/'native_h0b/steps.csv')
 assert len(plan)==len(prior)==len(log)==228
 tape=[];starts=[];counts=Counter();mass=Counter();matched=0
 for e in range(12):
  order=list(range(1,310));random.Random(42+e).shuffle(order)
  rng=random.Random(2000042+e);ext=random.Random(3000042+e)
  for j in range(19):
   t=e*19+j
   row=log[t];ids=list(map(int,plan[t]['lines'].split()))
   assert order[:len(ids)]==ids
   del order[:len(ids)]
   B=sum(new[i-1]['p']+new[i-1]['y']+1 for i in ids)
   assert row['tokens']==B!=prior[t]['tokens'] and prior[t]['tokens']==int(plan[t]['tokens'])
   assert row['rate']==prior[t]['rate']==round(5e-5*((t+1)/12 if t<12 else (1+math.cos(math.pi*(t-11)/217))/2),15).hex()
   batch=Counter();ot=[]
   for i in ids:
    x,y=old[i-1],new[i-1]
    assert all(x[k]==y[k] for k in ['prefix','uid','p'])
    p=x['p'];q=.001+.999*rng.random()
    def take(g,k):return bytes(g.random()<q for _ in range(k))
    prompt=take(rng,p);orig=take(rng,x['y']);end=take(rng,1)
    ans=orig[:y['y']]+take(ext,y['y']-x['y'])
    before=prompt+orig+end;after=prompt+ans+end
    matched+=int(before==after and x==y)
    for z,out in ((before,ot),(after,tape)):
     out.append([e+1,j+1,i,q.hex(),sha(z)])
    starts.append(['train',len(tape),t+1,i])
    for k,m in zip(['prompt','answer','eos'],[prompt,ans,end]):
     batch[k]+=sum(m);mass[k]+=sum(m)/(q*B)
    batch.update(micros=1,exposures=1,signal=int(any(ans)),empty=int(not any(after)),all_answer=int(all(ans)),both=int(any(ans) and end[0]),tokens=len(after))
   assert row['layout']==dig(tape[-len(ids):]) and prior[t]['layout']==dig(ot)
   assert all(row[k]==v for k,v in batch.items()) and row['t']==t+1 and min(row['loss_e6'],row['norm_e6'])>0
   counts+=batch
  assert not order
 assert matched==432 and dig(tape)==b['noise'] and len(tape)==b['train_count']==3708 and counts['tokens']==b['train_tokens']==14433636
 assert log[-1]['checkpoint']==b['adapter'] and len({s['checkpoint'] for s in log if s['checkpoint']})==13
 h=[x for x in jl(O/'bindings.jsonl') if x['arm']=='INTACT']
 hist=R/'gmem_research/audits/native_h1/advisor/judgments.jsonl'
 assert sha(hist.read_bytes())=='c546f583f788e411c12af1fd5f4575878db329439234061093a0eafe49a868a2'
 decisions={x['key']:x for x in jl(hist)}
 q={x['key']:x for x in jl(N/'queue.jsonl')}
 assert dig(h)==b['history'] and len(h)==len(q)==57
 n=positions=0
 for i,(u,v,d) in enumerate(zip(h,jl(N/'bindings.jsonl'),old[309:],strict=True),1):
  assert u['seq']==v['seq']==i==decisions[u['key']]['seq'] and v['control']==dig(u)
  assert all(u[k]==v[k]==d[k] for k in ['uid','prefix']) and v['model']==b['adapter'] and u['model']==a['adapter']
  item=q.pop(v['key'])
  assert item['seq']==i and dig(item)==v['queue_digest'] and item['capped']!=v['eos']
  c=v['calls'];assert c in range(32,641,32) and (v['eos'] or c==640)
  assert v['tokens']==sum(32*(d['p']+m) for m in range(32,c+1,32))
  positions+=v['tokens']
  for z in range(1,c+1):
   n+=1;starts.append(['eval',n,'PAIRED',i,z])
 assert not q and sha(b''.join(wire(x)+b'\n' for x in starts))==b['starts']
 assert n==b['eval_count']<=36480 and positions==b['eval_tokens']<=150801920 and b['eval_s']<28800 and b['training_s']<21600
 return dict(counts=dict(counts),paired_full_unchanged=matched,ppm={k:round(v*1e6/sum(mass.values())) for k,v in mass.items()},B_range=[f(x['tokens'] for x in log) for f in (min,max)],control=len(h),eval_calls=n,positions=positions,total=len(starts),seconds=[b['training_s'],b['eval_s']],independent_private_replay=False)
if __name__=='__main__':print(json.dumps(run(),indent=2))
