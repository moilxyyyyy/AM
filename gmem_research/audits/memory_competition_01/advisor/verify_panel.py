"""Run from pinned repository root. Independent of competitiondiag and production tokenization."""
import csv,hashlib,json,collections,sys,re,itertools
from pathlib import Path
assert __debug__
O=Path(__file__).resolve().parent
A=Path('experiment_artifacts')
D=A/'memory_competition_01_prep3'
P=A/'memory_topic_recognition_01/free'
B=A/'memory_boundary_01'
H=Path('competitiondiag')
sha=lambda b:hashlib.sha256(b).hexdigest()
read=lambda f:json.loads(f.read_bytes())
rows=lambda f:list(map(json.loads,f.read_bytes().splitlines()))
def dump(name,data):
 with (O/name).open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,list(data[0]));w.writeheader();w.writerows(data)
manifest=D/'MANIFEST.sha256'
assert sha(manifest.read_bytes())=='773b0cd32c98ee37f798056860d8d18bb64952709beced8007f7a589988fded5'
assert manifest.read_bytes()==''.join(sha(f.read_bytes())+'  '+f.name+'\n' for f in sorted(D.iterdir()) if f!=manifest).encode()
assert len(list(D.iterdir()))==7
rep=read(D/'report.json')
assert rep['code']=={p.name:sha(p.read_bytes()) for p in H.iterdir() if p.is_file()}
assert rep['code']['CURSOR_TASK.md']=='d351ec9cbf059cfc922731c5cdbdb09147c7ce88c4b537f92ec19fae39f40279'
assert rep['assets']==sha((B/'assets.json').read_bytes()) and rep['tokenizer']==read(B/'assets.json')['illada/tokenizer.json']
assert rep['packages']==dict(l.split() for l in (A/'memory_layers_01/proof/packages.txt').read_text().splitlines())
assert rep['prep']=='e95dd57c2af888bfcea770049bde74026cfbb633' and rep['base']=='085880661bea94be2ddab70dcfe8dc057d7a516f'
assert rep['code']['CURSOR_TASK_V2.md']=='3e0e1949d7e9a4f2a402f5fce1e98458b08fcd77de7d033adfbf42ff7f6370f7'
assert [rep[k] for k in ['forwards','requests','pairs','spans','status']]==[0,96,48,51,'WAIT_TEXT_REVIEW']
assert read(P/'TRI/plan.json')==read(B/'plan.json')
v1=A/'memory_competition_01_prep'
prior={r['id']:r for r in read(v1/'positions.json')['rows']}
e1=read(v1/'edits.json')
assert sha((v1/'MANIFEST.sha256').read_bytes())=='1245566864871783a4e7aba172e8054949a71fc818ae8b4c47c3dc0b34737439'
for l in (v1/'MANIFEST.sha256').read_text().splitlines():assert sha((v1/l[66:]).read_bytes())==l[:64]
src=rows(A/'ab_maskfix_b13/infer/inputs.jsonl')
keys=rows(P/'panel/key.jsonl')
orig={x['id']:x for x in rows(P/'panel/blind.jsonl')}
old={x['id']:x for x in read(P/'TRI/plan.json')['rows']}
bl=rows(D/'blind.jsonl');pairs=read(D/'pairs.json')
plan=read(D/'plan.json');ed=read(D/'edits.json');pos=read(D/'positions.json')
assert plan['arm']=='TRI' and plan['special']==[0,1,2,6] and plan['eos']==2
idx={x['id']:x for x in plan['rows']};inp={x['id']:x for x in bl}
assert list(idx)==list(inp) and len(idx)==len(bl)==len(plan['rows'])==96
assert len(pairs)==len(keys)==48
assert len(ed)==51 and all(len(set(x['delta']))==1 for x in ed.values())
# Independent enumeration by mixed-radix Cartesian product in source order.
assert all(t['delta']==[0,0] and t['matched']==[True,True] for t in ed.values())
assert all(not pos[k] for k in ['length_misses','span_misses','position_misses'])
assert rep['code']['CURSOR_TASK_V3.md']=='844444c86b425bc9729d3be5e7c4c76c6b8608d78b7c728f2474f775ae7efe12'
assert rep['code']['scenes.txt']=='9717ee92bafe6d970d319b1bdbec3dcd19a908d93202779d820892d79dad740d'
v2=A/'memory_competition_01_prep2'
assert sha((v2/'MANIFEST.sha256').read_bytes())=='28e95f15c6755f0584dbb5990d128b6988f4b9ebe20663d7c000ef73e54d2001'
for l in (v2/'MANIFEST.sha256').read_text().splitlines():assert sha((v2/l[66:]).read_bytes())==l[:64]
e2=read(v2/'edits.json')
changed=set('7/6 7/7 12/9 20/4 23/16 23/19 25/13 33/12 35/10 35/6 45/16 45/12 45/13 50/10 50/6'.split())
assert {k for k in ed if ed[k]['text']!=e2[k]['text']}==changed
total=0
for line in (H/'scenes.txt').read_text().splitlines()[1:]:
 name,body=line.split(' ',1)
 opts=[e.split('|') if j%2 else [e] for j,e in enumerate(re.split('[{}]',body))]
 unique=dict.fromkeys(map(''.join,itertools.product(*opts)))
 assert (e2[name]["text"] not in unique if name in changed else list(unique)==[e2[name]["text"]])
 total+=len(unique)
 assert 0<=ed[name]["index"]<len(unique)
 assert list(unique)[ed[name]['index']]==ed[name]['text']
