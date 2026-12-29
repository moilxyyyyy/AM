"""Advisor only. Require a complete, sealed vote file before computing any result."""
import sys,collections,json
from pathlib import Path
import audit_run as ar
from design import sources,SEQ,NEW,panel,need,read,digest,lines,stamp,compact
from score_core import measures,stats
EXTRA=['relation','scope','polarity']
def evidence(d,pin):
    need(ar.public(d,pin)==[128,384,24576],'ENGINEERING_HOLD')
    x,bank=sources()
    keys=panel(read(d/'context.json')['choice'])[1]
    raw={k[q]:read(d/'runs'/(k[q]+'.json')) for k in keys for q in 'ABV'}
    return x,bank,keys,raw

def bind(r):
    return stamp([r['id'],'natural',r['tokens'][0],r['texts'][0]])

def reading(x,bank,keys,raw):
    out=[]
    for k in keys:
        s,j=k['seq'],k['target']
        for q in 'ABV':
            r=raw[k[q]]
            out.append(dict(binding=bind(r),seq=s,target=j,topic=bank[s,j]['topic'],E=k['E'],
                            required=bank[s,j]['required'],atoms=bank[s,j]['atoms'],
                            O=x[s-1]['O'],N=x[s-1]['N'],output=r['texts'][0]))
    return sorted(out,key=lambda z:stamp(['value01-read',z['binding']]))

def validate(z,r):
    h=bind(r)
    base={q:v for q,v in z.items() if q not in EXTRA+['atoms','plain','value']}
    m=measures(r,{h:base})
    need(all(type(z.get(q)) is bool and not (m['yes'] and z[q]) for q in EXTRA),'EXTRA_FLAGS')
    a=z.get('atoms')
    need(type(a) is list and len(a)==3 and all(type(x) is bool for x in a)
         and (not m['yes'] or all(a)) and (not (m['fragment'] or m['wrong_topic']) or not any(a))
         and (z['fact']!='partial' or any(a)),'ATOMS')
    t=r['texts'][0];v=z.get('value')
    try:obj=json.loads(t)
    except ValueError:obj=None
    array=isinstance(obj,list) and obj and type(obj[0]) is str
    need(type(v) is str and v==v.strip() and (bool(v)!=m['fragment']) and
         (not v or (v==obj[0].strip() if array else v in t)),'EXTRACT')
    need(type(z.get('plain')) is bool and (not z['plain'] or
         (v and v==t.strip() and not m['legal'] and v[0] not in '[{"')),'PLAIN')
    m.update({q:z[q] for q in EXTRA})
    m.update(units=sum(a),full=all(a),chars=sum(not c.isspace() for c in v),
             plain=z['plain'],plain_yes=z['plain'] and m['yes'],fact=z['fact'],focus=z['focus'])
    return m

def route(t,cut):
    main=t['VB']['new']
    diff=lambda pair,m,g='new':t[pair][g][m]['delta']['mean']
    # Deliberately separate efficacy of an instruction from adoption of the intended format.
    if (main['plain']['total'][1]<24 or diff('VB','plain')<.25 or
        t['BA']['new']['legal']['total'][1]<12):return 'FORMAT_HOLD'
    y=main['yes']['delta']
    if y['mean']<=0:return 'STOP_VALUE'
    if (y['mean']>=cut and y['sign'][0]>=4 and min(y['loo'].values())>0
        and all(diff('VB','yes','new_'+g)>0 for g in ['front','near','early','late'])
        and all(diff(pair,k)>0 for pair in ('VB','VA') for k in ['yes','units','wide_u'])
        and all(diff(pair,k)<=0 for pair in ('VB','VA') for k in
                ['stale','invented','fragment','relation','scope','polarity'])
        and diff('VB','yes','old')>0 and diff('VB','units','old')>0
        and main['plain_yes']['total'][1]>main['yes']['total'][0]):return 'REPLICATE_ONLY'
    return 'HOLD'

def score(keys,raw,labels):
    lab={z['binding']:z for z in labels}
    ids=[k[q] for k in keys for q in 'ABV']
    need(len(labels)==len(lab)==len(set(ids))==len(ids)==384 and set(ids)==set(raw),'COUNT')
    need([(k['seq'],k['target'],k['kind']) for k in keys]==[(s,j,v) for s in SEQ for j in [0,1]
          for v in ['front','near']],'ROWS')
    rows=[];seen={};content={}
    for k in keys:
        row=dict(key=k)
        for arm in 'ABV':
            i=k[arm];r=raw[i];h=bind(r)
            need(r['id']==i and h in lab,'BIND')
            z=lab[h];m=validate(z,r)
            sig=(k['seq'],k['target'],r['texts'][0])
            verdict={q:v for q,v in z.items() if q not in ('reason','binding')}
            need(seen.setdefault(sig,verdict)==verdict,'INCONSISTENT')
            key=(k['seq'],k['target'],z['value'])
            sem={q:v for q,v in verdict.items() if q not in ('plain','value')}
            need(content.setdefault(key,sem)==sem,'VALUE_CONFLICT')
            row[arm]=m
        rows.append(row)
    result={};moves={}
    for code in ['VB','VA','BA']:
        dst,src=code
        groups=collections.defaultdict(list);flow=collections.defaultdict(list)
        for row in rows:
            k=row['key'];s=k['seq'];a,b=row[src],row[dst]
            cohort='new' if s in NEW else 'old'
            tags=[k['kind'],'early' if not k['target'] else 'late',
                  'correction' if k['category']=='correction' else 'noncorrection']
            if cohort=='old':tags.append(k['history'])
            for g in [cohort]+[cohort+'_'+v for v in tags]:
                groups[g].append((s,a,b))
            cat=lambda x:'yes' if x['yes'] else x['focus']
            flow[cohort+'_'+cat(a)+'->'+cat(b)].append(k['A'])
        moves[code]=dict(flow)
        result[code]={}
        for g,items in groups.items():
            report=result[code][g]={}
            for m in rows[0]['A']:
                if m in ('fact','focus') or ('V' in code and m in ('joint','legal')):continue
                ab=[stats((p[0],p[t][m]) for p in items) for t in (1,2)]
                report[m]=dict(n=len(items),total=[sum(p[t][m] for p in items) for t in [1,2]],
                    levels=[x['mean'] for x in ab],delta=stats((s,b[m]-a[m]) for s,a,b in items))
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
        from timeline import collect
        val['timeline']=collect(raw)
        ar.publish(Path(out),val)
        print('DUAL PASS',val['decision'])
