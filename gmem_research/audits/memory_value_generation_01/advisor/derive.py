"""Post-seal only. From the repository root pass result.json, labels.jsonl and a fresh output directory."""
from replay import *
import numpy as np
from collections import Counter, defaultdict
import html
res,lab,out=map(P,sys.argv[1:]);out.mkdir(exist_ok=True)
assert dig(lab)=='8eadce4e2f4f2cbd537a47b245f94c91bc584b1a8c4b429d7a393decb22a7bc2'
R=read(res);V={v['binding']:v for v in lines(lab)}
assert dig(H/'labels.jsonl')==(H/'labels.sha256').read_text().split()[0]=='60827113e6f341c0bf8fae450524b4427c2bf9c73dd40dd6d0d63a5db930aed5'
hist={v['binding']:v for v in lines(H/'labels.jsonl')}
hv={r['id']:r for r in table(H/'votes.csv')};ht=table(H/'triples.csv')
assert len(hist)==len(hv)==240 and len(ht)==80
def binding(r):return stamp([r['id'],'natural',r['tokens'][0],r['texts'][0]])
def write(f,rows):
    with (out/(f+'.csv')).open('w',encoding='utf-8-sig',newline='') as stream:
        wr=csv.DictWriter(stream,fieldnames=list(rows[0]))
        wr.writeheader();wr.writerows(rows)
def checkstat(s,vals):
    agg=defaultdict(list)
    for u,x in vals:agg[u].append(x)
    d={str(u):sum(agg[u])/len(agg[u]) for u in sorted(agg)}
    assert d==s['sources']
    a=list(d.values());n=len(a)
    assert abs(np.mean(a)-s['mean'])<1e-11
    assert s['sign']==[sum(v>0 for v in a),a.count(0),sum(v<0 for v in a)]
    for u in d:assert abs(s['loo'][u]-(sum(a)-d[u])/(n-1))<1e-11
    b=np.random.Generator(np.random.PCG64(2701)).choice(a,(10000,n)).mean(axis=1)
    assert np.allclose(s['interval'],np.percentile(b,[2.5,97.5],method='linear'),atol=1e-11,rtol=0)
prior={};prior_strata=defaultdict(list)
for k,z in zip(read(L/'positions.json'),ht,strict=True):
    for a in 'ACL':
        i=k[a];assert z[a]==i
        rec=run(L,i);h=binding(rec)
        assert hv[i]['binding']==h and hv[i]['output']==rec['texts'][0] and z[a+'_fact']==hv[i]['fact']==hist[h]['fact']
        prior_strata[k['seq'],k['target']].append(hist[h])
        if a=='A':prior[i]=hist[h]
S=[1,33,49,56,60,64];votes=[];deltas=[];triples=[];flow=[];time=[];cards=[];obs={}
ev={(int(e['seq']),int(e['target'])):e for e in table(P('valuegen/evidence.tsv'),'\t')}
src=lines(B/'infer/inputs.jsonl')
for k in read(D/'positions.json'):
    s,j=k['seq'],k['target'];panel='new' if k['history']=='new' else 'old'
    base=dict(panel=panel,seq=s,target=j,kind=k['kind'],history=k['history'],category=k['category'])
    if panel=='old':
        zz=prior_strata[s,j]
        assert len(zz)==6 and k['history']==('empty6' if all(q['fragment'] for q in zz) else 'hit' if any(q['focus']=='target' for q in zz) else 'off')
    row=base.copy();e=ev[s,j];local={}
    for a in 'ABV':
        i=k[a];r=run(D,i);v=V.pop(binding(r));t=r['texts'][0];y=r['tokens'][0]
        end=next((p for p,x in enumerate(y) if x==2),96)
        try:o=json.loads(t)
        except ValueError:o=None
        valid=end<96 and type(o)==list and len(o)==3 and all((type(w)==str and bool(w.strip())) or (p==2 and w is None) for p,w in enumerate(o))
        local[a]=dict(yes=int(v['fact']=='yes'),units=sum(v['atoms']),plain=int(v['plain']),legal=int(valid),focus=v['focus'],old_yes=int(a=='A' and panel=='old' and prior[i]['fact']=='yes'))
        row.update({a:i,a+'_fact':v['fact'],a+'_focus':v['focus'],a+'_units':sum(v['atoms']),a+'_output':t})
        T=R['timeline'][i];start=r['spans'][0][0]
        written={p-start:u['t'] for u in r['trace'] for p,b in u['commits']}
        assert end==T['end'] and T['write_end']==written.get(end) and T['hidden']==sum(b!=2 for b in y[end+1:])
        tr=dict(**base,arm=a,id=i,fragment=v['fragment'],end=end,write=T['write_end'],hidden=T['hidden'],first_commit=written[0],first_value=y[0])
        for u in r['trace']:
            n=u['t'];cand={p-start:b for p,b,h in u['rank']}
            vals=[cand.get(p,y[p]) for p in range(8)]
            if n in S:
                assert T['rounds'][str(n)]==dict(head8_eos=vals.count(2),head8_locked=sum(written[p]<n for p in range(8)),end_candidate=cand.get(end))
            for m,b in [('p0',vals[0]),('eos8',vals.count(2)),('locked8',sum(written[p]<n for p in range(8))),('endPick',cand.get(end))]:
                tr[m+'_'+str(n)]=b
        time.append(tr)
        vote=dict(**base,arm=a,id=i,topic=e['topic'],E=e['E'],required=e['required'],rubric=e['atoms'],output=t,**v,end=end,EOS_write=T['write_end'],hidden=T['hidden'],legal_AB=valid if a!='V' else '',units=sum(v['atoms']))
        votes.append(vote)
        if i in prior:
            z=prior[i];changed=[f for f in z if f not in ('reason','binding') and v[f]!=z[f]]
            deltas.append(dict(**base,id=i,binding=v['binding'],output=t,before=z['fact'],after=v['fact'],changes=compact({f:[z[f],v[f]] for f in changed}),old_reason=z['reason'],reason=v['reason']))
    for code in ['VB','VA','BA']:
        b,a=code;before,after=local[a],local[b]
        move=('keep' if after['yes'] else 'loss') if before['yes'] else ('rescue' if after['yes'] else 'fail')
        row[code]=move
        flow.append(dict(**base,pair=code,A=k['A'],before=k[a],after=k[b],strict=move,focus=before['focus']+'->'+after['focus'],units=after['units']-before['units']))
    obs[k['A']]=local;triples.append(row)
