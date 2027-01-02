"""Route B. Independent FULL construction, direct vote indices, training index and actual outputs."""
from pathlib import Path
import csv,json,sys,hashlib
from collections import defaultdict,Counter
D=Path(__file__).resolve().parent
R=D.parent
sys.path.insert(0,str(R/'native_h_repair'))
import independent as alt
assert __debug__
def lines(p):return p.read_text().splitlines()
def table(p):return list(csv.DictReader(lines(p)))
def read(p):return list(map(json.loads,lines(p)))
def digest(x):return hashlib.sha256(x).hexdigest()
def check(a,b):
 assert all(str(a[k])==str(v) for k,v in b.items()),[(k,a[k],v) for k,v in b.items() if str(a[k])!=str(v)]
def calc():
 A=R/'gmem_research/audits/native_h_targets_01'
 old=R/'gmem_research/audits/native_h1/advisor'
 new=R/'native_h_paired_review'
 train=table(D/'training.csv')
 tx=lines(D/'train.txt');rebuilt=[]
 ix=defaultdict(set)
 for args in alt.corpus():
  j,f,t,s,edit,h,ln=args
  y,k=alt.one(*args);rebuilt.append(y)
  i,op,note,lock=tx[j-1].split()
  assert str(j)==i and digest(alt.dump(y['target']))==lock
  _,kind,core,*mods,why=s.split()
  uncertain=next((q[1:] for q in mods if q.startswith('u')),'')
  mask=''.join('U' if format(a,'X') in uncertain else 'R' if format(a,'X') in kind[1:] else 'K' for a in range(len(f['old_items'])))
  assert note==why and bool(k['core1'])==(op!='-')
  attrs=dict(i=j,uid=f['uid'],kind=kind[0],op=op,mask=mask,r=k['R'],k=k['K'],u=len(uncertain),tail=k['n1'],before=k['effective0'],changed=1-k['same'],eligible=k['core1'])
  check(train[j-1],attrs)
  for key,val in {**attrs,'has':k['K']>0}.items():ix[key,val].add(j)
 assert len(train)==len(rebuilt)==309 and digest(b''.join(alt.dump(z)+b'\n' for z in rebuilt))==(R/'native_h_repair/full.sha256').read_text().strip()
 inp=json.loads((R/'native_h0/inputs.json').read_text())
 src=read(R/inp['dev'][0])
 pan=table(R/'native_h0b/panel.csv')
 typ={int(l.split()[0]):l.split()[1] for l in lines(A/'dev.txt')}
 cases={int(x['seq']):x for x in table(D/'development.csv')}
 matches={int(x['seq']):x for x in table(D/'matches.csv')}
 votes={}
 for arm,p,b in [('old','native_h1',old),('new','native_h_paired',new)]:
  e=R/'experiment_artifacts'/p
  keys={x['key']:x for x in read(e/'bindings.jsonl') if x['arm'] in ('INTACT','PAIRED')}
  for j,(out,v) in enumerate(zip(read(e/'queue.jsonl'),lines(b/'votes.txt'),strict=True),1):
   if out['key'] not in keys:continue
   i=out['seq'];n,o,a,part,risk,_=v.split()
   assert keys[out['key']]['seq']==i and j==int(n) and (arm,i) not in votes
   try:
    pred=json.loads(out['text'])
    assert isinstance(pred,list) and all(isinstance(x,list) and len(x)==3 and all(isinstance(t,str) and t.strip() for t in x[:2]) and (x[2] is None or type(x[2])==str) for x in pred)
   except (ValueError,AssertionError):pred=None
   if out['capped'] or out['residual']:pred=None
   assert (pred is None)==(o=='!')
   votes[arm,i]=(o,a,part,risk,pred,keys[out['key']]['uid'])
 fixed={i for (arm,i),v in votes.items() if arm=='old' and v[4] is not None and any(y['seq']==str(i) and y['semantic']=='REMOVE' for y in pan)}
 assert fixed==cases.keys()==matches.keys() and len(fixed)==44 and len(votes)==114
 extra=[];facts=[]
 for l in lines(D/'dev.txt'):
  seq,op,c,flags,example,prox,_=l.split()
  i=int(seq);o=src[i-1]['O']
  groups=defaultdict(set)
  for z in pan:
   if z['seq']==seq:groups[z['semantic']].add(z['action'].split(':')[-1])
  retire,keep,add=[groups[x] for x in ['REMOVE','KEEP','ADD']]
  mask=''.join('K' if str(j) in keep else 'R' if str(j) in retire else 'U' for j in range(len(o)))
  shape=ix['r',len(retire)]&ix['has',bool(keep)]
  broad=ix['op',op];g=broad&shape
  plan=g&ix['mask',mask]
  dct=dict(coarse=shape&ix['kind',typ[i]],family=broad,main=g,prior=g&ix['before',1],repaired=g-ix['before',1],changed=g&ix['changed',1],same_type=g&ix['kind',typ[i]],clear=g&ix['u',0],exact_k=g&ix['k',len(keep)],layout=plan,layout_add=plan&ix['tail',len(add)])
  check(matches[i],{k:' '.join(str(a) for a in sorted(v)) for k,v in dct.items()})
  info=dict(seq=i,kind=typ[i],op=op,mask=mask,core=c,add=len(add),r=len(retire),k=len(keep),example=example,proximity=prox,**{k:len(v) for k,v in dct.items()})
  history=[]
  aux=dict(seq=i)
  for arm,tag in zip(('old','new'),flags,strict=True):
   active,a,part,risk,pred,uid=votes[arm,i]
   assert uid==cases[i]['uid']
   ok=pred is not None
   assert tag==('!' if not ok else 'V' if c in a else tag if c in part and tag in 'CP' else '0')
   present=keep.intersection(active)
   gone=retire.difference(active) if ok else set()
   history.append((present,gone))
   stale=bool(retire.intersection(active));loss=bool(keep-present) and ok
   na=len(add.intersection(a))
   success=ok and not stale and not loss and risk=='-'
   if not ok:state='invalid'
   elif stale:state='conflict' if tag=='C' else 'weak' if c in part else 'absent'
   elif c not in a:state='partial' if c in part else 'missing'
   elif loss:state='keep_loss'
   elif risk!='-':state='risk'
   else:state='updated'
   stats=dict(tag=tag,state=state,valid=int(ok),retired=len(gone),kept=len(present),added=na,stale=int(stale),lost=int(loss),unsafe=int(risk!='-'),missed=len(keep-present) if ok else 0,all_kept=int(ok and not loss),local=int(c in a and not stale),positive=int(success and na>0))
   info.update({arm+'_'+key:v for key,v in stats.items()})
   if ok:
    all_values=[x[0] for x in o]
    aux[arm+'_only_old_values']=int(bool(pred) and all(t[0] in all_values for t in pred))
    aux[arm+'_full_copy']=int(pred==o)
    aux[arm+'_stale_verbatim']=int(any(o[int(j)] in pred for j in retire))
    aux[arm+'_missing']='.'.join(sorted(keep-present))
   else:
    for key in ['only_old_values','full_copy','stale_verbatim','missing']:aux[arm+'_'+key]='NA'
  for h,name in enumerate(['keep','retire']):
   info[name+'_minus']=len(history[0][h]-history[1][h]); info[name+'_plus']=len(history[1][h]-history[0][h])
  if not info['new_valid']:group='invalid'
  elif info['new_stale']:group=['relapse','persistent'][info['old_stale']]
  elif not info['old_stale']:group='still_clear'
  else:group='gain' if info['new_positive'] else 'cleared_other'
  info['group']=group
  check(cases[i],info);facts.append(info);extra.append(aux)
 assert len(facts)==44
 s=json.loads((D/'summary.json').read_text())
 assert s['operations']==Counter(x.split()[1] for x in tx) and s['types']==Counter(x['typ'] for x in map(lambda args:alt.one(*args)[1],alt.corpus()))
 assert s['eligible']==len(ix['eligible',1]) and s['effective']==len(ix['before',1]) and s['changed']==len(ix['changed',1])
 for label,d in [('all',s['all']),('valid',s['valid']),*s['groups'].items()]:
  rr=[x for x in facts if label=='all' or label=='valid' and x['new_valid'] or x['group']==label]
  assert len(rr)==d['n'] and d['ids']==[x['seq'] for x in rr]
  for key,item in d['coverage'].items():
   l=sorted(x[key] for x in rr)
   assert item==dict(nonzero=len(l)-l.count(0),min=l[0],max=l[-1],median=(l[len(l)//2]+l[(len(l)-1)//2])/2,zero=[x['seq'] for x in rr if not x[key]])
  for key in d['sums']:assert d['sums'][key]==sum(x[key] for x in rr)
  assert d['moves']==Counter(x['old_tag']+x['new_tag'] for x in rr)
  for k in ('old','new'):assert d[k]==Counter(x[k+'_state'] for x in rr)
 return extra
if __name__=='__main__':
 a=calc();w=csv.DictWriter(sys.stdout,list(a[0]),lineterminator='\n');w.writeheader();w.writerows(a)
