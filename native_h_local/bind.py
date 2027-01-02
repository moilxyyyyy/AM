"""Validate the descriptive judgments without grouping by outcome."""
from pathlib import Path
from hashlib import sha256
import json,csv,sys
D=Path(__file__).resolve().parent
R=D.parent
A=R/'gmem_research/audits/native_h_targets_01'
P=R/'native_h_paired_review'
H=R/'gmem_research/audits/native_h1/advisor'
E=R/'experiment_artifacts'
B=R/'native_h0b'
assert __debug__
def lines(p):return p.read_text().splitlines()
def jl(p):return list(map(json.loads,lines(p)))
def csvrows(p):return list(csv.DictReader(p.open()))
def sha(b):return sha256(b).hexdigest()
def get():
 for l in lines(D/'drafts.txt'):
  _,p,n,_,nxt,h=l.split()
  b=(D/p).read_bytes().splitlines(True)
  assert sha(b''.join(b[:int(n)]))==h
  assert (b[int(n)].split()[0].decode() if int(n)<len(b) else 'done')==nxt
 for path,h in json.loads((D/'inputs.json').read_bytes()).items():assert sha((R/path).read_bytes())==h,path
 sys.path.insert(0,str(R/'native_h_repair'))
 import materialize as m
 src=m.load()
 revised,tab=m.build(*src)
 assert tab==(m.D/'targets.csv').read_bytes() and sha(m.blob(revised))=='4a5b129d739d60053a36df9e47a8c578e0dde59bd9871514935b9a081bd9aebb'
 tr=csvrows(m.D/'targets.csv')
 fit={}
 ops='IOFBN SLQXJAMHG'.replace(' ','')
 for j,(l,t,r,a) in enumerate(zip(lines(D/'train.txt'),tr,revised,src[3],strict=True),1):
  i,op,note,h=l.split()
  assert i==t['i']==a['i']==str(j) and h==m.dig(r['target'])==t['target_sha256'] and note==a['note']
  assert len(op)==1 and op in ops+'-' and ('R' in t['O'])==(op!='-')
  fit[j]=(op,t,r,a)
 fixed={int(x['seq']) for x in csvrows(P/'sources.csv') if x['arm']=='INTACT' and x['valid']=='True' and int(x['REMOVE_den'])}
 old={x['seq']:x['key'] for x in jl(E/'native_h1/bindings.jsonl') if x['arm']=='INTACT'}
 new={x['seq']:x['key'] for x in jl(E/'native_h_paired/bindings.jsonl')}
 v={r['key']:r for r in jl(H/'judgments.jsonl')+jl(P/'judgments.jsonl')}
 queue={r['key']:r for r in jl(E/'native_h1/queue.jsonl')+jl(E/'native_h_paired/queue.jsonl')}
 panel=csvrows(B/'panel.csv')
 cases={};refs=[]
 for l in lines(D/'dev.txt'):
  s,op,c,flags,neighbor,level,note=l.split()
  i=int(s)
  assert i in fixed and i not in cases and op in ops and len(op)==1 and int(neighbor) in fit and fit[int(neighbor)][0]!='-' and level in ['近','邻']
  group=[x for x in panel if x['seq']==s]
  row,=[x for x in group if x['action']=='ADD:'+c and x['semantic']=='ADD']
  rem=[x['row_key'] for x in group if x['semantic']=='REMOVE']
  ballots=[]
  for key,tag in zip([old[i],new[i]],flags,strict=True):
   z=v[key];item=queue[key];h=sha(item['text'].encode())
   assert z['text_sha']==h and item['seq']==z['seq']==i
   assert (tag=='!')== (not z['valid']) and (tag=='V')==(row['row_key'] in z['hits']),l
   assert (tag in 'CP')==(int(c) in z['partial']) and tag in '!VCP0',l
   if tag=='C':assert not set(rem)<=set(z['hits']),i
   ballots.append(z)
  cases[i]=(op,c,flags,int(neighbor),level,group,ballots)
  refs.append([s,row['row_key'],'.'.join(rem)]+[z[k] for z in ballots for k in ['key','text_sha']])
 assert len(fit)==309 and set(cases)==fixed and len(cases)==44
 return fit,cases,refs
if __name__=='__main__':
 a,b,refs=get()
 assert [r for r in csv.reader((D/'bindings.csv').open())][1:]==refs
 print('309 / 44, two output keys and one core per dev row, verified')
