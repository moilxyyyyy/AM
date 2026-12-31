"""Independent CPU review of the pinned *public* records. Python 3.12 stdlib."""
from collections import Counter
from pathlib import Path
from random import Random
from hashlib import sha256
import json, re, sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
DATA = ROOT/'experiment_artifacts/native_h0'
REF = '12d03a48ab7291ed61b4a4da43670de6797a72ab'
MAN = '5ca90b9f44bb5f61a902b671c3cab05fa867d77347a7e5f6d3c3ab7a2337ac43'
def need(ok, msg):
    if not ok:
        raise ValueError(msg)
def sha(b):
    return sha256(b).hexdigest()
def wire(x, sort=False):
    return json.dumps(x, separators=(',', ':'), sort_keys=sort).encode()
def lines(b):
    return list(map(json.loads,b.splitlines()))
def historical():
    base = ROOT/'native_h0'
    need(sha((base/'TASK.md').read_bytes())=='28ce03e4be8e8e663b810205761e407dd421e5a613ff027349b1a5806d9434e1','TASK')
    pins = (base/'inputs.json').read_bytes()
    need(sha(pins)=='df14a35362db0ad72261ff08adac2ce4e5f164111b7d160da9c99c622967593b','pins')
    src = {}
    for k,(f,h) in json.loads(pins).items():
        b = (ROOT/f).read_bytes()
        need(sha(b)==h,k)
        if k in ('fit','q','dev','train'):
            src[k] = lines(b)
        elif k in ('maps','panel','fp'):
            src[k] = json.loads(b)
    ids = [v['uid'] for v in src['fit']]
    dev = [src['maps'][v['request_id']]['uid'] for v in src['dev']]
    need(len(ids)==309 and len(dev)==57 and len(set(ids+dev))==366, 'counts')
    need({v['uid'] for v in src['train'] if v['mode']=='FULL'}==set(ids),'FULL')
    need(set(dev)==set(src['panel']['E']),'panel')
    q = {v['uid']:v for v in src['q']}
    need(len(q)==454 and len({v['group_key'] for v in q.values()})==454,'groups')
    for place,us in [('fit',ids),('inner_dev',dev)]:
        need({u for u,v in q.items() if v['placement']==place and v['I_common'] and v['F_common']}==set(us),'eligible')
    return [(u,q[u]['L_max_illada']) for u in ids+dev]

def bind(doc, refs):
    need(len(doc)==366, 'count')
    for i,(x,(u,cap)) in enumerate(zip(doc,refs)):
        need(x['uid']==u and x['part']==('fit' if i<309 else 'dev'), 'order')
        need(all(type(x[k])==int and x[k]>0 for k in ('p','y')), 'type')
        # Empirical cross-check specific to this release; not a general tokenizer rule.
        need(cap-x['p']==725, 'historical delta')
        need(x['fits'] is True and x['y']+1<=640 and x['p']+640<=cap<=8192, 'capacity')
        need(all(x[k] is True for k in ('inline','template_exact','template_text')), 'template')
    for key in ('prefix','target','seq'):
        keys = {x[key] for x in doc}
        need(len(keys)==366 and all(re.fullmatch('[a-f0-9]{64}',s) for s in keys),key)
