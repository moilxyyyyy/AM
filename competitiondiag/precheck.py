"""Preparation only. Local preflight and public immutable replay, no model entrypoint."""
import os,sys,json,importlib.metadata,subprocess
from pathlib import Path
from panel import V2,REVISED,V1,H,R,A,D,P,TIP,parents,enc,build,read,lines,need,digest,audit
import inspect_panel as ip
sys.path.insert(0,str(R/'boundarydiag'))
from audit_boundary import public
from run_local import publish
DOC='92f34284abe7260bcc42a70b537b2fe134c59d9a'
FILES='edits.json blind.jsonl pairs.json plan.json positions.json report.json'.split()
def git(*args):return subprocess.check_output(['git',*args],cwd=R,text=True).strip()
def prior():
 need(public(D,DOC)==[48,26,9648,1158],'BOUNDARY')
 parents()
def packages():
 items=dict(x.split() for x in (A/'memory_layers_01/proof/packages.txt').read_text().splitlines())
 need(len(items)==6 and sys.version_info[:2]==(3,11) and all(importlib.metadata.version(k)==s for k,s in items.items()),'ENV')
 return items
def code():
 return {p.name:digest(p) for p in sorted(H.iterdir()) if p.is_file()}
def receipt(pin,edits,positions):
 missing=[k for k in sorted(edits) if any(edits[k]['delta'])]
 span_misses=sorted(k for k,w in edits.items() if not all(w['matched']))
 need(missing==positions['length_misses'] and positions['span_misses']==span_misses,'MISSES')
 return dict(base=TIP,prep=pin,code=code(),packages=dict(x.split() for x in (A/'memory_layers_01/proof/packages.txt').read_text().splitlines()),
   assets=digest(D/'assets.json'),tokenizer=read(D/'assets.json')['illada/tokenizer.json'],
   requests=96,pairs=48,spans=51,forwards=0,status='NEEDS_EDIT' if missing or span_misses or positions['position_misses'] else 'WAIT_TEXT_REVIEW')
def manifest(w):return ''.join(digest(w/k)+'  '+k+'\n' for k in sorted(FILES)).encode()
def check_gaps(original,neutral,left,right):
 # Check even rejected rows outside the candidate boundaries. Only a token
 # immediately touching an edge can be different in an unmatched diagnostic.
 def gaps(x,windows):
  return [x[s:t] for s,t in zip([0]+[end for _,end in windows],[u for u,_ in windows]+[len(x)])]
 ga,gb=gaps(original,left),gaps(neutral,right)
 for j,(u,t) in enumerate(zip(ga,gb,strict=True)):
  if u==t:continue
  head=[0,1] if j else [0]
  tail=[0,1] if j<len(left) else [0]
  need(any(u[x:len(u)-y]==t[z:len(t)-w] for x in head for y in tail for z in head for w in tail),'PROTECTED_GAP')
def retained(pair,row,neutral,prior,prior_plan):
 # An earlier miss may shift later ranges. Compare the IDs in the actual
 # interval for each fixed selection, including on diagnostic rows.
 old=prior[pair['id']]
 ref=prior_plan[old['neutral']]
 if REVISED.isdisjoint(pair['edits']):
  need(pair['neutral']==old['neutral'] and neutral==ref and row==old,'FIXED_PAIR')
 for key,(u,v),(x,y) in zip(pair['edits'],row['ranges'][1],old['ranges'][1],strict=True):
  if key not in REVISED:
   need(neutral['prefix'][u:v]==ref['prefix'][x:y],'FIXED_SEGMENT')
