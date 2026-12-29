"""Advisor only. Run on a verified public export, after the reading file has been sealed."""
import sys,collections
from pathlib import Path
import audit_run as ar
from design import sources,SEQ,need,read,digest,lines,stamp,compact
from score_core import measures,stats,FOCUS
EXTRA=['relation','scope','polarity']
def evidence(d,pin):
    need(ar.public(d,pin)==[80,242,15488],'ENGINEERING_HOLD')
    x,bank=sources()
    keys=ar.source()[1]
    raw={k[q]:read(d/'runs'/(k[q]+'.json')) for k in keys for q in 'ACL'}
    return x,bank,keys,raw

def bind(r):
    return stamp([r['id'],'natural',r['tokens'][0],r['texts'][0]])

def reading(x,bank,keys,raw):
    out=[]
    for k in keys:
        s,j=k['seq'],k['target']
        for q in 'ACL':
            r=raw[k[q]]
            out.append(dict(binding=bind(r),seq=s,target=j,topic=bank[s,j]['topic'],E=k['E'],
                            required=bank[s,j]['required'],O=x[s-1]['O'],N=x[s-1]['N'],output=r['texts'][0]))
    return sorted(out,key=lambda z:stamp(['loc01-read',z['binding']]))

def route(t,cut):
    y=t['LC']['all']['yes']
    if y['delta']['mean']<=0:return 'STOP_MARK'
    up=lambda pair,g,k:t[pair][g][k]['delta']['mean']>0
    if (y['delta']['mean']>=cut and y['delta']['sign'][0]>=6 and min(y['delta']['loo'].values())>0
        and all(up('LC',g,'yes') for g in ['front','near','early_topic','late_topic'])
        and all(up('LC','all',k) for k in ['wide_p','wide_u','joint'])
        and up('LA','all','yes') and all(not up(pair,'all',k) for pair in ['LC','LA']
          for k in ['stale','invented','fragment'])):return 'REPLICATE_ONLY'
    return 'HOLD'

def score(keys,raw,labels):
    lab={z['binding']:z for z in labels}
    ids=[k[q] for k in keys for q in 'ACL']
    need(len(labels)==len(lab)==len(set(ids))==len(ids)==240 and set(ids)==set(raw),'COUNT')
    need([(k['seq'],k['target'],k['kind']) for k in keys]==[(s,j,v) for s in SEQ for j in [0,1]
          for v in ['front','near']],'ROWS')
    rows=[];seen={}
    for k in keys:
        row=dict(key=k)
        for arm in 'ACL':
            i=k[arm];r=raw[i];h=bind(r)
            need(r['id']==i and h in lab,'BIND')
            z=lab[h]; base={q:v for q,v in z.items() if q not in EXTRA}
            m=measures(r,{h:base})
            need(all(type(z.get(q)) is bool and not (m['yes'] and z[q]) for q in EXTRA),'EXTRA_FLAGS')
            m.update({q:z[q] for q in EXTRA})
            sig=(k['seq'],k['target'],r['texts'][0])
            verdict={q:v for q,v in z.items() if q not in ('reason','binding')}
            need(seen.setdefault(sig,verdict)==verdict,'INCONSISTENT')
            row[arm]=dict(m,fact=z['fact'],focus=z['focus'])
        rows.append(row)
    result={};moves={}
    for code in ['LC','LA','CA']:
        dst,src=code
        groups=collections.defaultdict(list);flow=collections.defaultdict(list)
        for row in rows:
            k=row['key'];s=k['seq'];a,b=row[src],row[dst]
            subset=[] if s in {28,32,39,46,48} else ['less_overlap']
            for g in [*subset,'all',k['kind'],'early_topic' if not k['target'] else 'late_topic',
                      'correction' if k['category']=='correction' else 'noncorrection',
                      'one' if len(k['E'])==1 else 'two','C_short' if row['C']['short'] else 'C_long']:
                groups[g].append((s,a,b))
            cat=lambda x:'yes' if x['yes'] else x['focus']
            flow[cat(a)+'->'+cat(b)].append(k['A'])
        moves[code]=dict(flow)
        result[code]={}
        for g,items in groups.items():
            report=result[code][g]={}
            for m in rows[0]['A']:
                if m in ('fact','focus'):continue
                vals=[stats((p[0],p[t][m]) for p in items) for t in (1,2)]
                report[m]=dict(n=len(items),total=[sum(p[t][m] for p in items) for t in [1,2]],
                    levels=[x['mean'] for x in vals],delta=stats((s,b[m]-a[m]) for s,a,b in items))
    return dict(rows=rows,transitions=moves,results=result,decision=route(result,.10),
                sensitivity=[route(result,c) for c in [.05,.15]])

if __name__=='__main__':
    from second import check
    mode,folder,pin,out,*tail=sys.argv[1:]
    x,bank,keys,raw=evidence(Path(folder),pin)
    if mode=='reading' and not tail:
        with Path(out).open('xb') as f:
            for z in reading(x,bank,keys,raw):f.write((compact(z)+'\n').encode())
    else:
        need(mode=='score' and len(tail)==2 and digest(Path(tail[0]))==tail[1],'SEAL')
        labels=lines(Path(tail[0]))
        val=score(keys,raw,labels)
        check(keys,raw,labels,val)
        ar.publish(Path(out),val)
        print('DUAL PASS',val['decision'])
