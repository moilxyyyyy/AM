from extract import *
extra=[];details=[];targets=[]
for j in range(0,len(rows),2):
 todo=rows[j:j+2];s=todo[0]['key']['seq'];t=todo[0]['key']['target']
 f=all(z[a]['fragment'] for z in todo for a in 'ACL')
 targets.append(dict(seq=s,target=t,category=todo[0]['key']['category'],six_fragments=f,
    any_target=any(z[a]['target'] for z in todo for a in 'ACL'),any_yes=any(z[a]['yes'] for z in todo for a in 'ACL'),
    **{a+'_'+k:sum(z[a][k] for z in todo) for a in 'ACL' for k in ('fragment','target','rival','yes')}))
 for z in todo:
  k=z['key'];arms={}
  for a in 'ACL':
   i=k[a]
   w=json.loads((Path('experiment_artifacts/memory_evidence_localization_01/runs')/(i+'.json')).read_bytes())
   arms[a]=w;trc=w['trace'];p=w['spans'][0][0];y=w['tokens'][0]
   commits={pos-p:u['t'] for u in trc for pos,val in u['commits']}
   ranking={v['t']:{pos-p:val for pos,val,ent in v['rank']} for v in trc}
   def predicted(t2,h):
    return y[h] if commits[h]<t2 else ranking[t2][h]
   end=z[a]['end']
   details.append(dict(seq=s,target=t,kind=k['kind'],arm=a,id=i,six_fragments=f,fragment=z[a]['fragment'],end=end,
    write_end=commits.get(end),first_write_eos=min((commits[h] for h in range(96) if y[h]==2),default=None),
    first_eight_at49=sum(commits[h]<49 and y[h]!=2 for h in range(8)),eos_before49=sum(commits[h]<49 and y[h]==2 for h in range(96)),
    head1_t=commits[1],head1_candidate_1=predicted(1,1),head1_candidate_49=predicted(49,1),
    visible_final_non_eos=sum(h!=2 for h in y[:end]),hidden_non_eos=sum(h!=2 for h in y[end+1:])))
  c,l=arms['C'],arms['L']
  def commit(r):return [a for u in r['trace'] for a in u['commits']]
  def first(c,l):return next((i for i,(u,vv) in enumerate(zip(c,l),1) if u!=vv),None)
  extra.append(dict(seq=s,target=t,kind=k['kind'],A=k['A'],C=k['C'],L=k['L'],both_frag=z['C']['fragment'] and z['L']['fragment'],
    same_text=c['texts']==l['texts'],same_tokens=c['tokens']==l['tokens'],same_ordered_writes=commit(c)==commit(l),
    first_commit_difference=first([u['commits']for u in c['trace']],[u['commits']for u in l['trace']]),
    first_value_difference=first(c['tokens'][0],l['tokens'][0])))
for n,b in [('target_summary',targets),('trajectory_extra',details),('cl_comparison',extra)]:table(n+'.csv',b)
for a in 'ACL':
 for isfrag in [True,False]:
  part=[z for z in details if z['arm']==a and z['fragment']==isfrag]
  print(a,isfrag,len(part),'end write',min(z['write_end'] for z in part),max(z['write_end'] for z in part),'hidden',sum(z['hidden_non_eos']>0 for z in part),
     'head1 EOS proposal 1,49',*[sum(z['head1_candidate_'+str(t)]==2 for z in part) for t in [1,49]],
     'EOS locked by 48 avg',round(statistics.mean(z['eos_before49'] for z in part),1))
for flag in [True,False]:
 p=[x for x in extra if x['both_frag']==flag]
 print('both_frag',flag,len(p),'same text, tokens, commits',*[sum(z[m] for z in p) for m in ['same_text','same_tokens','same_ordered_writes']])
print('per category',collections.Counter((x['category'],x['six_fragments']) for x in targets))
print('early late',collections.Counter((x['target'],x['any_target']) for x in targets))
# Post hoc, conditional on the final EOS, never a prospective classifier.
evo=[]
for x in details:
 if not x['fragment']:continue
 w=json.loads((Path('experiment_artifacts/memory_evidence_localization_01/runs')/(x['id']+'.json')).read_bytes())
 pos=w['spans'][0][0]+x['end']
 signal=[next(v for q,v,h in u['rank'] if q==pos) for u in w['trace'][:x['write_end']]]
 assert signal[-1]==2
 first=signal.index(2)+1
 stable=max([t+1 for t,v in enumerate(signal,1) if v!=2],default=1)
 evo.append(dict(id=x['id'],seq=x['seq'],target=x['target'],kind=x['kind'],arm=x['arm'],pos=x['end'],write=x['write_end'],
   first=first,stable=stable,**{'round_'+str(t):signal[t-1] for t in [1,33,49,56,60]}))
table('fragment_history.csv',evo)
for arm in 'ACL*':
 p=[u for u in evo if u['arm']==arm or arm=='*']
 print('fragment EOS position',arm,len(p),'EOS top choice t1,t33,t49,t56,t60',
       [sum(z['round_'+str(t)]==2 for z in p)for t in [1,33,49,56,60]],
       'stable after t56',sum(z['stable']>56 for z in p),'first EOS after t56',sum(z['first']>56 for z in p))
print('full N: min max pre',*[ (min(p[k] for p in json.loads(Path('experiment_artifacts/memory_evidence_localization_01/positions.json').read_text())),max(p[k] for p in json.loads(Path('experiment_artifacts/memory_evidence_localization_01/positions.json').read_text()))) for k in ('base_len','matched_len')])