assert len(deltas)==80 and len(time)==len(votes)==384 and not V
write('votes',votes);write('triples',triples);write('old_A',deltas);write('transitions',flow);write('rounds',time)
summary=[];sens=[]
for code,groups in R['results'].items():
    b,a=code
    for g,metrics in groups.items():
        for m,detail in metrics.items():
            f=1 if m in ('end','chars') else 100/3 if m=='units' else 100
            n=detail['n'];d=detail['delta'];den=n*(3 if m=='units' else 1)
            summary.append(dict(pair=code,group=g,metric=m,n=n,den=den,total0=detail['total'][0],total1=detail['total'][1],unit='tokens' if m=='end' else 'chars' if m=='chars' else 'pp',base=f*detail['levels'][0],compared=f*detail['levels'][1],delta=f*d['mean'],lo=f*d['interval'][0],hi=f*d['interval'][1],pos=d['sign'][0],zero=d['sign'][1],neg=d['sign'][2],sources=compact({i:f*v for i,v in d['sources'].items()}),leave_one_out=compact({i:f*v for i,v in d['loo'].items()})))
    for panel in ['new','old']:
        group=[t for t in triples if t['panel']==panel]
        for m in ['yes','units','plain']+(['legal'] if code=='BA' else []):
            means=groups[panel][m];vals=[(t['seq'],obs[t['A']][b][m]-obs[t['A']][a][m]) for t in group]
            checkstat(means['delta'],vals)
            assert means['total']==[sum(obs[t['A']][u][m] for t in group) for u in (a,b)]
        for t in group:
            def cat(u):
                d=obs[t['A']][u];return 'yes' if d['yes'] else d['focus']
            assert t['A'] in R['transitions'][code][panel+'_'+cat(a)+'->'+cat(b)]
        if panel=='old':
            for mode in ['current','historical']:
                m='old_yes' if mode=='historical' and a=='A' else 'yes'
                aa=sum(obs[t['A']][a][m] for t in group);bb=sum(obs[t['A']][b]['yes'] for t in group)
                sens.append(dict(pair=code,mode=mode,base=aa,compared=bb,delta_pp=100*(bb-aa)/80))
                assert all(obs[t['A']]['A']['yes']==obs[t['A']]['A']['old_yes'] for t in group)
write('sensitivity',sens);write('statistics',summary)
new=[obs[t['A']] for t in triples if t['panel']=='new']
assert [sum(o['V']['plain'] for o in new),sum(o['V']['plain']-o['B']['plain'] for o in new),sum(o['B']['legal'] for o in new)]==[0,0,13]
assert [R['decision']]+R['sensitivity']==['FORMAT_HOLD']*3
timeline=[]
for panel in ('new','old'):
 for a in 'ABV':
  for sub in ('all','fragment','body'):
   rows=[r for r in time if r['panel']==panel and r['arm']==a and (sub=='all' or r['fragment']==(sub=='fragment'))]
   for n in range(1,65):
    at=lambda k:[r[k+'_'+str(n)] for r in rows]
    timeline.append(dict(panel=panel,arm=a,subset=sub,round=n,n=len(rows),head8_n=len(rows)*8,head8_eos=sum(at('eos8')),head8_locked=sum(at('locked8')),p0_eos=at('p0').count(2),p0_locked=sum(r['first_commit']<n for r in rows),p0_mode=Counter(at('p0')).most_common(1)[0][0],p0_mode_count=Counter(at('p0')).most_common(1)[0][1],end_active=len(rows)-at('endPick').count(None),end_eos=at('endPick').count(2),end_written_now=sum(r['write']==n for r in rows),hidden=sum(r['hidden'] for r in rows)))
write('timeline',timeline)
print('Independent paired checks PASS. Historical strict labels unchanged. All 384 timelines matched.')
