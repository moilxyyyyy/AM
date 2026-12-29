"""Run from the result tree. No imports from any producer, scorer or repository module."""
from pathlib import Path
import csv,json,hashlib,datetime,math,re,itertools
assert __debug__
O=Path(__file__).resolve().parent
D=Path('experiment_artifacts/memory_evidence_localization_01')
B=D.parent/'ab_maskfix_b13'
P=D.parent/'memory_competition_01'
H=Path('localization')
def h(b):return hashlib.sha256(b).hexdigest()
def fmt(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def stamp(v):return h(fmt(v).encode())
def read(p):return json.loads(p.read_bytes())
def lines(p):return list(map(json.loads,p.read_bytes().splitlines()))
def csvout(name,rows):
 with (O/name).open('w',newline='',encoding='utf-8-sig') as f:
  w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
tip='7516b15d6264944e0190979ad6245ce6cf5e1207'
doc='96de3e86cd893c2e46b51252e66b5560b3140c17'
base='fe49278f2743925058734e397ae5872beecc7f44'
assert h((H/'TASK.md').read_bytes())=='874018a45e6a9f6f253f7d845bee0d334622028535b8cf59978288eb736bee9a'
record=read(O/'github.json')
assert [(i,j) for i,j,k in record['chain']]==[(tip,[doc]),(doc,[base])]
blobs={p:v for v,p in (x.split('  ',1) for x in (O/'blobs.txt').read_text().splitlines())}
for p,v in blobs.items():
 b=Path(p).read_bytes();assert hashlib.sha1(('blob %d\0'%len(b)).encode()+b).hexdigest()==v,p
assert len(record['added'])==252 and all(blobs[p]==v and Path(p).stat().st_size==n and Path(p).is_relative_to(D) for p,v,n in record['added'])
man=D/'MANIFEST.sha256'
assert h(man.read_bytes())=='2bbbb83b20d115d7ffba2e7811dfd234373b7f074523fcd153c8ed70bba9e47d'
files={str(p.relative_to(D)):h(p.read_bytes()) for p in D.rglob('*') if p.is_file() and p!=man}
assert len(files)==251 and man.read_text()==''.join(files[k]+'  '+k+'\n' for k in sorted(files))
print('verified',len(blobs),'blobs, 252 additions, manifest + 251 files')
c=read(D/'context.json')
assert c['doc']==doc and c['base']==base and c['code']=={p.name:h(p.read_bytes()) for p in H.iterdir() if p.is_file()}
raw=lines(B/'infer/inputs.jsonl')
groups=read(B/'maps/infer.json')
fit=lines(B/'freeze/train.jsonl')
g={groups[x['request_id']]['group_key'] for x in raw}
assert len(g)==len(raw)==57 and len(fit)==926 and not g.intersection(x['group_key'] for x in fit)
jobs=lines(D/'blind.jsonl')
order=[b['id'] for b in jobs]
pl=read(D/'plan.json')
assert (pl['arm'],pl['eos'],pl['special'])==('TRI',2,[0,1,2,6])
assert order==[p['id'] for p in pl['rows']] and len(order)==len(set(order))==242
idx={z['id']:z for z in pl['rows']}
assert order[:2]==c['sentinels']==['976476b9310a1024382f806f','2d45726954524cfe033d69cd']
for b in jobs[:2]:
 assert b in lines(P/'blind.jsonl') and idx[b['id']] in read(P/'plan.json')['rows']
prom=jobs[0]['content'].split('\nTOPICS\n')[0]
note='Each N row is [row_index,mark,role,text]. Indices start at 0. A 1 marks a user row to consult for this topic. A 0 gives no hint and does not rule out evidence. Read the whole dialogue. Do not output indices or marks.'
ev=list(csv.DictReader((H/'evidence.tsv').open(),delimiter='\t'))
seqs=[1,5,8,10,15,16,19,21,24,27,28,32,38,39,41,46,47,48,52,55]
assert [(int(e['seq']),int(e['target'])) for e in ev]==list(itertools.product(seqs,range(2)))
assert set(seqs).isdisjoint({4,7,12,14,20,23,25,33,35,42,45,49,50})
pos=read(D/'positions.json');assert len(pos)==80
marktable=[];inds={};test={};protected=0;atot=0;ctot=0;rowcount=0
for j,key in enumerate(pos):
 e=ev[j//2];s=int(e['seq']);t=int(e['target']);E=list(map(int,e['E'].split(',')))
 x=raw[s-1];kind=['front','near'][j%2]
 assert (key['seq'],key['target'],key['E'],key['kind'],key['category'])==(s,t,E,kind,e['class'])
 assert all(x['N'][n][0]=='user' for n in E)
 if t:assert set(E).isdisjoint(pos[j-2]['E'])
 triple=jobs[j*3+2:j*3+5]
 assert [z['id'] for z in triple]==sorted([key[k] for k in 'ACL'],key=lambda i:stamp(['order-2701',i]))
 m={b['id']:b for b in triple};vals={};texts={}
 for arm in 'ACL':
  i=key[arm];b=m[i];msg=b['content'];texts[arm]=msg
  assert b==dict(id=h((msg+'\n1').encode())[:24],n=1,content=msg)
  head,tail=msg.split('\nDATA\n')
  if kind=='front':head,topic=head.split('\nTOPICS\n')
  else:tail,topic=tail.split('\nTOPICS\n')
  assert head==prom+('' if arm=='A' else '\n'+note) and topic==fmt([e['topic']])
  o=json.loads(tail)
  assert tail==fmt(o).replace('<',r'\u003c').replace('>',r'\u003e')
  assert o['O']==x['O'] and o['H']==o['D']==[] and len(o['N'])==len(x['N'])
  tokens=idx[i]['prefix']; assert idx[i]['headers']==[[326,152861,348,143,326]]
  if arm=='A':assert o['N']==x['N'];atot+=len(tokens)
  else:
   # Infer row coordinates from digit/comma/speaker patterns on the ENTIRE public prefix.
   coords=[]
   for q in range(4,len(tokens)-5):
    if tokens[q-1]==139 and tokens[q] in (143,144) and tokens[q+1]==3774 and (tokens[q+2:q+4]==[4169,9349] or tokens[q+2:q+5]==[712,14300,9349]):
     coords.append(q)
   assert len(coords)==len(o['N']),(j,arm,len(coords))
   for n,(row,q) in enumerate(zip(o['N'],coords,strict=True)):
    flag=int(n in E and arm=='L'); role=x['N'][n][0]
    assert row==[n,flag,*x['N'][n]]
    digits=[143+int(a) for a in str(n)]
    assert tokens[q-len(digits)-1:q-1]==digits and tokens[q]==143+flag
    assert (tokens[q+2]==4169)==(role=='user')
    rowcount+=1
   vals[arm]=coords
  inds[i]=(s,t,kind,arm);test[i]=(e,x,E)
 a,b,l=[idx[key[y]]['prefix'] for y in 'ACL']
 co=vals['C'];assert co==vals['L']
 edits=[i for i,(u,v) in enumerate(zip(b,l,strict=True)) if u!=v]
 chars=[i for i,(u,v) in enumerate(zip(texts['C'],texts['L'],strict=True)) if u!=v]
 assert edits==[co[n] for n in E]==key['changed'] and chars==key['chars']
 assert [len(a),len(b)]==[key['base_len'],key['matched_len']]
 assert key['values']==[143,144] and key['protected']==stamp([v for n,v in enumerate(b) if n not in edits])
 for n,i,q in zip(E,chars,edits,strict=True):
  assert texts['C'][i]=='0' and texts['L'][i]=='1'
  marktable.append(dict(seq=s,target=t,kind=kind,N=n,role=x['N'][n][0],char=i,token=q,C=b[q],L=l[q],id=key['A']))
 protected+=len(b)-len(edits);ctot+=len(b)
assert len(marktable)==106 and protected==ctot-106
csvout('markers.csv',marktable)
print('80 triples',len(marktable),'marks',rowcount,'C/L N rows',atot,ctot,protected,'A C protected tokens')
mount='da4ac33c402382b8cfcf77fcbfc82e05a2857581657b5f69d968139827a03510'
names={'plan.json','positions.json','context.json','blind.jsonl'}
expected=['d749bb18be6c7828a59b73e9bea16c78db31272d1584f0a8b5ccb792606feb46','23999d8e323648e9d1139af32cb368622db8b57f36e1aaf3444be41b221b6b3c','ef5d86ba635e727815be0221bd0bb9a14b7206bf092a5bed9dc70e3257242993']
last=None;prior=0;dev=set();stop=0
for stage,n,hh in zip(['plan','pilot','rest'],(0,26,242),expected,strict=True):
 if n:
  s=read(D/(stage+'.json'));dev.add(s['gpu_hash'])
  assert s['ids']==order[prior:n] and s['stage']==stage and s['forwards']==(n-prior)*64
  assert s['layers']==224 and s['mount']==s['exit_mount']==mount
  assert s['device']==0 and s['name']=='NVIDIA A100-SXM4-80GB' and stop<s['start']<s['end']
  stop=s['end']; names.add(stage+'.json')
  names.update('runs/'+i+'.json' for i in s['ids'])
  print(stage,n-prior,s['forwards'],round(s['peak']/2**20,1),*[datetime.datetime.fromtimestamp(s[k],datetime.timezone.utc).isoformat() for k in ['start','end']])
 assert files[stage+'.lock']==hh
 assert read(D/(stage+'.lock'))==dict(stage=stage,ids=order[:n],doc=doc,previous=last,forwards=n*64,private_rows=n*64,files={k:files[k] for k in names})
 last=hh;prior=n
assert len(dev)==1 and set(files)==names|{'plan.lock','rest.lock','pilot.lock'}
result=[];texts={};reading=[]
for index,i in enumerate(order):
 f='runs/'+i+'.json';r=read(D/f);p=idx[i];y,=r['tokens'];t,=r['texts']
 assert r['id']==i and r['arm']=='TRI' and r['mount']==mount and r['canvas']==stamp(p) and r['wall']>0
 buf=p['prefix']+p['headers'][0];start=len(buf)
 assert 5 not in buf and start+96<=8192 and all(type(k) is int and 0<=k<155136 for k in buf)
 buf+=[5]*96
 assert len(y)==96 and len(r['trace'])==64 and r['spans']==[[start,start+95]]
 free=set(range(start,start+96));total=0;writes={}
 for j,q in enumerate(r['trace'],1):
  assert q['t']==j and q['x_sha256']==stamp(buf) and re.fullmatch('[0-9a-f]{64}',q['row'])
  rank=q['rank'];total+=len(rank)
  assert {k for k,v,e in rank}==free and len(rank)==len(free)
  assert all(type(k)==type(v)==int and 0<=v<155136 and v not in [0,1,5,6] and 0<=float.fromhex(e)<13 for k,v,e in rank)
  sorted_rows=sorted(rank,key=lambda u:(float.fromhex(u[-1]),u[0]))
  assert rank==sorted_rows and q['commits']==[v[:2] for v in sorted_rows[:2 if j<=32 else 1]]
  for k,v in q['commits']:
   free.remove(k);writes[k-start]=j;buf[k]=v
  assert q['z_sha256']==stamp(buf)
 assert total==2608 and not free and buf[start:]==y
 if index<2:
  for prev in [P/f,D.parent/'memory_topic_recognition_01/free/TRI'/(i+'.json')]:
   ref=read(prev);assert dict(ref,wall=r['wall'])==r
  for prev in [D.parent/'memory_boundary_01'/f,D.parent/'memory_length_evidence_01/length/TRI'/(i+'.json')]:
   ref=read(prev)['natural'];assert ref['tokens']==y and ref['text']==t
 end=(y+[2]).index(2);part=tuple(y[:end])
 assert texts.setdefault(part,t)==t and (part or not t)
 bind=stamp([i,'natural',y,t]);s,j,k,a=inds.get(i,('','','','sentinel'))
 result.append(dict(id=i,binding=bind,seq=s,target=j,kind=k,arm=a,end=end,EOS_round=writes.get(end),stage='pilot' if index<26 else 'rest',ranks=total,writes=len(writes),rounds=64,trace_sha=stamp(r['trace']),raw_sha=files[f]))
 if index>=2:
  e,x,E=test[i]
  reading.append(dict(binding=bind,seq=s,target=j,topic=e['topic'],E=E,required=e['required'],O=x['O'],N=x['N'],output=t))
assert len(set(r['binding'] for r in result))==242
csvout('traces.csv',result)
reading.sort(key=lambda y:stamp(['loc01-read',y['binding']]))
assert reading==lines(O/'reading.jsonl') and len(reading)==240
print('verified',len(result),'traces',*[sum(v[k] for v in result) for k in ['rounds','ranks','writes']],'rounds, rank entries, writes. Two exact historical controls excluding wall. 240 readings match.')
