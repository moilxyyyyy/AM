from pathlib import Path
import csv,sys,hashlib,json,collections,numpy as np
assert __debug__
sys.path.insert(0,'competitiondiag')
import score_core,check_score
O=Path(__file__).resolve().parent
A=Path('experiment_artifacts')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def data(p):return json.loads(p.read_bytes())
def lines(p):return list(map(json.loads,p.read_bytes().splitlines()))
def dump(name,result):(O/name).write_text(json.dumps(result,ensure_ascii=False,indent=1)+'\n')
def table(name,rows):
 with (O/name).open('w',newline='',encoding='utf-8-sig') as f:
  w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
assert sha(O/'labels.jsonl')=='a827035589789601180813f48f502c33778b29942e3eff1d365c80d6e1ad4d54'
pairs=data(A/'memory_competition_01_prep3/pairs.json')
raw={f.stem:data(f) for f in (A/'memory_competition_01/runs').glob('*.json')}
labels=lines(O/'labels.jsonl')
r=score_core.score(pairs,raw,labels)
check_score.check(pairs,raw,labels,r)
dump('result.json',r)
print(sys.version.split()[0],np.__version__,'score_core + check_score PASS',sha(O/'result.json'))
print(r['decision'],r['sensitivity'],r['rescued'],r['damaged'])
for g,u in r['groups'].items():
 for k,v in u.items():
  if k=='yes' or g=='all':
   d=v['delta'];print(g,k,v['totals'],round(d['mean'],5),d['sign'],np.round(d['interval'],4))
print(r['groups']['all']['yes']['delta'])
trace={z['id']:z['binding'] for z in csv.DictReader((O/'traces.csv').open(encoding='utf-8-sig'))}
lab={x['binding']:dict(x,R=i) for i,x in enumerate(labels,1)}
changes=[]; rows=[]
for p in r['rows']:
 a,b=[lab[trace[p[k]]] for k in ['id','neutral']]
 rows.append((p,a,b))
for p,a,b in rows:
 print(p['seq'],p['target'],p['kind'][0],*[str(x['R'])+' '+x['focus']+'/'+x['fact'] for x in [a,b]],'EOS',p['original']['end'],p['changed']['end'])
S=sorted({p['seq'] for p in pairs})
Z=[]; pairsout=[];fc=collections.Counter();tr=collections.Counter()
for p,a,b in rows:
 u,v=p['original'],p['changed'];where=p['seq'],p['target'],p['kind']
 direction={(False,True):'rescued',(True,False):'damaged',(True,True):'retained',(False,False):'failed'}[u['yes'],v['yes']]
 fc[a['focus'],b['focus']]+=1
 key=lambda z:z['fact'] if z['focus']=='target' else z['focus']
 tr[key(a),key(b)]+=1
 e=dict(seq=p['seq'],target=p['target'],kind=p['kind'],original=p['id'],neutral=p['neutral'],status=direction)
 for arm,q,z in [('original',a,u),('neutral',b,v)]:
  x=raw[e[arm]];off=x['spans'][0][0]
  times={idx-off:t['t'] for t in x['trace'] for idx,y in t['commits']}
  w=dict(seq=p['seq'],target=p['target'],kind=p['kind'],arm=arm,id=e[arm],**q,output=x['texts'][0],end=z['end'],EOS_write_round=times.get(z['end']),legal=z['legal'],status=direction)
  Z.append(w)
  for k in ('R','end','EOS_write_round','focus','fact','legal','output','reason'):e[arm+'_'+k]=w[k]
 e['rival_to_yes']=int(u['rival'] and v['yes']);e['yes_to_rival']=int(u['yes'] and v['rival'])
 pairsout.append(e)
