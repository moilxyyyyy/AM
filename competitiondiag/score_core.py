"""Advisor only. Input to score must have passed public & independent trajectory checks."""
import json,sys
from pathlib import Path
from collections import defaultdict
from statistics import fmean
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'basediag'))
from audit import need,stamp,verify_one,read
FLAGS='wrong_topic omission invented stale fragment repeat'.split()
FOCUS=['target','rival','mixed','other','none','unclear']
def verify_trace(raw,c,original=None,tok=None,rows=None):
 need(verify_one(raw,'TRI',c,[0,1,2,6],tok,rows)==64,'COUNT')
 if rows is not None:need({p.name for p in rows.iterdir()}=={str(i)+'.f32' for i in range(1,65)} and all(p.is_file() and not p.is_symlink() for p in rows.iterdir()),'ROW_SET')
 if original is not None:
  need(all(raw[k]==original[k] for k in raw if k!='wall'),'DRIFT')
def legal(t,end):
 try:a=json.loads(t)
 except ValueError:return False
 return end<96 and isinstance(a,list) and len(a)==3 and all(isinstance(x,str) and x.strip() for x in (a[:2] if a[2] is None else a))
def measures(r,labels):
 y=r['tokens'][0];t=r['texts'][0];end=(y+[2]).index(2)
 bind=stamp([r['id'],'natural',y,t])
 need(bind in labels,'BINDING')
 z=labels[bind]
 need(set(z)==set(FLAGS+['binding','fact','reason','focus','supported_other']) and z['binding']==bind and
      z['fact'] in ['yes','partial','no','unclear'] and z['focus'] in FOCUS and type(z['reason'])==str and z['reason'].strip() and
      all(type(z[k])==bool for k in FLAGS+['supported_other']),'RUBRIC')
 hit=z['fact']=='yes'
 need(z['fragment']==(z['focus']=='none') and z['wrong_topic']==(z['focus'] in ('other','rival')) and
      (not z['supported_other'] or z['wrong_topic']) and (not z['fragment'] or z['fact']=='no') and
      (not z['wrong_topic'] or z['fact']=='no') and (not hit or (z['focus']=='target' and not any(z[k] for k in FLAGS if k!='repeat'))),'FLAGS')
 ok=legal(t,end)
 return dict(yes=hit,wide_p=hit or z['fact']=='partial',wide_u=hit or z['fact']=='unclear',
    target=z['focus']=='target',rival=z['focus']=='rival',mixed=z['focus']=='mixed',other=z['focus']=='other',
    supported_other=z['supported_other'],legal=ok,joint=ok and hit,end=end,short=end<8,**{k:z[k] for k in FLAGS})
def stats(values):
 bins=defaultdict(list)
 for s,x in values:bins[s].append(x)
 ids=sorted(bins);n=len(ids)
 a=np.array([fmean(bins[i]) for i in ids])
 draws=np.random.Generator(np.random.PCG64(2701)).integers(0,n,size=(10000,n))
 return dict(sources=dict(zip(map(str,ids),a.tolist())),mean=float(a.mean()),sign=[int(sum(a>0)),int(sum(a==0)),int(sum(a<0))],
   interval=np.quantile(a[draws].mean(1),[.025,.975],method='linear').tolist(),
   loo={str(i):float(np.delete(a,j).mean()) for j,i in enumerate(ids)} if n>1 else {})
def route(z,cut=.10):
 main=z['all']['yes']['delta']
 mean=lambda k,g='all':z[g][k]['delta']['mean']
 if mean('yes')<=0:return 'STOP_NEUTRAL'
 if (mean('yes')>=cut and main['sign'][0]>=4 and min(main['loo'].values())>0 and
     min(mean('yes',g) for g in ['no_overlap','no_shared','clean'])>0 and
     min(mean('wide_p'),mean('wide_u'))>0 and max(mean('invented'),mean('stale'))<=0):
  return 'REPLICATE_ONLY'
 return 'HOLD'
def score(pairs,raw,labels):
 lab={x['binding']:x for x in labels}
 ids=[k[y] for k in pairs for y in ['id','neutral']]
 need(len(set(ids))==len(lab)==len(labels)==len(raw)==96 and set(raw)==set(ids) and all(raw[i]['id']==i for i in raw),'COVERAGE')
 by=defaultdict(list);trans=[];used=set()
 for p in pairs:
  i,m=p['id'],p['neutral'];s=p['seq'];j=p['target']
  a,b=(measures(raw[q],lab) for q in (i,m))
  case=(s,j,p['kind'])
  need(case not in used,'KEY_DUP');used.add(case)
  if raw[i]['texts']==raw[m]['texts']:
   need(all(a[k]==b[k] for k in ('yes','wide_p','wide_u','target','wrong_topic','fragment')),'SAME_TARGET')
  rec=dict(id=i,neutral=m,seq=s,target=j,kind=p['kind'],original=a,changed=b)
  trans.append(rec)
  tags=['all',p['kind'],'short' if a['short'] else 'long','correction' if j=={4:0,7:1,12:1,14:0,20:0,23:0,25:1,33:1,35:1,42:0,45:1,50:1}[s] else 'other_goal']
  if s not in (33,50):tags.append('no_overlap')
  if s not in (4,7,20):tags.append('no_shared')
  if s not in (4,7,20,33,50):tags.append('clean')
  for t in tags:by[t].append((s,a,b))
 out={}
 for k,rows in by.items():
  out[k]={v:dict(totals=[sum(r[t][v] for r in rows) for t in [1,2]],
    levels=[stats((r[0],r[t][v]) for r in rows) for t in [1,2]],
    delta=stats((s,b[v]-a[v]) for s,a,b in rows)) for v in rows[0][1]}
 return dict(groups=out,rows=trans,decision=route(out),sensitivity=[route(out,t) for t in (.05,.15)],
    rescued=[x['id'] for x in trans if x['changed']['yes'] and not x['original']['yes']],
    damaged=[x['id'] for x in trans if x['original']['yes'] and not x['changed']['yes']])
