"""Advisor only after public acceptance. One position intervention, all pairs retained."""
import json,sys
from pathlib import Path
from history import lines,P,read,stamp,need
from audit_boundary import public
from score import summary,legal
MODES=('natural','early')


def table(w):
    states={s['id']:s['slot'] for s in read(w/'states.json')}
    for k in lines(P/'free/panel/key.jsonl'):
        i=k['id']
        raw=read(w/'runs'/(i+'.json'))
        r=dict(**k,trigger=raw['early'] is not None)
        for m in MODES:
            obj=raw[m] or raw['natural']
            y=obj['tokens']
            t=obj['text']
            end=y.index(2)
            a=states[i].copy()
            for s in obj['steps'][:8]:
                q,j=s['write']
                a[q]=j
            r[m]=dict(end=end,legal=legal(t,end),left56=a.index(2),text=t,binding=stamp([i,m,y,t]))
        if r['trigger']:
            r['promote']=raw['early']['steps'][0]['write']
            maps=[{q:z[1]-z[3] for q,j,h,z in rank if q<8} for rank in
                  [raw['root']]+[raw[m]['steps'][1]['rank'] for m in MODES]]
            common=sorted(set.intersection(*map(set,maps)))
            need(common,'NO_COMMON')
            r['gaps']=[[q]+[d[q] for d in maps] for q in common]
        yield r

FLAGS=('omission','repeat','invented','stale','wrong_topic','fragment')
def adjudicate(rows,labels):
    index={z['binding']:z for z in labels}
    need(len(index)==len(labels)==96,'LABEL_COUNT')
    seen={}
    for r in rows:
        for m in MODES:
            y=r[m]
            z=index.get(y['binding'])
            need(z and set(z)=={'binding','fact','reason',*FLAGS} and z['fact'] in ('yes','partial','no','unclear')
                 and type(z['reason'])==str and z['reason'].strip() and all(type(z[f])==bool for f in FLAGS),'LABEL')
            need(z['fact']!='yes' or not any(z[f] for f in FLAGS if f!='repeat'),'INCONSISTENT')
            key=r['id'],y['text']
            state=(z['fact'],*[z[f] for f in FLAGS])
            need(seen.setdefault(key,state)==state,'IDENTICAL_TEXT')
    def val(r,m,key):
        z=index[r[m]['binding']]
        if key in FLAGS:return int(z[key])
        return int(z['fact'] in ('yes',key))
    out={}
    for key in ('yes','partial','unclear',*FLAGS):
        def delta(r):return val(r,'early',key)-val(r,'natural',key)
        out[key]=summary((r['seq'],delta(r)) for r in rows)
        if key=='yes':
            out['rescued']=[r['id'] for r in rows if delta(r)>0]
            out['damaged']=[r['id'] for r in rows if delta(r)<0]
            for name in ('front','near','short','long'):
                out[name]=summary((r['seq'],delta(r)) for r in rows if name in
                     (r['kind'],'short' if r['natural']['end']<8 else 'long'))
    a=out['yes']
    out['decision']=('STOP_PULSE' if a['mean']<=0 else
        'REPLICATE_ONLY' if a['lines'][1] and a['exclude33_50']>0 and out['invented']['mean']<=0 and
        out['stale']['mean']<=0 and min(out[k]['mean'] for k in ('partial','unclear'))>0 else 'HOLD')
    return out


def report(w,labels):
    rows=list(table(w))
    out=adjudicate(rows,labels)
    good={a['binding'] for a in labels if a['fact']=='yes'}
    for r in rows:
        for m in MODES:
            p=r[m]
            p['joint']=p['legal'] and p['binding'] in good
            p['yes']=p['binding'] in good
    for name,f in [('all',lambda r:True),('trigger',lambda r:r['trigger']),
                   ('short_trigger',lambda r:r['trigger'] and r['natural']['end']<8),
                   ('long_trigger',lambda r:r['trigger'] and r['natural']['end']>=8)]:
        subset=list(filter(f,rows))
        out[name+'_metrics']={k:summary((r['seq'],r['early'][k]-r['natural'][k]) for r in subset)
                              for k in ('yes','joint','end','legal','left56')}
        if name!='all':
            for a,b,key in [(2,1,'eos'),(3,1,'promoted'),(3,2,'contrast')]:
                out[name+'_'+key]=summary((r['seq'],sum(x[a]-x[b] for x in r['gaps'])/len(r['gaps'])) for r in subset)
    return dict(rows=rows,metrics=out)


if __name__=='__main__':
    w=Path(sys.argv[1])
    public(w,sys.argv[2])
    if len(sys.argv)==3:
        for row in table(w):print(json.dumps(row,ensure_ascii=False))
    else:
        print(json.dumps(report(w,lines(Path(sys.argv[3]))),ensure_ascii=False,allow_nan=False))