def lengths(rows):
    def stats(v):
        v=sorted(v)
        return dict(total=sum(v),minimum=v[0],median=v[len(v)//2],p95=v[(95*len(v)-1)//100],maximum=v[-1])
    return dict(prompt=stats([x['p'] for x in rows]),answer=stats([x['y'] for x in rows]),
                eos=len(rows),whole=stats([x['p']+x['y']+1 for x in rows]),
                spare_after_640=min(8192-640-x['p'] for x in rows))

def derive(doc):
    fit = doc[:309]
    lengths1 = [x['p']+x['y']+1 for x in fit]
    n = sum(lengths1)
    width=8192
    nw=(n+width-1)//width
    per=[Counter() for _ in fit]
    epochs,layout,noise=[],[],[]
    s,more=Counter(),Counter()
    for epoch in range(12):
        order=list(range(309))
        Random(42+epoch).shuffle(order)
        split=Random(1000042+epoch)
        rng=Random(2000042+epoch)
        # Label every token by its attended segment. No interval searches.
        seg=bytearray()
        flags=bytearray()
        cuts=[0]
        for w in range(nw):
            size=min(width,n-w*width)
            sizes=[size]
            if size==width and split.random()<0.30:
                a=split.randint(1,width-1)
                sizes=[a,width-a]
            for m in sizes:
                prob=0.001+0.999*rng.random()
                f=bytes(1 if rng.random()<prob else 0 for _ in range(m))
                s['empty_segments']+=int(1 not in f)
                noise.append([prob.hex(),sha(f)])
                seg.extend(bytes([len(cuts)-1])*m)
                flags.extend(f)
                cuts.append(len(seg))
        layout.append([order,cuts])
        s['segments']+=len(cuts)-1
        pos=hits=0
        for i in order:
            a=pos+fit[i]['p']
            b=a+fit[i]['y']
            end=b+1
            prompt=flags[pos:a]
            answer=flags[a:b]
            for key,stream in [('prompt',prompt),('answer',answer),('eos',flags[b:end])]:
                s[key]+=len(stream)
                s[key+'_masked']+=sum(stream)
            c=per[i]
            c['masked']+=sum(answer)
            with_prompt=sum(f for f,z in zip(answer,seg[a:b]) if z==seg[pos])
            s['answer_masked_with_prompt']+=with_prompt
            intact=seg[pos]==seg[b]
            if pos//width!=b//width:
                c['window_loss']+=1
            elif not intact:
                c['split_only_loss']+=1
            if intact:
                hits+=1
                c['intact']+=1
                c['signal']+=int(any(answer))
                c['full_masked']+=sum(answer)
                s['intact_answer_masked']+=sum(answer)
                more['intact_eos_masked']+=flags[b]
            if seg[a]!=seg[b]:
                s['broken_reply_with_eos']+=1
                more['reply_body_cut']+=int(seg[a]!=seg[b-1])
                more['eos_separated_from_last_answer_token']+=int(seg[b-1]!=seg[b])
            elif not intact:
                more['whole_reply_without_whole_prompt']+=1
            pos=end
        need(pos==n==len(flags)==len(seg),'mass')
        epochs.append(dict(epoch=epoch+1,intact=hits,windows=nw,segments=len(cuts)-1,updates=(nw+7)//8))
    h=[x['intact'] for x in per]
    z=[x['signal'] for x in per]
    g3=sum(v>=3 for v in h)
    s['intact_no_answer_signal']=z.count(0)
    s['intact_answer_ge3']=sum(v>=3 for v in z)
    g=dict(tokens=n,epochs=epochs,per_source=h,layout_sha=sha(wire(layout)),intact=sum(h),
           zero=h.count(0),ge3=g3,gate=min(h)>0 and g3>=279,total=len(h)*12,
           hist={str(k):v for k,v in Counter(h).items()})
    issues=[]
    if not g['gate']:
        issues.append('EXPOSURE')
    if min(z)==0:
        issues.append('NO_INTACT_SUPERVISION')
    report=dict(tokens=n,terminal=309,response_tokens=sum(x['y'] for x in fit),fit=309,dev=57,
                forwards=0,training=0,issues=issues,decision='HOLD' if issues else 'WAIT_INDEPENDENT_REVIEW',
                template_exact=sum(x['template_exact'] for x in doc),geometry=g,
                noise=dict(stats=dict(s),noise_sha=sha(wire(noise)),per_source=z))
    def group(lo,hi):
        js=[i for i,t in enumerate(lengths1) if lo<=t<hi]
        return dict(n=len(js),intact=sum(h[i] for i in js),signal=sum(z[i] for i in js),
                    ge3=sum(h[i]>=3 for i in js),signal_ge3=sum(z[i]>=3 for i in js),
                    zero=sum(h[i]==0 for i in js))
    for k in ['window_loss','split_only_loss']:
        more[k]=sum(v[k] for v in per)
    more['window_only_zero']=sum(v['window_loss']==12 for v in per)
    more['window_only_ge3']=sum(v['window_loss']<=9 for v in per)
    need(more['window_loss']+more['split_only_loss']+sum(h)==3708,'accounting')
    info=dict(fit=lengths(fit),dev=lengths(doc[309:]),extras=more,signal_events=sum(z),
              groups={f'{lo}-{hi-1}':group(lo,hi) for lo,hi in [(1,4096),(4096,6144),(6144,8193)]},
              zero_rows_1based={i+1:lengths1[i] for i,j in enumerate(h) if not j},
              sub3_lengths=[min(lengths1[i] for i,j in enumerate(h) if j<3),max(lengths1[i] for i,j in enumerate(h) if j<3)])
    columns=['intact','signal','window_loss','split_only_loss','masked','full_masked']
    table=['fit_line,p,y,total,'+','.join(columns)]
    for i,x in enumerate(fit):
        table.append(','.join(map(str,[i+1,x['p'],x['y'],lengths1[i]]+[per[i][k] for k in columns])))
    return report,info,'\n'.join(table)+'\n'

def manifest(files):
    return ''.join(f'{sha(b)}  {k}\n' for k,b in sorted(files.items())).encode()
def validate(files,m,refs,report):
    need(manifest(files)==m,'manifest')
    need(json.loads(files['runtime.json'])==dict(ref=REF,doc=REF,python='3.11.18',transformers='4.57.0',
                                               tokenizers='0.22.2',numpy='2.4.6'),'runtime')
    bind(lines(files['lengths.jsonl']),refs)
    need(files['report.json']==wire(report,True)+b'\n','report')
def review():
    files={p.name:p.read_bytes() for p in DATA.iterdir()}
    m=files.pop('MANIFEST.sha256')
    need(sha(m)==MAN and manifest(files)==m,'release')
    refs=historical()
    doc=lines(files['lengths.jsonl'])
    bind(doc,refs)
    report,info,table=derive(doc)
    validate(files,m,refs,report)
    # Rebuild outer hashes on copies. Keep expected report from the pinned independent replay.
    rejected=[]
    def bad(name,file,body,reason):
        test={**files,file:body}
        try:
            validate(test,manifest(test),refs,report)
        except ValueError as e:
            need(str(e)==reason,'wrong guard')
            rejected.append(name)
        else:
            raise AssertionError(name)
    for key,val,reason in [('uid',doc[1]['uid'],'order'),('p',doc[0]['p']+1,'historical delta'),
                           ('y',640,'capacity'),('inline',False,'template'),('template_exact',False,'template'),
                           ('seq',doc[1]['seq'],'seq')]:
        rows=[{**doc[0],key:val}]+doc[1:]
        bad(key,'lengths.jsonl',b''.join(wire(x,True)+b'\n' for x in rows),reason)
    for path in ['geometry.gate','geometry.per_source','geometry.layout_sha','noise.per_source',
                 'noise.noise_sha','noise.stats.eos_masked','noise.stats.answer_masked_with_prompt','decision']:
        obj=json.loads(files['report.json'])
        x=obj
        *fields,k=path.split('.')
        for field in fields:
            x=x[field]
        if isinstance(x[k],list):
            x[k][0]+=1
            x[k][1]-=1
        elif isinstance(x[k],str):
            x[k]='WAIT_INDEPENDENT_REVIEW' if k=='decision' else '0'*64
        else:
            x[k]=True if k=='gate' else x[k]+1
        bad(path,'report.json',wire(obj,True)+b'\n','report')
    info.update(rejected=rejected,noise_stats=report['noise']['stats'],layout_sha=report['geometry']['layout_sha'],
                noise_sha=report['noise']['noise_sha'],intact_by_epoch=[e['intact'] for e in report['geometry']['epochs']])
    return {'sources.csv':table,'review.json':json.dumps(info,sort_keys=True,indent=2)+'\n'}

if __name__=='__main__':
    for f,body in review().items():
        if sys.argv[1:]==['--write']:
            with (HERE/f).open('x') as out:
                out.write(body)
        else:
            need((HERE/f).read_bytes()==body.encode(),f)
        print(f,sha(body.encode()))
    print('INDEPENDENT_REPLAY_PASS')
