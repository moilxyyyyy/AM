"""Run at the fixed result commit. No imports from the repository or prior labels."""
from pathlib import Path
import math,hashlib,csv,json,datetime,re,sys
assert __debug__
O=Path(__file__).resolve().parent
A=Path('experiment_artifacts')
D=A/'memory_competition_01'
P=A/'memory_competition_01_prep3'
doc='6ef1f2df840fa7a3aa17764b3cf670df4d8109ed'
sha=lambda s:hashlib.sha256(s).hexdigest()
h=lambda p:sha(p.read_bytes())
stamp=lambda x:sha(json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode())
def unique(x):
 assert len(x)==len(dict(x))
 return dict(x)
def decode(x):return json.loads(x,object_pairs_hook=unique)
def read(f):return decode(f.read_bytes())
def lines(f):return list(map(decode,f.read_bytes().splitlines()))
def csvout(name,t):
 with (O/name).open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,list(t[0]));w.writeheader();w.writerows(t)
assert h(D/'MANIFEST.sha256')=='8eabf92e97e7289bd9f159733d03a6cb77180d9ff514736041997e32a24643fd'
files={l[66:]:l[:64] for l in (D/'MANIFEST.sha256').read_text().splitlines()}
assert files=={str(f.relative_to(D)):h(f) for f in D.rglob('*') if f.is_file() and f.name!='MANIFEST.sha256'} and len(files)==104
for n in ['plan.json','blind.jsonl']:assert h(P/n)==h(D/n)
ctx=read(D/'context.json')
assert ctx['doc']==doc and ctx['pairs']==h(P/'pairs.json') and ctx['manifest']==h(P/'MANIFEST.sha256')
assert ctx['code']=={p.name:h(p) for p in Path('competitionrun').iterdir() if p.is_file()}
assert ctx['code']['TASK.md']=='926e568e8fc11a68d401e64f276525d37156d1deeffcd155d21f442421ac464f'
pairs=read(P/'pairs.json');plan=read(D/'plan.json')['rows'];ids=[c['id'] for c in plan]
assert len(set(ids))==len(plan)==96
assert [p['seq'] for p in pairs]==[s for s in (4,7,12,14,20,23,25,33,35,42,45,50) for j in range(4)]
for j,p in enumerate(pairs):assert {p['id'],p['neutral']}==set(ids[2*j:2*j+2])
m='da4ac33c402382b8cfcf77fcbfc82e05a2857581657b5f69d968139827a03510'
previous=None;before=0;gpu=None;end=0
names=['blind.jsonl','plan.json','context.json']
for step,n,expected in [('plan',0,'2c4b33b26c71afb196515937f9de3d0c12e64e0b18eeb8afda531e1b7f908287'),('pilot',16,'5782342cc7b15d7d55abe8b237462df1a5f147493a0dc3c392bacafe00dd78f3'),('rest',96,'4d35455e2a7336b7858d174eed3cfa2624b9c9d7c8f78fa59ebf33f62ff03460')]:
 if n:
  s=read(D/(step+'.json'))
  assert s['stage']==step and s['ids']==ids[before:n] and s['forwards']==64*(n-before)
  assert s['layers']==224 and s['mount']==s['exit_mount']==m and end<s['start']<s['end']
  assert s['device']==1 and s['name']=='NVIDIA A100-SXM4-80GB'
  if gpu:assert gpu==s['gpu_hash']
  gpu=s['gpu_hash'];end=s['end']
  print(step,n-before,round(s['peak']/2**20,1),'MiB',*[datetime.datetime.fromtimestamp(s[k],datetime.timezone.utc).isoformat() for k in ('start','end')])
  names+=[step+'.json']+['runs/'+i+'.json' for i in ids[before:n]]
 f=D/(step+'.lock')
 assert h(f)==expected
 assert read(f)==dict(stage=step,doc=doc,ids=ids[:n],previous=previous,forwards=64*n,private_rows=64*n,files={k:files[k] for k in names})
 before=n;previous=expected
