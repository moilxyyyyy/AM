import csv,json,hashlib,collections,sys,statistics
from pathlib import Path
O=Path(__file__).resolve().parent
def data(name):return json.loads((O/name).read_bytes())
def lines(name):return list(map(json.loads,(O/name).read_bytes().splitlines()))
def getcsv(name):return list(csv.DictReader((O/name).open(encoding='utf-8-sig')))
def table(name,rows):
 with (O/name).open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
assert hashlib.sha256((O/'labels.jsonl').read_bytes()).hexdigest()=='60827113e6f341c0bf8fae450524b4427c2bf9c73dd40dd6d0d63a5db930aed5'
r=data('result.json');rows=r['rows']
assert len(rows)==80
tr={z['id']:z for z in getcsv('traces.csv')}
v={z['binding']:dict(z,R=n) for n,z in enumerate(lines('labels.jsonl'),1)}
reads={x['binding']:x for x in lines('reading.jsonl')}
def label(i):return v[tr[i]['binding']]
def metric_rows(r):
 for pair,b in r['results'].items():
  for g,stats in b.items():
   for k,m in stats.items():
    d=m['delta'];loo=d['loo']
    yield dict(pair=pair,group=g,metric=k,n=m['n'],sources=len(d['sources']),before=m['total'][0],after=m['total'][1],level0=m['levels'][0],level1=m['levels'][1],delta=d['mean'],low=d['interval'][0],high=d['interval'][1],pos=d['sign'][0],zero=d['sign'][1],neg=d['sign'][2],min_loo=min(loo.values(),default=None),max_loo=max(loo.values(),default=None))
if __name__=='__main__':
 print(r['decision'],r['sensitivity'])
 tab=list(metric_rows(r));table('metrics.csv',tab)
 for m in tab:
  if m['group']=='all' or m['metric']=='yes' and m['pair']=='LC':
   print(m['pair'],m['group'],m['metric'],m['n'],m['sources'],m['before'],m['after'],*(round(m[x]*100,2) for x in ['delta','low','high']),m['pos'],m['zero'],m['neg'])
 for pair in r['transitions']:
  print(pair,{k:len(v) for k,v in r['transitions'][pair].items()})
  print(r['results'][pair]['all']['yes']['delta']['sources'])
 for row in rows:
  k=row['key']
  print(k['seq'],k['target'],k['kind'][0],*[str(label(k[a])['R'])+':'+row[a]['focus'][0]+row[a]['fact'][0] for a in 'ACL'])
def status(x,y):
 return {(False,True):'rescued',(True,False):'damaged',(False,False):'failed',(True,True):'retained'}[x['yes'],y['yes']]
def category(x):return x['fact'] if x['focus']=='target' else x['focus']
pairs=['LC','LA','CA']
def export():
 triples=[];long=[];src=[];moves=[];flow=[]
 for row in rows:
  k=row['key'];z=dict(seq=k['seq'],target=k['target'],kind=k['kind'],E=str(k['E']),group=k['category'])
  for arm in 'ACL':
   i=k[arm];l=label(i);t=reads[l['binding']];f=row[arm]
   assert (t['seq'],t['target'],t['E'])==(k['seq'],k['target'],k['E'])
   z[arm]=i
   for j,b in [('R',l['R']),('focus',l['focus']),('fact',l['fact']),('EOS',f['end']),('output',t['output'])]:z[arm+'_'+j]=b
   long.append(dict(**{m:tr[i][m] for m in ['id','seq','target','kind','arm','end','EOS_round']},topic=t['topic'],E=k['E'],required=t['required'],output=t['output'],legal=f['legal'],**l))
  for pair in pairs:
   dst,org=pair
   x,y=row[org],row[dst];z[pair]=status(x,y)
   moves.append(dict(pair=pair,seq=k['seq'],target=k['target'],kind=k['kind'],A=k['A'],id0=k[org],id1=k[dst],status=z[pair],focus0=x['focus'],focus1=y['focus'],from_bin=category(x),to_bin=category(y),rival_yes=int(x['rival'] and y['yes']),yes_rival=int(x['yes'] and y['rival'])))
  triples.append(z)
 for pair in pairs:
  dst,org=pair;b=[m for m in moves if m['pair']==pair];main=r['results'][pair]['all']['yes']['delta']
  for s in main['sources']:
   part=[w for w in b if w['seq']==int(s)];assert len(part)==4
   plus=sum(w['rival_yes'] for w in part);minus=sum(w['yes_rival'] for w in part)
   totals={y:sum(z['status']==y for z in part) for y in ['rescued','retained','damaged','failed']}
   assert (totals['rescued']-totals['damaged'])/4==main['sources'][s]
   src.append(dict(pair=pair,seq=s,**totals,delta=main['sources'][s],leave_out=main['loo'][s],rival_yes=plus,yes_rival=minus,net_transfer=(plus-minus)/4))
  print(pair,'states',collections.Counter(x['status'] for x in b),'moves',[ (x['seq'],x['target'],x['kind'],x['A'],x['status']) for x in b if x['status']!='failed'])
  print('rival',collections.Counter(x['to_bin'] for x in b if x['focus0']=='rival'))
  print('same texts',sum(z[dst+'_output']==z[org+'_output'] for z in triples))
  for attr in ['focus','bin']:
   x,y=('focus0','focus1') if attr=='focus' else ('from_bin','to_bin')
   cats=['target','rival','other','mixed','none','unclear'] if attr=='focus' else ['yes','partial','no','unclear','rival','other','mixed','none']
   for i in cats:
    for j in cats:
     sub=[z['A'] for z in b if z[x]==i and z[y]==j]
     flow.append(dict(pair=pair,mode=attr,origin=i,destination=j,count=len(sub),A=' '.join(sub)))
 print('All six fragments',[(p[0]['key']['seq'],p[0]['key']['target']) for p in [rows[q:q+2] for q in range(0,80,2)] if all(x[a]['fragment'] for x in p for a in 'ACL')])
 print('all arms fragments same placement',sum(all(x[a]['fragment'] for a in 'ACL') for x in rows))
 print('no yes across arms',sum(all(not x[a]['yes'] for x in rows[q:q+2] for a in 'ACL')for q in range(0,80,2)))
 print('no target across arms',sum(all(not x[a]['target'] for x in rows[q:q+2] for a in 'ACL')for q in range(0,80,2)))
 for a in 'ACL':
  print(a,'same topic pair text incl/excl fragments',sum(triples[j][a+'_output']==triples[j+2][a+'_output'] for j in range(80) if j%4<2),sum(triples[j][a+'_output']==triples[j+2][a+'_output'] and not rows[j][a]['fragment'] for j in range(80) if j%4<2))
  print('target not yes',collections.Counter((z[a]['omission'],z[a]['scope'],z[a]['relation'],z[a]['stale']) for z in rows if z[a]['target'] and not z[a]['yes']))
  print('wrong topic by early/late',[sum(z[a]['rival'] for z in rows if z['key']['target']==t)for t in [0,1]])
  print('short EOS write t',collections.Counter(tr[z['key'][a]]['EOS_round'] for z in rows if z[a]['fragment']))
  print('same-article two-position yes',sum(rows[j][a]['yes'] and rows[j+1][a]['yes'] for j in range(0,80,2)))
 for name,p in [('triples',triples),('votes',long),('sources',src),('moves',moves),('flow',flow)]:table(name+'.csv',p)
if __name__=='__main__':export()
