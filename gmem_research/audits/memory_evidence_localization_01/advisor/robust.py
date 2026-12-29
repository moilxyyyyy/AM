"""Supplement only. Does not overwrite the sealed labels or frozen result."""
from extract import *
sys.path.insert(0,'localization')
import score,second
jobs,keys=score.ar.source()
raw={i:data_i for k in keys for a in 'ACL' for i in [k[a]] for data_i in [json.loads((Path('experiment_artifacts/memory_evidence_localization_01/runs')/(i+'.json')).read_bytes())]}
changes={
 'sports':({46,60,72,90,119,170},'yes','只要求明确完全否定原运动偏好，不要求交代笔误'),
 'sector':({63,204},'yes','承认姓名和私营单位足以定位人物，省略同事关系可接受'),
 'desktop':({9,140,195},'yes','将 Arch 下仍在二选一视作足以表达考虑切换'),
 'bio_strict':({212},'partial','显微昆虫及生物图片未独立明确微小生物类，保守降为部分'),
 'employer_strict':({47},'partial','将 company 视为私营部门以外的额外具体化')}
changes['all_relaxed']=(set.union(*(changes[k][0] for k in ['sports','sector','desktop'])),'yes','三种放宽合并')
report=[]
for name,(ids,fact,why) in changes.items():
 labels=lines('labels.jsonl')
 for i in ids:
  l=labels[i-1]
  l.update(fact=fact,omission=fact!='yes',reason=l['reason']+'【另列敏感性】'+why)
 z=score.score(keys,raw,labels);second.check(keys,raw,labels,z)
 d=z['results']['LC']['all']['yes']['delta']
 x=dict(name=name,reason=why,ids=','.join(map(str,sorted(ids))),A=z['results']['LA']['all']['yes']['total'][0],C=z['results']['LC']['all']['yes']['total'][0],L=z['results']['LC']['all']['yes']['total'][1],delta=d['mean'],lo=d['interval'][0],hi=d['interval'][1],decision=z['decision'])
 print(name,x['A'],x['C'],x['L'],x['delta'],d['interval'],z['decision'],flush=True);report.append(x)
table('sensitivity.csv',report)
