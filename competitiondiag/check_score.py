"""Second, advisor-only calculation. No imports from the production scorer or planner."""
import json,hashlib,math
from collections import defaultdict
import numpy as np
def require(ok):
 if not ok:raise ValueError('SCORE_MISMATCH')
def check(pairs,raw,labels,result):
 votes={x['binding']:x for x in labels}
 require(len(pairs)==48 and len(votes)==len(labels)==len(raw)==96)
 def summary(points):
  bins=defaultdict(list)
  for i,x in points:bins[i].append(float(x))
  keys=sorted(bins);v=[sum(bins[k])/len(bins[k]) for k in keys];n=len(v)
  boot=np.random.default_rng(2701).choice(v,size=(10000,n))
  loo={str(i):sum(v[:j]+v[j+1:])/(n-1) for j,i in enumerate(keys)} if n>1 else {}
  return dict(sources=dict(zip(map(str,keys),v)),mean=sum(v)/n,sign=[sum(x>0 for x in v),v.count(0),sum(x<0 for x in v)],
   interval=np.percentile(boot.sum(1)/n,[2.5,97.5]).tolist(),loo=loo)
 tasks=[];gains=[];losses=[];sets=defaultdict(list)
 for pair in pairs:
  i=pair['id'];j=pair['neutral'];n=pair['seq'];u=pair['target']
  rr=[]
  for rid in (i,j):
   rec=raw[rid];require(rid==rec['id'])
   y,=rec['tokens'];txt,=rec['texts']
   payload=json.dumps([rid,'natural',y,txt],ensure_ascii=False,separators=(',',':')).encode()
   lab=votes.pop(hashlib.sha256(payload).hexdigest())
   end=next((k for k,tok in enumerate(y) if tok==2),96)
   try:
    a=json.loads(txt)
    legal=isinstance(a,list) and len(a)==3 and end<96 and all((isinstance(w,str) and len(w.strip())>0) or (k==2 and w is None) for k,w in enumerate(a))
   except ValueError:legal=False
   yes=lab['fact']=='yes'
   rr.append(dict(yes=yes,wide_p=yes or lab['fact']=='partial',wide_u=yes or lab['fact']=='unclear',
      **{q:lab['focus']==q for q in ['target','rival','other','mixed']},
      **{q:lab[q] for q in 'supported_other wrong_topic omission invented stale fragment repeat'.split()},
      legal=legal,joint=legal and yes,end=end,short=end<8))
  a,b=rr
  if a['yes']!=b['yes']:(gains if b['yes'] else losses).append(i)
  tasks.append(dict(id=i,neutral=j,seq=n,target=u,kind=pair['kind'],original=a,changed=b))
  co=(n,u) in {(4,0),(7,1),(12,1),(14,0),(20,0),(23,0),(25,1),(33,1),(35,1),(42,0),(45,1),(50,1)}
  for name in ['all',pair['kind'],'correction' if co else 'other_goal','short' if a['end']<8 else 'long']:
   sets[name].append((n,a,b))
  for name,drop in [('clean',{4,7,20,33,50}),('no_overlap',{33,50}),('no_shared',{4,7,20})]:
   if n not in drop:sets[name].append((n,a,b))
 require(not votes)
 groups={}
 for name,rows in sets.items():
  groups[name]={}
  for k in rows[0][1]:
   left=[(s,a[k]) for s,a,b in rows];right=[(s,b[k]) for s,a,b in rows]
   groups[name][k]=dict(totals=[sum(v for s,v in side) for side in [left,right]],levels=[summary(left),summary(right)],delta=summary([(s,int(b[k])-int(a[k])) for s,a,b in rows]))
 def policy(t):
  g=groups['all'];ys=g['yes']['delta']['sources'];d=(len(gains)-len(losses))/48
  if d<=0:return 'STOP_NEUTRAL'
  if d<t or sum(x>0 for x in ys.values())<4 or sum(ys.values())<=max(ys.values()):return 'HOLD'
  if any(groups[q]['yes']['delta']['mean']<=0 for q in ['no_shared','no_overlap','clean']):return 'HOLD'
  if any(g[q]['totals'][1]>g[q]['totals'][0] for q in ['invented','stale']):return 'HOLD'
  if any(g[q]['totals'][1]<=g[q]['totals'][0] for q in ['wide_u','wide_p']):return 'HOLD'
  return 'REPLICATE_ONLY'
 def compare(a,b):
  if isinstance(a,dict):
   require(isinstance(b,dict) and a.keys()==b.keys())
   for k in a:compare(a[k],b[k])
  elif isinstance(a,list):
   require(isinstance(b,list) and len(a)==len(b))
   for x,y in zip(a,b):compare(x,y)
  elif isinstance(a,float):require(type(b)==float and math.isclose(a,b,abs_tol=1e-10,rel_tol=1e-12))
  else:require(type(a)==type(b) and a==b)
 compare(dict(groups=groups,rows=tasks,rescued=gains,damaged=losses,decision=policy(.10),sensitivity=[policy(.05),policy(.15)]),result)
