"""Audit both vote paths against previous terminal evidence. Exploratory copy and length checks."""
import csv,json,sys,hashlib
from pathlib import Path
from collections import Counter
D=Path(__file__).resolve().parent
R=D.parent
assert __debug__
def jl(p):return list(map(json.loads,p.read_bytes().splitlines()))
def table(p):return list(csv.DictReader(p.open()))
def main():
 src=jl(R/json.loads((R/'native_h0/inputs.json').read_text())['dev'][0])
 hist=R/'native_h_paired_review'
 old=R/'gmem_research/audits/native_h1/advisor'
 ref={(v['arm'],int(v['seq'])):v for v in table(hist/'sources.csv')}
 dev=table(D/'development.csv')
 matches=table(D/'matches.csv')
 lookup={x['key']:x for p in ('native_h1','native_h_paired') for x in jl(R/'experiment_artifacts'/p/'queue.jsonl')}
 cols=table(D/'copy.csv')
 groups={}
 for d,b,t in zip(dev,table(D/'bindings.csv'),cols,strict=True):
  assert d['seq']==b['seq']==t['seq']
  i=int(b['seq']);o=src[i-1]['O']
  for arm,name,key in [('INTACT','old','intact_key'),('PAIRED','new','paired_key')]:
   a=ref[arm,i]
   for x,y in [('kept','KEEP'),('retired','REMOVE'),('added','ADD'),('lost','lost_keep'),('stale','active_stale'),('unsafe','unsafe'),('valid','valid')]:
    assert int(d[name+'_'+x])==int({'True':'1','False':'0'}.get(a[y],a[y]))
   if a['valid']=='False':continue
   p=json.loads(lookup[b[key]]['text'])
   assert int(t[name+'_full_copy'])==int(a['whole_old'])
   assert int(t[name+'_only_old_values'])==int(bool(p) and {row[0] for row in p}<={row[0] for row in o})
   assert int(t[name+'_stale_verbatim'])==int(any(x in p and s=='R' for x,s in zip(o,d['mask'],strict=True)))
   assert int(t[name+'_stale_verbatim'])==int(d[name+'_stale'])
  if int(d['k'])>0:
   for g in ['mixed']+(['mixed_valid'] if int(d['new_valid']) else []):
    x=groups.setdefault(g,dict(ids=[],totals=Counter()))
    x['ids'].append(i)
    for col in ('old_local','new_local','old_positive','new_positive','old_kept','new_kept','k','new_lost','old_stale','new_stale'):x['totals'][col]+=int(d[col])
  if d['new_valid']=='0':continue
  for g,test in [('valid',True),('persistent',d['group']=='persistent'),('relapse',d['group']=='relapse'),('gain',d['group']=='gain'),('vanished',d['old_tag']=='C' and d['new_tag']=='0'),('absent_persistent',d['group']=='persistent' and d['new_tag']=='0'),('still_clear',d['group']=='still_clear')]:
   if not test:continue
   x=groups.setdefault(g,dict(ids=[],totals=Counter()))
   x['ids'].append(i)
   for k,v in t.items():
    if k!='seq' and not k.endswith('missing'):x['totals'][k]+=int(v)
   for k in ['old_lost','new_lost','old_kept','new_kept','k','new_missed']:x['totals'][k]+=int(d[k])
   c=int(ref['PAIRED',i]['calls'])-int(ref['INTACT',i]['calls'])
   x['totals'][('fewer' if c<0 else 'more' if c else 'equal')]+=1
   x['totals']['with_match']+=int(int(d['main'])>0)
   x['totals']['layout_add']+=int(int(d['layout_add'])>0)
   x['totals']['each_repaired']+=int(int(d['repaired'])>0)
 strategies={}
 for key in ('main','layout_add'):
  u=set(t for x in matches for t in x[key].split())
  assert u=={x['i'] for x in table(D/'training.csv') if any(x['op']==y['op'] and x['r']==y['r'] and bool(int(x['k']))==bool(int(y['k'])) and (key=='main' or x['mask']==y['mask'] and x['tail']==y['add']) for y in dev)}
  strategies[key]=len(u)
 return dict(groups=groups,distinct_train=strategies)
if __name__=='__main__':print(json.dumps(main(),indent=2,sort_keys=True))
