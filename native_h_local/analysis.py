"""Route A uses rebuilt FULL and 0B row keys. Run with -I -B. No model calls."""
import sys,io,statistics
from pathlib import Path
from collections import Counter
from itertools import chain
sys.path.insert(0,str(Path(__file__).resolve().parent))
from bind import *
def main():
 fit,cases,_=get()
 old={int(x['i']):x for x in csvrows(R/'native_h_repair/cases.csv')}
 typ={int(x.split()[0]):x.split()[1] for x in lines(A/'dev.txt')}
 train={}
 for i,(op,t,r,a) in fit.items():
  mask=t['O'].replace('-','U').replace('+','U')
  assert old[i]['same']==str(int(r['original']==t['target_sha256']))
  train[i]=dict(i=i,uid=r['uid'],kind=a['typ'],op=op,mask=mask,r=mask.count('R'),k=mask.count('K'),u=mask.count('U'),
     tail=r['plan']['n'],before=int(old[i]['effective0']),changed=1-int(old[i]['same']),eligible=int(op!='-'))
 assert len({x['uid'] for x in train.values()})==309
 ix=json.loads((R/'native_h0/inputs.json').read_bytes())
 dev=jl(R/ix['dev'][0]);uids=json.loads((R/ix['maps'][0]).read_bytes())
 ids=[uids[d['request_id']]['uid'] for d in dev]
 assert len(set(ids)|{x['uid'] for x in train.values()})==366
 out=[];matches={}
 for i,(op,c,tags,ref,level,pan,vs) in cases.items():
  mapping={int(x['action'].split(':')[1]):x['semantic'][0] for x in pan if not x['action'].startswith('ADD')}
  mask=''.join(mapping[j] for j in range(len(dev[i-1]['O'])))
  r,k=mask.count('R'),mask.count('K')
  add=sum(x['semantic']=='ADD' for x in pan)
  groups={name:[] for name in ['coarse','family','main','prior','repaired','changed','same_type','clear','exact_k','layout','layout_add']}
  for j,x in train.items():
   if x['r']==r and bool(k)==bool(x['k']) and x['kind']==typ[i]:groups['coarse'].append(j)
   if x['op']!=op:continue
   groups['family'].append(j)
   if x['r']!=r or bool(k)!=bool(x['k']):continue
   groups['main'].append(j)
   groups['prior' if x['before'] else 'repaired'].append(j)
   if x['changed']:groups['changed'].append(j)
   if x['kind']==typ[i]:groups['same_type'].append(j)
   if not x['u']:groups['clear'].append(j)
   if x['k']==k:groups['exact_k'].append(j)
   if x['mask']==mask:
    groups['layout'].append(j)
    if x['tail']==add:groups['layout_add'].append(j)
  matches[i]=groups
  item=dict(seq=i,uid=ids[i-1],kind=typ[i],op=op,mask=mask,core=int(c),add=add,r=r,k=k,example=ref,proximity=level,
            **{n:len(a) for n,a in groups.items()})
  sets=[]
  for tag,z,arm in zip(tags,vs,('old','new')):
   h=set(z['hits']);ok=z['valid']
   keep={v['row_key'] for v in pan if v['semantic']=='KEEP'}
   rem={v['row_key'] for v in pan if v['semantic']=='REMOVE'}
   adds={v['row_key'] for v in pan if v['semantic']=='ADD'}
   sets.append((keep&h,rem&h))
   nr,nk,na=len(rem&h),len(keep&h),len(adds&h)
   stale=ok and nr<r;lost=ok and nk<k
   state=('invalid' if not ok else {'C':'conflict','P':'weak','0':'absent'}[tag] if stale else
          'missing' if tag=='0' else 'partial' if tag=='P' else 'keep_loss' if lost else 'risk' if z['unsafe'] else 'updated')
   stats=dict(tag=tag,state=state,valid=int(ok),retired=nr,kept=nk,added=na,stale=int(stale),lost=int(lost),unsafe=int(z['unsafe']),
          missed=k-nk if ok else 0,all_kept=int(ok and nk==k),local=int(tag=='V' and not stale),positive=int(ok and not stale and not lost and not z['unsafe'] and na>0))
   item.update({arm+'_'+key:v for key,v in stats.items()})
  for j,name in enumerate(['keep','retire']):
   a,b=sets[0][j],sets[1][j]
   item[name+'_minus']=len(a-b);item[name+'_plus']=len(b-a)
  item['group']=('invalid' if not item['new_valid'] else 'persistent' if item['old_stale'] and item['new_stale'] else 'relapse' if item['new_stale'] else 'gain' if item['old_stale'] and item['new_state']=='updated' else 'cleared_other' if item['old_stale'] else 'still_clear')
  out.append(item)
 return list(train.values()),out,matches
def summary(train,out):
 def describe(rows):
  def coverage(field):
   a=[x[field] for x in rows]
   return dict(nonzero=sum(bool(v) for v in a),median=statistics.median(a),min=min(a),max=max(a),zero=[x['seq'] for x in rows if not x[field]])
  return dict(n=len(rows),ids=[x['seq'] for x in rows],coverage={f:coverage(f) for f in 'coarse family main prior repaired changed same_type clear exact_k layout layout_add'.split()},
   sums={f:sum(x[f] for x in rows) for f in ['r','k','keep_minus','keep_plus','retire_minus','retire_plus']+[arm+'_'+k for arm in ('old','new') for k in 'valid retired kept added stale lost unsafe missed local positive'.split()]},
   moves=Counter(x['old_tag']+x['new_tag'] for x in rows),old=Counter(x['old_state'] for x in rows),new=Counter(x['new_state'] for x in rows))
 return dict(operations=Counter(x['op'] for x in train),types=Counter(x['kind'] for x in train),
     effective=sum(x['before'] for x in train),eligible=sum(x['eligible'] for x in train),changed=sum(x['changed'] for x in train),
     all=describe(out),valid=describe([x for x in out if x['new_valid']]),groups={g:describe([x for x in out if x['group']==g]) for g in sorted({x['group'] for x in out})})
def flat(rows):
 s=io.StringIO();w=csv.DictWriter(s,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows);return s.getvalue()
def render():
 train,out,m=main()
 return {'training.csv':flat(train),'development.csv':flat(out),'matches.csv':flat([dict(seq=i,**{k:' '.join(map(str,t)) for k,t in z.items()}) for i,z in m.items()]),
 'summary.json':json.dumps(summary(train,out),indent=2,sort_keys=True)+'\n'}
if __name__=='__main__':
 for k,s in render().items():assert (D/k).read_bytes()==s.encode(),k
 print('A: full bytes reproduced')
