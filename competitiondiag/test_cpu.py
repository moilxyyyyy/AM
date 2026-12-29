"""Real historical positives. Synthetic negatives do not imply any new prediction."""
from copy import deepcopy
import tempfile,json
from precheck import *
import panel,score_core as sc,check_score
from audit import Reject,stamp
def refuse(tag,f):
 try:f()
 except Reject as err:
  need(str(err)==tag,'WRONG_REJECT:'+str(err)); print('rejected',tag);return
 raise RuntimeError('ACCEPTED:'+tag)
def main():
 g=parents();bk=panel.bank()
 need(ip.scene_bank()==bk,'POOL')
 previous=read(V1/'edits.json');positions=read(V1/'positions.json')
 e2=read(V2/'edits.json')
 changed={k for k in bk if bk[k]!=[e2[k]['text']]}
 need(len(changed)==15 and changed==REVISED and all(e2[k]['text'] not in bk[k] for k in changed),'V3_SCOPE')
 need(all('date applies' not in t and 'pre-2019' not in t and 'entire set' not in t for k in ['7/6','7/7'] for t in bk[k]),'YEAR')
 need(all('多远' not in t for t in bk['35/6']),'DISTANCE')
 oldplans={row['id']:row['prefix'] for row in read(V1/'plan.json')['rows']}
 misses=[r for r in positions['rows'] if not r['exact']]
 need(len(misses)==32 and len(positions['length_misses'])==19,'V1_COUNTS')
 for row in misses:
  original,neutral=oldplans[row['id']],oldplans[row['neutral']]
  check_gaps(original,neutral,*row['ranges'])
 tampered=neutral[:];tampered[6]+=1
 refuse('PROTECTED_GAP',lambda:check_gaps(original,tampered,*row['ranges']))
 print('v1 real 32 diagnostic rows / 19 length misses / v3 retained 36 revised 15')
 e={k:dict(index=0,text=v[0],delta=[0,0],matched=[True,True]) for k,v in bk.items()}
 b,p=panel.assemble(g,e)
 need(len(ip.recover(e,b,p))==48,'REAL_SOURCE')
 print('originals 48 / targets 24 / spans',len(e),'variants',sum(map(len,bk.values())))
 # Both planners must reject a length tie if its right or left edge shifts
 # or its protected context changes. The second placement alone can veto.
 def fake(text,**kwargs):
  offsets=[(j,j+1) for j in range(len(text))]
  ids=list(map(ord,text))
  if text.startswith('Bxxx'):ids[0]=42
  if text.startswith('Azzz'):offsets[0]=(0,2)
  return dict(input_ids=ids,offset_mapping=offsets)
 views=[('A','!'),('B','!')]
 ctx=[(l,r,panel.profile(fake,l,'old',r)) for l,r in views]
 for opts,rank,ok in [(['xxx','zzz','old','yyy'],3,True),(['x','yy'],1,False),(['xxx','zzz'],0,False)]:
  chosen=panel.choose(opts,ctx,fake)
  need(chosen==ip.select_independent(fake,views,'old',opts) and chosen['index']==rank and all(chosen['matched'])==ok,'MATCH_SEARCH')
 print('PASS: length tie, one-sided leak, offset drift, duplicate tokens, nearest miss')
 bad=deepcopy(p);bad[0]['target']=1;refuse('KEY',lambda:ip.recover(e,b,bad))
 bad=deepcopy(e);bad['4/11']['text']='Disclosure of the answer';refuse('SCENE',lambda:ip.recover(bad,b,p))
 # Rehash modified neutral prompts and update the foreign key.
 for rule,was,now in [('PROTECTED','I prefer raspberries','I prefer apples'),('CONTEXT','Loves eating','Hates eating'),('PROMPT','berry preferences','blackberry aversion'),('PATCH','putting together','moving')]:
  w=deepcopy(b);t=deepcopy(p);w[1]=panel.job(w[1]['content'].replace(was,now));t[0]['neutral']=w[1]['id']
  refuse(rule,lambda:ip.recover(e,w,t))
 refuse('SIZE',lambda:ip.recover(e,b[:-1],p))
 c=read(D/'plan.json')['rows']
 raw={r['id']:read(P/'TRI'/(r['id']+'.json')) for r in c}
 for plan in c:
  r=raw[plan['id']];sc.verify_trace(r,plan)
  z=read(D/'runs'/(r['id']+'.json'))['natural']
  need((z['tokens'],z['text'])==(r['tokens'][0],r['texts'][0]),'CROSS')
 print('real TRI 48 traces / 3072 rounds / historical natural identical')
 ref=raw[c[0]['id']]
 for tag in ['COMMIT','MOUNT','CHAIN','DRIFT']:
  z=deepcopy(ref)
  if tag=='COMMIT':z['trace'][0]['commits'][0][1]+=1
  if tag=='MOUNT':z['mount']='BASE'
  if tag=='CHAIN':z['trace'][0]['x_sha256']='0'*64
  if tag=='DRIFT':z['texts'][0]='changed'
  refuse(tag,lambda:sc.verify_trace(z,c[0],ref))
 import numpy as np
 with tempfile.TemporaryDirectory() as d:
  f=Path(d)/'1.f32';a=np.zeros(155136,dtype='<f4');a[3]=7.;a.tofile(f)
  refuse('ROW_ARGMAX',lambda:audit.row_test(f,digest(f),2,'0x0.0p+0',{0,1,5,6},155136))
  # Synthetic public package only, no claim about actual rendered token positions.
  w=Path(d)/'mock';w.mkdir();plan=read(D/'plan.json')
  plans={row['id']:row for row in plan['rows']}
  pos=dict(rows=[],position_misses=[],length_misses=[],span_misses=[])
  old={r['id']:r for r in read(V1/'positions.json')['rows']}
  prior_pos={r['id']:r for r in read(V2/'positions.json')['rows']}
  prior_plan={r['id']:r for r in read(V2/'plan.json')['rows']}
  for pair in p:
   i,m=pair['id'],pair['neutral'];plans[m]=deepcopy(plans[i]);plans[m]['id']=m
   spans=old[i]['ranges'][0]
   plans[m]['prefix']=prior_plan[prior_pos[i]['neutral']]['prefix'][:]
   for key,(start,end) in zip(pair['edits'],spans,strict=True):
    if key in REVISED: plans[m]['prefix'][start]=999 if plans[i]['prefix'][start]!=999 else 998
   pos['rows'].append(dict(id=i,neutral=m,prefix=[len(plans[i]['prefix'])]*2,protected=[old[i]['protected'][0]]*2,ranges=[spans,spans],widths=[old[i]['widths'][0]]*2,exact=True))
  plan['rows']=[plans[x['id']] for x in b]
  for name,data in zip(FILES,[e,None,p,plan,pos,receipt(TIP,e,pos)],strict=True):
   if data is None:(w/name).write_text(''.join(enc(x)+'\n' for x in b))
   else:publish(w/name,data)
  (w/'MANIFEST.sha256').write_bytes(manifest(w))
  need(replay(w,TIP)=='WAIT_TEXT_REVIEW','POSITIVE')
  def mutate(pair,key,rule):
   swap=deepcopy(plan);node=next(t for t in swap['rows'] if t['id']==pair['neutral'])
   block=pair['edits'].index(key)
   start=prior_pos[pair['id']]['ranges'][0][block][0]
   node['prefix'][start]=998 if plans[pair['id']]['prefix'][start]!=998 else 997
   (w/'plan.json').write_text(enc(swap));(w/'MANIFEST.sha256').write_bytes(manifest(w))
   refuse(rule,lambda:replay(w,TIP))
  mutate(p[0],'4/11','FIXED_PAIR')
  mutate(next(t for t in p if '12/9' in t['edits']),'12/8','FIXED_SEGMENT')
  (w/'plan.json').write_text(enc(plan))
  tie=deepcopy(e);tie['7/6']['matched'][1]=False
  blocked=dict(pos,span_misses=['7/6'])
  for name,data in [('edits.json',tie),('positions.json',blocked),('report.json',receipt(TIP,tie,blocked))]:
   (w/name).write_text(enc(data))
  (w/'MANIFEST.sha256').write_bytes(manifest(w))
  need(replay(w,TIP)=='NEEDS_EDIT','SPAN_GATE')
  print('PASS: span miss blocks advancement with length and combined position both exact')
  for name,data in [('edits.json',e),('positions.json',pos),('report.json',receipt(TIP,e,pos))]:
   (w/name).write_text(enc(data))
  swap=deepcopy(plan);swap['rows'][1]['prefix']=swap['rows'][0]['prefix']
  (w/'plan.json').write_text(enc(swap))
  (w/'MANIFEST.sha256').write_bytes(manifest(w))
  refuse('COPIED_PLAN',lambda:replay(w,TIP))
  swap=deepcopy(plan);swap['rows'][1]['prefix'][10]=888
  (w/'plan.json').write_text(enc(swap));(w/'MANIFEST.sha256').write_bytes(manifest(w))
  refuse('TOKEN_LEAK',lambda:replay(w,TIP))
  (w/'plan.json').write_text(enc(plan))
  # Synthetic variant on a rejected pair: do not trust a stale flag.
  neg=deepcopy(pos);r=neg['rows'][6];r['exact']=False;r['protected'][1]='b'*64
  neg['position_misses']=[r['id']]
  (w/'positions.json').write_text(enc(neg));(w/'report.json').write_text(enc(receipt(TIP,e,neg)))
  (w/'MANIFEST.sha256').write_bytes(manifest(w))
  need(replay(w,TIP)=='NEEDS_EDIT','GATE')
  swap=deepcopy(plan);next(t for t in swap['rows'] if t['id']==r['neutral'])['prefix'][6]+=1
  (w/'plan.json').write_text(enc(swap));(w/'MANIFEST.sha256').write_bytes(manifest(w))
  refuse('PROTECTED_GAP',lambda:replay(w,TIP))
  (w/'plan.json').write_text(enc(plan))
  wrong=deepcopy(pos);wrong['rows'][0]['ranges'][0][0][0]-=1
  wrong['rows'][0]['widths'][0][0]+=1
  (w/'positions.json').write_text(enc(wrong));(w/'MANIFEST.sha256').write_bytes(manifest(w))
  refuse('ORIGINAL_OFFSETS',lambda:replay(w,TIP))
  (w/'positions.json').write_text(enc(pos))
  (w/'report.json').write_text(enc(receipt(TIP,e,pos)))
  info=read(w/'report.json');info['status']='READY';(w/'report.json').write_text(enc(info))
  (w/'MANIFEST.sha256').write_bytes(manifest(w))
  refuse('REPORT',lambda:replay(w,TIP))
  (w/'extra').write_text('');refuse('SCOPE',lambda:replay(w,TIP))
 def mock(n):
  labels=[]
  for idx,pair in enumerate(p):
   i,m=pair['id'],pair['neutral']
   raw[m]=dict(raw[i],id=m,texts=['synthetic '+str(idx)])
   for key in [i,m]:
    r=raw[key]
    labels.append(dict(binding=stamp([key,'natural',r['tokens'][0],r['texts'][0]]),fact='yes' if idx%4==0 and idx//4<n and key==m else 'no',reason='fixture',focus='target',supported_other=False,**dict.fromkeys(sc.FLAGS,False)))
  return labels
 for n,route in [(0,'STOP_NEUTRAL'),(1,'HOLD'),(6,'REPLICATE_ONLY')]:
  labs=mock(n);res=sc.score(p,raw,labs);check_score.check(p,raw,labs,res)
  need(res['decision']==route and len(res['rescued'])==n and not res['damaged'] and abs(res['groups']['all']['yes']['delta']['mean']-n/48)<1e-12,'ROUTE')
 print('synthetic routes 3/3, independent all-field comparison')
 for attack in ('decision','numeric'):
  changed=deepcopy(res)
  if attack=='decision':changed['decision']='STOP_NEUTRAL'
  else:changed['groups']['clean']['yes']['delta']['interval'][0]+=0.01
  try:check_score.check(p,raw,labs,changed)
  except ValueError as err:need(str(err)=='SCORE_MISMATCH','WRONG_FAIL');print('rejected',attack)
  else:raise RuntimeError('ACCEPTED:'+attack)
 z=mock(6);z[-1]['invented']=True;need(sc.score(p,raw,z)['decision']=='HOLD','SAFETY')
 z=mock(1);z[1]['wrong_topic']=True;refuse('FLAGS',lambda:sc.score(p,raw,z))
 z=mock(1);z[1]['binding']='a'*64;refuse('BINDING',lambda:sc.score(p,raw,z))
 refuse('COVERAGE',lambda:sc.score(p,raw,z[:-1]))
 print('PASS CPU only. No new tokenizer, private model or inference in this test.')
if __name__=='__main__':main()