def replay(w,pin,tok=None):
 need({p.name for p in w.iterdir()}==set(FILES+['MANIFEST.sha256']) and all(p.is_file() and not p.is_symlink() for p in w.iterdir()),'SCOPE')
 need((w/'MANIFEST.sha256').read_bytes()==manifest(w),'MANIFEST')
 edits=read(w/'edits.json');blind=lines(w/'blind.jsonl');pairs=read(w/'pairs.json');plan=read(w/'plan.json');pos=read(w/'positions.json')
 ip.recover(edits,blind,pairs)
 previous=read(V2/'edits.json')
 need({k for k,w in edits.items() if w['text']!=previous[k]['text']}==REVISED,'REVISION')
 need(all(w['matched']==[True,True] for k,w in edits.items() if k not in REVISED),'FIXED_MATCH')
 prior_pos={r['id']:r for r in read(V2/'positions.json')['rows']}
 prior_plan={r['id']:r for r in read(V2/'plan.json')['rows']}
 audit.validate_plan(plan,'TRI',{x['id']:(x,) for x in blind},tok)
 old=read(D/'plan.json');index={c['id']:c for c in plan['rows']}
 need(dict(plan,rows=old['rows'])==old and all(index[x['id']]==x for x in old['rows']),'REF')
 need(len(pos['rows'])==48 and pos['position_misses']==[r['id'] for r in pos['rows'] if not r['exact']],'COVER')
 oldpos={r['id']:r for r in read(V1/'positions.json')['rows']}
 for k,r in zip(pairs,pos['rows'],strict=True):
  i,m=k['id'],k['neutral'];a,b=index[i],index[m]
  need(a['prefix']!=b['prefix'],'COPIED_PLAN')
  need(r['id']==i and r['neutral']==m and a['headers']==b['headers'] and r['prefix']==[len(a['prefix']),len(b['prefix'])],'POSITION')
  f,g=r['widths'];p,q=r['protected']
  left,right=r['ranges']
  for windows,counts,base in [(left,f,a),(right,g,b)]:
   need(len(windows)==len(counts)==len(k['edits']) and all(
     audit.natural(u) and audit.natural(v) and 0<u<v<len(base['prefix']) and v-u==count
     for (u,v),count in zip(windows,counts)) and
     all(x[1]<=y[0] for x,y in zip(windows,windows[1:])),'RANGES')
  need(audit.sha(p) and audit.sha(q) and
       r['exact']==(len(a['prefix'])==len(b['prefix']) and left==right and f==g and p==q),'POSITION_CLAIM')
  need(left==oldpos[i]['ranges'][0] and p==oldpos[i]['protected'][0],'ORIGINAL_OFFSETS')
  side=int(k['kind']=='near')
  need(sum(edits[key]['delta'][side] for key in k['edits'])==len(b['prefix'])-len(a['prefix']),'DELTA_SUM')
  for key in k['edits']:
   need(not edits[key]['matched'][side] or edits[key]['delta'][side]==0,'ZERO_REQUIRED')
  if not r['exact']:check_gaps(a['prefix'],b['prefix'],left,right)
  if r['exact']:
   delta={t for t,(x,y) in enumerate(zip(a['prefix'],b['prefix'])) if x!=y}
   allowed=[set(range(u,v)) for u,v in left]
   need(delta<=set.union(*allowed) and all(delta & block for block in allowed),'TOKEN_LEAK')
  retained(k,r,b,prior_pos,prior_plan)
 if tok is not None:need(ip.check_local(edits,blind,pairs,plan,tok)==pos,'LOCAL')
 expected=receipt(pin,edits,pos)
 need(read(w/'report.json')==expected,'REPORT')
 return expected['status']
def main(mode,folder,pin):
 need(not sys.flags.optimize and Path.cwd()==R and mode in ('local','public'),'ENTRY')
 w=Path(folder).resolve()
 prior()
 if mode=='local':
  need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.environ.get('HF_HUB_OFFLINE')=='1' and not w.is_relative_to(R) and not w.exists(),'LOCAL')
  need(git('rev-list','--parents','-n','1','HEAD')==pin+' '+TIP and not git('status','--porcelain'),'HEAD')
  need(all(x.startswith(('A\tcompetitiondiag/','M\tcompetitiondiag/')) for x in git('diff','--name-status',TIP,pin).splitlines()),'DIFF')
  packages()
  a=Path('/data/lxy/agent_memory')
  need(audit.asset_check(R,a)==read(D/'assets.json'),'ASSETS')
  from transformers import AutoTokenizer
  tok=AutoTokenizer.from_pretrained(str(a/'models/iLLaDA-8B-Instruct'),trust_remote_code=True,local_files_only=True,use_fast=True)
  need(tok.is_fast,'FAST_TOKENIZER')
  edits,blind,pairs,plan=build(tok)
  pos=ip.check_local(edits,blind,pairs,plan,tok)
  w.mkdir()
  for name,x in zip(FILES,[edits,None,pairs,plan,pos,receipt(pin,edits,pos)],strict=True):
   if x is None:
    with (w/name).open('xb') as f:f.write(''.join(enc(b)+'\n' for b in blind).encode())
   else:publish(w/name,x)
  with (w/'MANIFEST.sha256').open('xb') as f:f.write(manifest(w))
  # The position claims above were computed with full real local rendering.
  need(read(w/'positions.json')==pos and read(w/'plan.json')==plan and lines(w/'blind.jsonl')==blind and read(w/'pairs.json')==pairs and read(w/'edits.json')==edits,'WRITE')
 state=replay(w,pin)
 pos=read(w/'positions.json')
 print(state,'miss',len(pos['length_misses']),len(pos['span_misses']),len(pos['position_misses']),'manifest',digest(w/'MANIFEST.sha256'),'forwards=0')
if __name__=='__main__':main(*sys.argv[1:])
