"""Descriptive context only. Does not modify scores or create joint interventions."""
from pathlib import Path
import hashlib,csv,json,collections
assert __debug__
O=Path(__file__).resolve().parent
A=Path('experiment_artifacts')
K=A/'memory_topic_recognition_01/choice'
def read(p):return json.loads(p.read_bytes())
def lines(p):return list(map(json.loads,p.read_bytes().splitlines()))
def stamp(x):return hashlib.sha256(json.dumps(x,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def table(name,rows):
 with (O/name).open('w',newline='',encoding='utf-8-sig') as f:
  w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
old={x['binding']:x for x in lines(O/'boundary_labels.jsonl')}
votes={x['binding']:x for x in lines(O/'labels.jsonl')}
hits=collections.defaultdict(list)
for k in lines(K/'panel/key.jsonl'):
 if k['kind'] in ['within','rival']:
  s=read(K/'TRI'/(k['id']+'.json'))['scores']
  hits[k['seq'],k['target'],k['kind']].append(int(s.index(max(s))==k['answer'] and s.count(max(s))==1))
assert len(hits)==48 and all(len(v)==4 for v in hits.values())
out=[];used=set()
for p in read(O/'result.json')['rows']:
 i=p['id'];s=p['seq'];j=p['target']
 b=read(A/'memory_boundary_01/runs'/(i+'.json'))
 z=dict(seq=s,target=j,kind=p['kind'],id=i,neutral=p['neutral'],within=sum(hits[s,j,'within']),rival_choice=sum(hits[s,j,'rival']))
 for arm in ['natural','early']:
  a=b[arm] or b['natural']
  h=stamp([i,arm,a['tokens'],a['text']]);used.add(h)
  z[arm]=old[h]['fact']
  if arm=='natural':assert (z[arm]=='yes')==p['original']['yes']
  else:z['early_text']=a['text']
 for arm,fid in [('A',i),('B',p['neutral'])]:
  a=read(A/'memory_competition_01/runs'/(fid+'.json'));t,=a['tokens'];text,=a['texts']
  v=votes[stamp([fid,'natural',t,text])]
  off=a['spans'][0][0];e=(t+[2]).index(2)
  z[arm]=v['fact'];z[arm+'_focus']=v['focus'];z[arm+'_end']=e
  z[arm+'_EOS_t']=next(u['t'] for u in a['trace'] for q,y in u['commits'] if q-off==e)
  z[arm+'_text']=text
 out.append(z)
assert set(old)==used
table('history.csv',out)
sel=[z for z in out if min(z['within'],z['rival_choice'])>=3]
for h in [out,sel]:
 print(len(h),'prompts',len({z['seq'] for z in h}),'sources')
 for k in ['A','early','B']:
  print(k,sum(z[k]=='yes' for z in h), 'targets with any',len({(z['seq'],z['target']) for z in h if z[k]=='yes'}))
 print('targets never yes on any of three',sorted(set((z['seq'],z['target']) for z in h)-set((z['seq'],z['target']) for z in h if 'yes' in (z['A'],z['early'],z['B']))))
print('early rescues and neutral outcomes',[(z['seq'],z['target'],z['kind'],z['B']) for z in out if z['early']=='yes' and z['A']!='yes'])
for z in out:
 if z['A']!='yes' and z['B']=='yes':print(z['seq'],z['target'],z['kind'],z['within'],z['rival_choice'],z['A_end'],z['B_end'],z['A_EOS_t'],z['B_EOS_t'])
