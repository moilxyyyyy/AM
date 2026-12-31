"""Second route. Reconstruct carry-overs by matching complete triples; never use plan.drop."""
from pathlib import Path
import json,csv,hashlib
from collections import Counter
D=Path(__file__).resolve().parent
R=D.parents[2]
def read(t):return list(csv.DictReader((D/t).read_text().splitlines()))
def check(a,b,key):
    if a!=b:raise ValueError((key,a,b))
def unhex(s):return [] if s=='-' else [int(c,16) for c in s]
def lines(p):return list(map(json.loads,p.read_bytes().splitlines()))
def exact(o,y):
    bag=y.copy();a=[]
    for j,x in enumerate(o):
        if x in bag:bag.remove(x);a.append(j)
    return a
def run():
    for s in (D/'SEAL.sha256').read_text().splitlines():
        h,p=s.split();check(hashlib.sha256((D/p).read_bytes()).hexdigest(),h,p)
    index=json.loads((R/'native_h0/inputs.json').read_text())
    src={k:lines(R/index[k][0])for k in ['fit','train','gold','dev']}
    targets={x['uid']:x['target'] for x in src['train']if x['mode']=='FULL'}
    gold={x['request_id']:x['gold_items'] for x in src['gold']}
    result=json.loads((D/'summary.json').read_text())
    side={};matched=Counter()
    for name,ids,original in [('train','fit',src['fit']),('dev','dev',src['dev'])]:
        rows=read('training_cases.csv' if name=='train' else 'development_cases.csv')
        votes=read(ids+'.csv')
        check(len(rows),len(original),name);check(len(votes),len(rows),ids)
        groups={}
        for i,(v,row,f) in enumerate(zip(votes,rows,original),1):
            check(int(v['i']),i,'seq');check(int(row['i']),i,'order')
            r,k=unhex(v['r']),unhex(v['k'])
            if name=='train':
                o=f['old_items'];y=targets[f['uid']]
                copied=exact(o,y)
                a=copied+unhex(v['x'])+unhex(v['e'])
                stale=[j for j in r if j in a];lost=[j for j in k if j not in a]
                expressed=v['g'] not in ('p0','p1','p2','-')
                local=expressed and not stale
                good=local and not lost
                flags=dict(stale=len(stale),lost=len(lost),core=expressed,local=local,
                        coexists=expressed and bool(stale),effective=good,joint=good and len(k)>0,
                        clean=good and v['u']=='-',conservative=good and v['u']=='-' and i not in [3,32,69,134,145,174,199,206,234,255,265],
                        planned=len(o)-len(copied),literal=any(j in copied for j in r),whole=len(o)==len(copied))
                if r:
                    for bucket,selected in [('single',len(r)==1),('mixed',bool(k)),('no_U',v['u']=='-'),('no_K',not k)]:
                        if selected:
                            b=side.setdefault(bucket,Counter())
                            b.update(dict(n=1,stale=bool(stale),lost=bool(lost),effective=good,local=local,whole=flags['whole']))
            else:
                o=f['O'];y=gold[f['request_id']];a=exact(o,y)
                if i in (8,11,32,52,48,55):a.append({8:0,11:1,32:0,52:2,48:6,55:1}[i])
                seal=R/'gmem_research/audits/native_h1/advisor'
                seq=next(x for x in csv.DictReader((seal/'sources.csv').read_text().splitlines()) if int(x['seq'])==i and x['arm']=='INTACT')
                j=lines(seal/'judgments.jsonl')[int(seq['index'])-1]
                valid=j['valid'];active=j['active_old']
                stale=[z for z in r if valid and z in active]
                lost=[z for z in k if valid and z not in active]
                label=[z for z in r if z in a];loss=[z for z in k if z not in a]
                flags=dict(stale=len(stale),lost=len(lost),valid=valid,label_stale=len(label),label_lost=len(loss),
                     label_s=bool(label),label_l=bool(loss),positive=float(seq['primary'].split('/')[0])>0,
                     outside_loss=any(z in a for z in lost),stale_outside=len([z for z in stale if z not in a]),
                     beyond=any(z not in a for z in stale),inherited=any(z in a for z in stale))
                if valid:
                    for z in r:matched['R'+str(int(z in a))+str(int(z in active))]+=1
                    for z in k:matched['K'+str(int(z not in a))+str(int(z not in active))]+=1
                    if r:
                        cat='label%d_model%d'%(bool(label),bool(stale))
                        check(i in result['cross'][cat],True,'cross')
                        if not label and not loss:
                            matched['both_clear']+=1
                            matched['both_clear_then_stale']+=int(bool(stale))
                            matched['both_clear_then_lost']+=int(bool(lost))
            flags.update(keep=len(k),ret=len(r),lost_src=bool(lost),stale_src=bool(stale))
            for key,val in flags.items():check(row[key],str(val),(name,i,key))
            for tag in (v['typ'],'ALL','RSET' if r else 'OTHER'):
                c=groups.setdefault(tag,Counter())
                c.update(flags);c['n']+=1
        for tag,c in groups.items():
            for key,val in c.items():check(result[name][tag][key],val,(name,tag,key))
    print(json.dumps(dict(train=side,valid_dev=matched),indent=2,sort_keys=True))
if __name__=='__main__':run()
