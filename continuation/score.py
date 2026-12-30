"""Advisor-only reading sheet and post-seal statistics. Never imported by the site."""
from pathlib import Path
import sys, json, csv
sys.path.insert(0,str(Path(__file__).resolve().parent))
from collections import defaultdict
import numpy as np
from source import ROOT,load,binding,digest,encode,stamp,visible,need
from verify import verify

EVIDENCE=ROOT/'valuegen/evidence.tsv'
OLD=ROOT/'gmem_research/audits/memory_value_generation_01/advisor/labels.jsonl'
FLAGS='plain supported_other wrong_topic fragment omission invented stale repeat relation scope polarity'.split()
HARM='invented stale polarity relation scope'.split()


def case(i,text):
    return stamp(['continuation-read-2701',i,text])


def sheet(rows,items):
    need(digest(EVIDENCE)=='17d39cf1ce2f655db536e908564fc84f00f0d059b64ae549b5e327278755309f','RUBRIC')
    with EVIDENCE.open() as f:
        bank={(int(z['seq']),int(z['target'])):z for z in csv.DictReader(f,delimiter='\t')}
    cards={}
    for r,obj in zip(rows,items,strict=True):
        c=r['blind']['content']
        context=json.JSONDecoder().raw_decode(c.split('\nDATA\n',1)[1])[0]
        topic=json.JSONDecoder().raw_decode(c.split('\nTOPICS\n',1)[1])[0]
        q=bank[r['seq'],int(r['key']['target'])]
        need(topic==[q['topic']] and len(q['atoms'].split('|'))==3,'QUESTION')
        for a in 'ET':
            text=obj[a][1]
            if text==r['N'][1]:
                continue
            key=case(r['id'],text)
            cards[key]=dict(binding=key,**q,O=context['O'],N=context['N'],output=text)
    return [cards[k] for k in sorted(cards)]


def validate(z,text):
    need(set(z)==set(FLAGS+['binding','fact','focus','reason','atoms','value']) and
         all(type(z[k])==bool for k in FLAGS),'SCHEMA')
    need(type(z['reason'])==str and z['reason'].strip(),'REASON')
    fact,focus,atoms,v=z['fact'],z['focus'],z['atoms'],z['value']
    need(fact in ('yes','partial','no','unclear') and
         focus in ('target','rival','other','mixed','none','unclear'),'CLASS')
    need(type(atoms)==list and len(atoms)==3 and all(type(u)==bool for u in atoms),'ATOMS')
    need(z['fragment']==(focus=='none') and z['wrong_topic']==(focus in ('rival','other'))
         and (not z['supported_other'] or z['wrong_topic']),'FOCUS')
    try:
        arr=json.loads(text)
    except ValueError:
        arr=None
    wrapped=isinstance(arr,list) and len(arr)>0 and type(arr[0])==str
    need(type(v)==str and v==v.strip() and bool(v)!=z['fragment'] and
         (not v or (v==arr[0].strip() if wrapped else v in text)),'VALUE')
    need(not z['plain'] or (v and text.strip()==v and not wrapped and v[0] not in '[{"'),'PLAIN')
    if z['fragment'] or z['wrong_topic']:
        need(fact=='no' and not any(atoms),'WRONG')
    if fact=='yes':
        need(all(atoms) and focus=='target' and not z['omission'] and not any(z[h] for h in HARM),'YES')
    if fact=='partial':
        need(any(atoms),'PARTIAL')
    need(all(atoms) or z['omission'],'OMISSION')


def score_one(z,tokens):
    yes=z['fact']=='yes'
    return dict(strict=int(yes),useful=int(z['focus']=='target' and z['fact'] in ('yes','partial')
                 and any(z['atoms'])),units=sum(z['atoms']),target=int(z['focus']=='target'),
                 wide_p=int(yes or z['fact']=='partial'),wide_u=int(yes or z['fact']=='unclear'),
                 plain_yes=int(yes and z['plain']),end=len(visible(tokens)),
                 **{f:int(z[f]) for f in FLAGS})


