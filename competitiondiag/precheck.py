"""Preparation only. Local preflight and public immutable replay, no model entrypoint."""
import os,sys,json,importlib.metadata,subprocess
from pathlib import Path
from panel import H,R,A,D,P,TIP,parents,enc,build,read,lines,need,digest,audit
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
 need(missing==positions['length_misses'],'MISSES')
 return dict(base=TIP,prep=pin,code=code(),packages=dict(x.split() for x in (A/'memory_layers_01/proof/packages.txt').read_text().splitlines()),
   assets=digest(D/'assets.json'),tokenizer=read(D/'assets.json')['illada/tokenizer.json'],
   requests=96,pairs=48,spans=51,forwards=0,status='NEEDS_EDIT' if missing or positions['position_misses'] else 'WAIT_TEXT_REVIEW')
def manifest(w):return ''.join(digest(w/k)+'  '+k+'\n' for k in sorted(FILES)).encode()
def replay(w,pin,tok=None):
 need({p.name for p in w.iterdir()}==set(FILES+['MANIFEST.sha256']) and all(p.is_file() and not p.is_symlink() for p in w.iterdir()),'SCOPE')
 need((w/'MANIFEST.sha256').read_bytes()==manifest(w),'MANIFEST')
 edits=read(w/'edits.json');blind=lines(w/'blind.jsonl');pairs=read(w/'pairs.json');plan=read(w/'plan.json');pos=read(w/'positions.json')
 ip.recover(edits,blind,pairs)
 audit.validate_plan(plan,'TRI',{x['id']:(x,) for x in blind},tok)
 old=read(D/'plan.json');index={c['id']:c for c in plan['rows']}
 need(dict(plan,rows=old['rows'])==old and all(index[x['id']]==x for x in old['rows']),'REF')
 need(len(pos['rows'])==48 and pos['position_misses']==[r['id'] for r in pos['rows'] if not r['exact']],'COVER')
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
  if r['exact']:
   delta={t for t,(x,y) in enumerate(zip(a['prefix'],b['prefix'])) if x!=y}
   allowed=[set(range(u,v)) for u,v in left]
   need(delta<=set.union(*allowed) and all(delta & block for block in allowed),'TOKEN_LEAK')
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
  need(all(x.startswith('A\tcompetitiondiag/') for x in git('diff','--name-status',TIP,pin).splitlines()),'DIFF')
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
 print(state,'miss',len(pos['length_misses']),len(pos['position_misses']),'manifest',digest(w/'MANIFEST.sha256'),'forwards=0')
if __name__=='__main__':main(*sys.argv[1:])
