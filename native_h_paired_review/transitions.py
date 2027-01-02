"""Independent check of paired transitions from raw vote columns and original plans."""
from pathlib import Path
import json,csv,hashlib
from fractions import Fraction as F
from collections import Counter
assert __debug__
D=Path(__file__).resolve().parent
R=D.parent
load=lambda f:json.loads(f.read_text())
lines=lambda f:list(map(json.loads,f.read_text().splitlines()))
pan=list(csv.DictReader((R/'native_h0b/panel.csv').open()))
src=lines(R/load(R/'native_h0/inputs.json')['dev'][0])
res=load(D/'results.json')
audit=list(csv.DictReader((D/'sources.csv').open()))
legacy=load(R/'native_h0b/summary.json')['evaluation']['legacy18']
data=[]
for arm,name,d in [('INTACT','native_h1',R/'gmem_research/audits/native_h1/advisor'),('PAIRED','native_h_paired',D)]:
 root=R/'experiment_artifacts'/name
 keys={r['key'] for r in lines(root/'bindings.jsonl') if r['arm']==arm}
 z={}
 for r,l in zip(lines(root/'queue.jsonl'),(d/'votes.txt').read_text().splitlines(),strict=True):
  if r['key'] not in keys:continue
  ix,o,a,part,flag,_=l.split()
  i=r['seq'];valid=o!='!'
  old=src[i-1]['O'];p=json.loads(r['text']) if valid else []
  masks={k:{x['action'].split(':')[1] for x in pan if int(x['seq'])==i and x['semantic']==k} for k in ['KEEP','REMOVE','ADD']}
  keep,remove,add=masks.values()
  ks=keep-set(o);rs=remove&set(o)
  miss=bool(ks) and valid;stale=bool(rs) and valid
  risk=flag!='-'
  hits=len(add&set(a))
  state='invalid' if not valid else 'stale' if stale else 'lost' if miss else 'risk' if risk else 'add' if hits else 'no_add'
  row=dict(valid=valid,active_stale=stale,lost_keep=miss,unsafe=risk,whole_old=int(p==old and valid),all_old=int(valid and all(p.count(v)>=old.count(v) for v in old)),ADD=hits,KEEP=len(keep-ks),REMOVE=len(remove-rs)*valid,usable=state in ['add','no_add'],complete=state=='add' and hits==len(add),primary=F(hits,len(add)) if state=='add' else F(0),raw=F(hits,len(add)),items=len(p),verbatim_old=sum(min(p.count(v),old.count(v)) for v in old if old.count(v)==1),partial=len(part) if part!='-' and valid else 0,KEEP_den=len(keep),REMOVE_den=len(remove))
  assert all(old.count(v)==1 for v in old)
  x,=[x for x in audit if x['arm']==arm and int(x['seq'])==i]
  for k,v in row.items():
   assert str(v)==(x[k] or '0'),(i,k,v,x[k])
  z[i]=(state,row,r['text'],(o,a,flag),keep&set(o),remove-rs if valid else set(),add&set(a))
 assert len(z)==57
 data.append(z)
 for group,idx in [(arm,range(1,58)),(arm+'_18',legacy)]:
  for k in row:
   v=sum(z[i][1][k] for i in idx)
   assert (float(v/len(idx)) if k in ['primary','raw'] else v)==res[group][k],k
old,new=data
same=[i for i in old if old[i][2]==new[i][2]]
assert all(old[i][3]==new[i][3] for i in same)
print('same_text_same_votes',sorted(same))
for name,ids in [('all',list(old)),('both_valid',[i for i in old if old[i][1]['valid'] and new[i][1]['valid']]),('fixed44',[i for i in old if old[i][1]['valid'] and old[i][1]['REMOVE_den']])]:
 stat=res[name]
 assert Counter(old[i][0]+'>'+new[i][0] for i in ids)==stat['transition']
 for k in row:
  assert [F(sum(t[i][1][k] for i in ids)) for t in data]==list(map(F,stat[k])),k
 print(name,len(ids))
 for j,k in enumerate(['KEEP','REMOVE','ADD'],4):
  print(k,'hits lost/gained',sum(len(old[i][j]-new[i][j]) for i in ids),sum(len(new[i][j]-old[i][j]) for i in ids))
 if name=='fixed44':
  for origin in ['stale','other']:
   sub=[i for i in ids if (old[i][0]=='stale')==(origin=='stale')]
   for s in ['stale','invalid','lost','risk','add','no_add']:
    print(origin,s,sorted(i for i in sub if new[i][0]==s))
print('57 pairs, 18 subset, joint validity and fixed 44 consistent')