def stat(pairs):
    d=defaultdict(list)
    for seq,n,e in pairs:
        d[seq].append(e-n)
    src={s:float(np.mean(d[s])) for s in sorted(d)}
    x=np.array(list(src.values()))
    n=len(x)
    rng=np.random.Generator(np.random.PCG64(2701))
    means=x[rng.integers(n,size=(10000,n))].mean(axis=1)
    totals=[sum(row[j] for row in pairs) for j in (1,2)]
    return dict(totals=totals,net=totals[1]-totals[0],sources=src,mean=float(x.mean()),
                positive=int(sum(x>0)),loo={s:float(np.delete(x,j).mean()) for j,s in enumerate(src) if n>1},
                interval=np.quantile(means,[.025,.975],method='linear').tolist())


def route(en):
    u,g,y=en['useful'],en['units'],en['strict']
    if u['net']<6 or u['positive']<4 or g['mean']<=0 or min(g['loo'].values())<=0:
        return 'STOP_EXPANSION'
    if any(en[k]['net']>0 for k in HARM):
        return 'HOLD_ERROR'
    if y['net']<5 or y['positive']<4 or min(y['loo'].values())<=0:
        return 'HOLD_FACT'
    return 'REPLICATE_ONLY'


def score(rows,items,labels):
    cards=sheet(rows,items)
    need([z['binding'] for z in labels]==[z['binding'] for z in cards],'VOTES')
    new={z['binding']:z for z in labels}
    need(digest(OLD)=='8eadce4e2f4f2cbd537a47b245f94c91bc584b1a8c4b429d7a393decb22a7bc2','N_SEAL')
    old={z['binding']:z for z in map(json.loads,OLD.read_bytes().splitlines())}
    results=[]
    same={}
    for r,obj in zip(rows,items,strict=True):
        i=r['id']
        d=dict(seq=r['seq'],id=i,target=r['key']['target'],placement=r['key']['placement'],
               trigger=r['key']['trigger'],f=r['key']['f'],merge42=r['key']['merge42'])
        for a in 'NET':
            y=r['N'] if a=='N' else obj[a]
            tokens,text=y
            z=old[stamp([i,'natural',*r['N']])] if text==r['N'][1] else new[case(i,text)]
            validate(z,text)
            features={k:v for k,v in z.items() if k not in ('reason','binding')}
            need(same.setdefault((d['seq'],d['target'],text),features)==features,'CONFLICT')
            sem={k:v for k,v in features.items() if k!='plain'}
            need(same.setdefault((d['seq'],d['target'],'value',z['value']),sem)==sem,'VALUE_CONFLICT')
            d[a]=dict(binding=binding(i,a,y),vote=z['binding'],focus=z['focus'],fact=z['fact'],
                      scores=score_one(z,tokens))
        results.append(d)
    need(len({d[a]['binding'] for a in 'NET' for d in results})==144,'BINDINGS')
    def pair(a,b):
        return {k:stat([(d['seq'],d[a]['scores'][k],d[b]['scores'][k]) for d in results])
                for k in results[0]['N']['scores']}
    en=pair('N','E')
    return dict(rows=results,primary=en,decision=route(en),auxiliary_T_minus_N=pair('N','T'),
                diagnostic_E_minus_T=pair('T','E'))


if __name__=='__main__':
    mode,d,ref,doc,out,*args=sys.argv[1:]
    rows=load()[0]
    items=verify(Path(d),ref,doc,rows)
    if mode=='reading' and not args:
        payload=b''.join(encode(z)+b'\n' for z in sheet(rows,items))
    else:
        need(mode=='score' and len(args)==2 and digest(Path(args[0]))==args[1],'SEAL')
        payload=encode(score(rows,items,list(map(json.loads,Path(args[0]).read_bytes().splitlines()))))+b'\n'
    with Path(out).open('xb') as f:
        f.write(payload)