assert set(files)==set(names)|{'plan.lock','pilot.lock','rest.lock'}
orig={p['id'] for p in pairs}
table=[];records=[];textcheck={};rankn=0
panel={p['id']:p for p in lines(D/'blind.jsonl')}
ev={(int(x['seq']),int(x['target'])):x['N_zero_based'] for x in csv.DictReader(open('topicdiag/items.tsv'),delimiter='\t')}
for c in plan:
 i=c['id'];r=read(D/'runs'/(i+'.json'));y,=r['tokens'];t,=r['texts']
 assert r['mount']==m and r['arm']=='TRI' and r['canvas']==stamp(c) and r['id']==i and r['wall']>0
 buf=c['prefix']+c['headers'][0];a=len(buf);buf+=[5]*96
 assert r['spans']==[[a,a+95]] and len(r['trace'])==64 and len(y)==96
 free=set(range(a,a+96));nt=0
 for j,z in enumerate(r['trace'],1):
  assert z['t']==j and z['x_sha256']==stamp(buf)
  rows=z['rank'];nt+=len(rows)
  assert len(rows)==len(free) and {q for q,v,e in rows}==free
  assert all(type(v)==int and 0<=v<155136 and v not in (0,1,5,6) and 0<=float.fromhex(e)<13 for q,v,e in rows)
  ordered=sorted(rows,key=lambda x:(float.fromhex(x[2]),x[0]))
  assert rows==ordered
  commits=[item[:2] for item in ordered[:2 if j<=32 else 1]]
  assert commits==z['commits'] and re.fullmatch('[a-f0-9]{64}',z['row'])
  for q,v in commits:buf[q]=v;free.remove(q)
  assert z['z_sha256']==stamp(buf)
 assert buf[a:]==y and not free and nt==2608
 rankn+=nt
 if i in orig:
  ref=read(A/'memory_topic_recognition_01/free/TRI'/(i+'.json'))
  assert dict(r,wall=ref['wall'])==ref
  l=read(A/'memory_length_evidence_01/length/TRI'/(i+'.json'))['natural']
  b=read(A/'memory_boundary_01/runs'/(i+'.json'))['natural']
  assert l['tokens']==b['tokens']==y and l['text']==b['text']==t
  for z,v in zip(r['trace'],l['rounds'],strict=True):
   assert (z['t'],z['x_sha256'],z['z_sha256'],z['rank'],z['commits'],z['row'])==(v['t'],v['before'],v['after'],v['rank'],[u[:2] for u in v['write']],v['write'][0][2][0])
  for z,v in zip(r['trace'][48:],b['steps'],strict=True):
   assert (z['t'],z['x_sha256'],z['z_sha256'],z['commits'][0])==(v['t'],v['before'],v['after'],[a+v['write'][0],v['write'][1]])
 seq=tuple(y[:(y+[2]).index(2)])
 assert textcheck.setdefault(seq,t)==t and (seq or not t)
 binding=stamp([i,'natural',y,t])
 table.append(dict(id=i,binding=binding,stage='pilot' if i in ids[:16] else 'rest',original=i in orig,trace_sha=stamp(r['trace']),ranks=nt,commits=96,rounds=64,raw_sha=files['runs/'+i+'.json']))
 pair=next(p for p in pairs if i in (p['id'],p['neutral']))
 s,j=pair['seq'],pair['target']
 txt=panel[i]['content'];data=json.JSONDecoder().raw_decode(txt.split('\nDATA\n')[1])[0];topic=json.loads(txt.split('\nTOPICS\n')[1].splitlines()[0])[0]
 first=min(int(key.split('/')[1]) for p in pairs if p['seq']==s for key in p['edits'])
 records.append(dict(binding=binding,seq=s,target=j,topic=topic,E=ev[s,j],O=data['O'],N=[[k,*row] for k,row in enumerate(data['N'],first)],output=t))
assert len({r['binding'] for r in records})==96
csvout('traces.csv',table)
records.sort(key=lambda r:sha(('review-v1-'+r['binding']).encode()))
(O/'reading.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in records))
print('96 complete, 6144 rounds,',rankn,'rank entries, 9216 commits, 48 exact historical controls excluding wall, 3072 length rounds, 768 boundary suffix commits')