assert total==210524
evidence={(int(x[0]),int(x[1])):set(map(int,x[2].split(','))) for x in list(csv.reader(open('topicdiag/items.tsv'),delimiter='\t'))[1:]}
# Allowed edits from the task; notation s: (N start, target 0, target 1).
scope={4:(11,[11],[12]),7:(6,[8,9,10],[6,7]),12:(8,[10],[8,9]),14:(6,[6,7],[8]),20:(4,[4],[6,7,8]),23:(16,[16],[18,19,20]),25:(10,[12,13,14],[10,11]),33:(8,[10,11,12],[8,9]),35:(6,[8,9,10],[6,7]),42:(10,[10,11],[12]),45:(12,[16,17,18],[12,13,14,15]),50:(6,[8,9,10],[6,7])}
def data(t):return json.JSONDecoder().raw_decode(t.split('\nDATA\n')[1])[0]
def gaps(x,seg):
 return [x[u:v] for u,v in zip([0]+[hi for lo,hi in seg],[lo for lo,hi in seg]+[len(x)])]
seen={};table=[];spans=[];actual_miss=[];badgaps=collections.Counter();order=[];failed=set()
for k,p,row in zip(keys,pairs,pos['rows'],strict=True):
 s,j,kind,i=k['seq'],k['target'],k['kind'],k['id'];m=p['neutral']
 start=scope[s][0];qs=scope[s][1+j];names=[f'{s}/{q}' for q in qs]
 assert p==dict(seq=s,target=j,kind=kind,id=i,neutral=m,edits=names)
 assert not set(qs)&evidence[s,j] and evidence[s,1-j]<=set(qs)
 a,b=inp[i]['content'],inp[m]['content']
 assert inp[i]==orig[i] and all(inp[t]==dict(id=sha((inp[t]['content']+'\n1').encode())[:24],n=1,content=inp[t]['content']) for t in (i,m))
 order.extend([i,m] if (j==0)==(kind=='front') else [m,i])
 x,y=data(a),data(b)
 assert x['O']==src[s-1]['O'] and x['H']==x['D']==[] and x['N']==src[s-1]['N'][start:start+len(x['N'])]
 assert seen.setdefault((s,j),y)==y
 for q,name in zip(qs,names):
  prev=x['N'][q-start][1]
  new=ed[name]['text']
  if (s,q)==(4,11):new='Good idea—'+new+', so adding raspberries sounds easy.'
  if (s,q)==(7,6):new='keep it pre-2019, '+new+'. got anything that fits the hidden-powered male antihero thing?'
  if (s,q)==(7,7):new='Got it—pre-2019'+new+prev[prev.index('. Before I list options:'):]
  x['N'][q-start][1]=new
  if kind=='front':spans.append(dict(seq=s,target=j,N=q,role=x['N'][q-start][0],original=prev,neutral=new,delta=ed[name]['delta'][0],candidate=ed[name]['index']))
 assert x==y
 def encode(obj):return json.dumps(obj,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c').replace('>',r'\u003e')
 assert a.replace(encode(data(a)),encode(x),1)==b
 assert idx[i]==old[i] and idx[i]['headers']==idx[m]['headers'] and row['id']==i and row['neutral']==m
 origx,alt=[idx[t]['prefix'] for t in (i,m)]
 assert row['prefix']==list(map(len,[origx,alt])) and all(set(t).isdisjoint({5}) and len(t)+len(idx[i]['headers'][0])+96<=8192 for t in [origx,alt])
 gap=[];r1,r2=row['ranges']
 for ra,rb in zip(r1,r2,strict=True):
  assert all(0<=u<v for u,v in [ra,rb])
 assert row['widths']==[[v-u for u,v in r] for r in [r1,r2]]
 g1,g2=gaps(origx,r1),gaps(alt,r2)
 for num,(first,second) in enumerate(zip(g1,g2,strict=True)):
  if first!=second:
   gap.append(num);badgaps[s,j]+=1
 d=len(alt)-len(origx);assert d==sum(ed[name]['delta'][0] for name in names)
 assert r1==r2==prior[i]['ranges'][0] and row['protected']==[prior[i]['protected'][0]]*2
 assert len(r1)==len(qs) and all(t[1]<=u[0] for t,u in zip(r1,r1[1:]))
 assert all(type(w)==int and 0<=w<155136 for w in origx+alt)
 assert not d and not gap and row['exact'] is True
 ch={u for u,(v,w) in enumerate(zip(origx,alt,strict=True)) if v!=w}
 masks=[set(range(u,v)) for u,v in r1]
 assert all(m&ch for m in masks) and ch<=set.union(*masks)
 assert a.index('\nDATA\n')<a.index('\nTOPICS\n') if kind=='near' else a.index('\nDATA\n')>a.index('\nTOPICS\n')
 assert len(g1[-1])==len(g2[-1])
 match=not gap and r1==r2 and d==0
 assert match==row['exact']==(row['protected'][0]==row['protected'][1] and r1==r2)
 if not match:actual_miss.append(i)
 if d:failed.add((s,j))
 table.append(dict(seq=s,target=j,kind=kind,id=i,neutral=m,edit_N=qs,delta=d,original_ranges=r1,neutral_ranges=r2,prefix=len(alt),outside=len(alt)-sum(map(len,masks)),inside=sum(map(len,masks)),changed=len(ch),gap_ID_mismatch=gap,exact_from_public_tokens=match))
assert list(idx)==order and len(seen)==24 and len(spans)==51
assert actual_miss==pos['position_misses'] and sorted(x for x,v in ed.items() if any(v['delta']))==pos['length_misses']
dump('cases.csv',table);dump('edits.csv',spans)
print('48 original plan and prompt checks, 96 unique IDs, 51 candidate index checks, 24 shared neutral DATA checks passed')
print('enumerated',total,'changed texts 15 / preserved 36')
print('miss 0 0 0, 102 nonempty changes on 48 pairs, no ID differences outside')
print({k:sum(e[k] for e in table) for k in ('prefix','outside','inside','changed')})
n=0
for j in range(0,48,2):
 a,b=table[j:j+2]
 assert a['kind']=='front' and b['kind']=='near' and (a['seq'],a['target'])==(b['seq'],b['target'])
 for (x,y),(s,t) in zip(a['original_ranges'],b['original_ranges'],strict=True):
  for k in ['id','neutral']:
   assert idx[a[k]]['prefix'][x:y]==idx[b[k]]['prefix'][s:t]
  n+=1
assert n==51
print('all 51 original and neutral token slices agree across placements')

baseplan={r['id']:r for r in read(v2/'plan.json')['rows']}
baseinputs={r['id']:r for r in rows(v2/'blind.jsonl')}
summary=[];kept=0
for pair,base,r,r2 in zip(pairs,read(v2/'pairs.json'),pos['rows'],read(v2/'positions.json')['rows'],strict=True):
 a,b=pair['neutral'],base['neutral']
 assert dict(pair,neutral=b)==base and r['ranges']==r2['ranges'] and r['protected']==r2['protected']
 assert idx[pair['id']]==baseplan[pair['id']]
 mask=set()
 for k,(u,v) in zip(pair['edits'],r['ranges'][1],strict=True):
  x=idx[a]['prefix'][u:v];y=baseplan[b]['prefix'][u:v]
  assert (x!=y)==(k in changed)
  if k in changed:mask.update(range(u,v))
  summary.append(dict(id=pair['id'],kind=pair['kind'],N_key=k,status='changed' if x!=y else 'kept',start=u,end=v,token_diffs=sum(t!=w for t,w in zip(x,y,strict=True)),V2=e2[k]['text'],V3=ed[k]['text']))
 assert all(t==w or n in mask for n,(t,w) in enumerate(zip(idx[a]['prefix'],baseplan[b]['prefix'],strict=True)))
 if not mask:
  assert a==b and r==r2 and idx[a]==baseplan[b] and inp[a]==baseinputs[b]
  kept+=1
 else:assert a!=b
assert kept==22 and len(summary)==102 and sum(t['status']=='kept' for t in summary)==72
dump('cross_version.csv',summary)
print('V2/V3: 22 unchanged pairs, 72 unchanged spans, 30 revised instances, no collateral token changes')