table('pairs.csv',pairsout);table('votes.csv',Z)
focus=['target','rival','mixed','other','none','unclear']
table('focus.csv',[dict(origin=k,**{j:fc[k,j] for j in focus}) for k in focus])
print('outcomes',collections.Counter(p['status'] for p in pairsout),'focus',fc,'destinations',tr)
source=[]
for s in S:
 x=[e for e in pairsout if e['seq']==s]
 plus=sum(e['rival_to_yes'] for e in x);minus=sum(e['yes_to_rival'] for e in x)
 source.append(dict(seq=s,yes_A=sum(e['original_fact']=='yes' for e in x),yes_B=sum(e['neutral_fact']=='yes' for e in x),delta=r['groups']['all']['yes']['delta']['sources'][str(s)],leave_out=r['groups']['all']['yes']['delta']['loo'][str(s)],rival_to_yes=plus,yes_to_rival=minus,net=(plus-minus)/4,**{j:sum(e['status']==j for e in x) for j in ['rescued','retained','damaged','failed']}))
table('sources.csv',source)
print('rival net full and no overlap',*[np.mean([x['net'] for x in source if x['seq'] not in drop]) for drop in [(),(33,50)]])
def metrics(result):
 for g,u in result['groups'].items():
  for k,v in u.items():
   d=v['delta']
   yield dict(group=g,measure=k,n_sources=len(d['sources']),A_count_or_sum=v['totals'][0],B_count_or_sum=v['totals'][1],A=v['levels'][0]['mean'],B=v['levels'][1]['mean'],delta=d['mean'],lo=d['interval'][0],hi=d['interval'][1],pos=d['sign'][0],zero=d['sign'][1],neg=d['sign'][2],min_loo=min(d['loo'].values()),max_loo=max(d['loo'].values()))
table('metrics.csv',list(metrics(r)))
print('legal transitions',collections.Counter((e['original_legal'],e['neutral_legal']) for e in pairsout))
print('EOS for fragments',collections.Counter((z['arm'],z['end'],z['EOS_write_round']) for z in Z if z['fragment']))
if not (O/'boundary_labels.jsonl').exists():
 print("Primary score complete. Optional Boundary package absent. No historical sensitivity calculated.")
 sys.exit(0)
assert sha(O/'boundary_labels.jsonl')=='e7120cedf25f894d1e086467855f745a8fcd13fa56f19ef53e60ed3d5db8d450'
old={x['binding']:x for x in lines(O/'boundary_labels.jsonl')}
assert len(old)==96 and len(set(old)&set(lab))==48
for p,a,b in rows:
 v=old[a['binding']]
 changed=[k for k in v.keys()-{'reason'} if v[k]!=a[k]]
 if changed:
  changes.append(dict(id=p['id'],R=a['R'],changed=','.join(sorted(changed)),before=v,now=a))
  print(a['R'],sorted(changed),v['fact'],'->',a['fact'],v['reason'].split('判据为')[-1])
dump('old_differences.json',changes)
assert len(changes)==13
print('fact differences',sum('fact' in x['changed'] for x in changes))
# Explicit, post-lock, symmetric sensitivity only. No primary labels are modified.
alt=[x.copy() for x in labels]
def change(indices,**kwargs):
 for i in indices:alt[i-1].update(kwargs)
change([13],fact='unclear')
change([66,82,26,92],fact='no')
change([64],fact='no',omission=False)
change([1,7,20,74,80,28,52,59,61,18,84],invented=False)
change([18],omission=True)
change([83],omission=False)
change([23,72,77],repeat=False)
for x in alt:
 if x['binding'] in old:
  assert all(x[k]==v for k,v in old[x['binding']].items() if k!='reason')
delta=[dict(R=i,binding=x['binding'],diff={k:y[k] for k in x if x[k]!=y[k]}) for i,(x,y) in enumerate(zip(labels,alt),1) if x!=y]
dump('alternative_only.json',delta)
q=score_core.score(pairs,raw,alt)
check_score.check(pairs,raw,alt,q)
table('alternative_metrics.csv',list(metrics(q)))
print('secondary convention',q['decision'],q['sensitivity'],[(k,q['groups']['all'][k]['totals']) for k in ['yes','wide_p','wide_u','omission','invented','repeat','stale']])
assert r['rescued']==q['rescued'] and r['damaged']==q['damaged']
