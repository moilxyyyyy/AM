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
 e={k:dict(index=0,text=v[0],delta=[0,0]) for k,v in bk.items()}
 b,p=panel.assemble(g,e)
 need(len(ip.recover(e,b,p))==48,'REAL_SOURCE')
 print('originals 48 / targets 24 / spans',len(e),'variants',sum(map(len,bk.values())))
 ctx=[('A','',4),('B','',4)]
 def fake(x):return list(x+' '*(x=='Bxxx'))
 need(panel.choose(['xxx','yyy','zzz'],ctx,fake)['index']==1,'BOTH')
 need(panel.choose(['x','zz'],ctx,fake)['delta']==[-1,-1],'MISS')
 bad=deepcopy(p);bad[0]['target']=1;refuse('KEY',lambda:ip.recover(e,b,bad))
 bad=deepcopy(e);bad['4/11']['text']='Disclosure of the answer';refuse('SCENE',lambda:ip.recover(bad,b,p))
 # Rehash modified neutral prompts and update the foreign key.
 for rule,was,now in [('PROTECTED','I prefer raspberries','I prefer apples'),('CONTEXT','Loves eating','Hates eating'),('PROMPT','berry preferences','blackberry aversion'),('PATCH','straightforward','easy')]:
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
  pos=dict(rows=[],position_misses=[],length_misses=[])
  for pair in p:
   i,m=pair['id'],pair['neutral'];plans[m]=deepcopy(plans[i]);plans[m]['id']=m
   spans=[[20+t,21+t] for t in range(len(pair['edits']))]
   for start,_ in spans:plans[m]['prefix'][start]=999 if plans[i]['prefix'][start]!=999 else 998
   pos['rows'].append(dict(id=i,neutral=m,prefix=[len(plans[i]['prefix'])]*2,protected=['a'*64]*2,ranges=[spans,spans],widths=[[1]*len(pair['edits'])]*2,exact=True))
  plan['rows']=[plans[x['id']] for x in b]
  for name,data in zip(FILES,[e,None,p,plan,pos,receipt(TIP,e,pos)],strict=True):
   if data is None:(w/name).write_text(''.join(enc(x)+'\n' for x in b))
   else:publish(w/name,data)
  (w/'MANIFEST.sha256').write_bytes(manifest(w))
  need(replay(w,TIP)=='WAIT_TEXT_REVIEW','POSITIVE')
  swap=deepcopy(plan);swap['rows'][1]['prefix']=swap['rows'][0]['prefix']
  (w/'plan.json').write_text(enc(swap))
  (w/'MANIFEST.sha256').write_bytes(manifest(w))
  refuse('COPIED_PLAN',lambda:replay(w,TIP))
  swap=deepcopy(plan);swap['rows'][1]['prefix'][10]=888
  (w/'plan.json').write_text(enc(swap));(w/'MANIFEST.sha256').write_bytes(manifest(w))
  refuse('TOKEN_LEAK',lambda:replay(w,TIP))
  (w/'plan.json').write_text(enc(plan))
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
