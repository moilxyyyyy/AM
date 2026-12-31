"""Read-only stage 0. Independent of training code. No model imports."""
from pathlib import Path
import csv,json,hashlib,collections
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
C=collections.Counter
def need(ok,name):
    if not ok: raise ValueError(name)
def sha(b):return hashlib.sha256(b).hexdigest()
def wire(x,sort=False):
    return json.dumps(x,ensure_ascii=False,sort_keys=sort,separators=(',',':'),allow_nan=False)
def dig(x,sort=False):return sha(wire(x,sort).encode())
def read():
    d={}
    for k,(p,h) in json.loads((HERE/'inputs.json').read_text()).items():
        b=(ROOT/p).read_bytes()
        need(sha(b)==h,'PIN '+k)
        s=b.decode()
        if p.endswith('.jsonl'): d[k]=list(map(json.loads,s.splitlines()))
        elif p.endswith('.json'): d[k]=json.loads(s)
        elif k in ('metrics','ev'):d[k]=list(csv.DictReader(s.splitlines(),delimiter=',' if k=='metrics' else '\t'))
        else:d[k]=s
    return d
def ix(rows,key,n):
    out={v[key]:v for v in rows}
    need(len(out)==len(rows)==n,'COUNT '+key)
    return out
def canon(t):
    need(isinstance(t,list) and len(t)==3 and all(isinstance(i,str) and i.strip() for i in t[:2])
         and (t[2] is None or isinstance(t[2],str)),'TRIPLE')
    return tuple(' '.join(i.casefold().split()) if i is not None else None for i in (t[1],t[0],t[2]))
def delta(O,Y):
    # Reconstruct unchanged multiset with first-occurrence matching, independent of the saved plan.
    pool=list(map(canon,O))
    add=[]
    for t in Y:
        k=canon(t)
        if k in pool:pool[pool.index(k)]=None
        else:add.append(t)
    kept=[t for i,t in enumerate(O) if pool[i] is None]
    plan={'drop':[i for i,k in enumerate(pool) if k is not None],'n':len(add)}
    return plan,kept,sorted(add,key=canon)
def check(d):
    q=ix(d['q'],'uid',454)
    ix(d['q'],'group_key',454)
    fit=ix(d['fit'],'uid',309)
    gold=ix(d['gold'],'request_id',57)
    exp=ix(d['exp'],'uid',385)
    m=d['maps']
    need(set(m)==set(gold)==set(ix(d['dev'],'request_id',57)),'MAP')
    dev=[m[x['request_id']]['uid'] for x in d['dev']]
    need(len(set(dev))==57 and set(fit).isdisjoint(dev),'SPLIT')
    for uid,r in q.items():
        need(r['I_common']==(r['L_max_illada']<=8192 and r['L_max_ar']<=8192)
             and r['F_common']==(r['F_ar_v3'] and r['F_illada_v3'])
             and r['keep']==bool(r['I_common'] and r['F_common']),'QUALIFY')
        need(r['S_cert']=='NOT_REVIEWED' and r['S_assumed']=='YES_EXPLORATORY_ONLY','S')
    for name,ids,n in [('fit',fit,385),('inner_dev',dev,69)]:
        rows=[u for u,r in q.items() if r['placement']==name]
        need(len(rows)==n and {u for u in rows if q[u]['keep']}==set(ids),'PLACEMENT')
    need({u for u,r in exp.items() if r['in_H_common']}==set(fit),'POOL')
    need(set(dev)==set(d['panel']['E']),'PANEL')
    triples=collections.defaultdict(dict)
    need(len(d['train'])==len(d['earlier'])==926,'ROWS')
    for r,old in zip(d['train'],d['earlier']):
        uid=r['uid']
        need(all(r[k]==old[k] for k in ('uid','task','group_key','view_id','view_hash','schema','mode','plan','target')),'EXP0_PARITY')
        need(uid in fit and r['group_key']==q[uid]['group_key'] and r['view_hash']==q[uid]['view_hash']
             and (r['task'],r['schema'],r['view_id'])==('T2','value_label_time_scope','H'),'ROW')
        need(r['mode'] not in triples[uid],'DUP_MODE')
        triples[uid][r['mode']]=r
    out={'fit':[],'dev':[]}
    def put(u,O,H,N,Y,plan,add,part):
        r=q[u]
        for tag,seq in [('O',O),('H',H),('N',N)]:
            need(r[tag+'_sha256']==dig(seq),'VISIBLE '+tag)
            if tag!='O':need(r[tag+'_roles']==[t[0] for t in seq] and r[tag+'_turns']==len(seq),'ROLE')
        v,keep,new=delta(O,Y)
        need(v==plan and len(v['drop'])==r['n_drop'] and v['n']==r['n']==len(add) and new==add,'DELTA')
        need(C(map(canon,Y))==C(map(canon,keep+add)),'REPLAY')
        if part=='fit':need(keep+add==Y,'ORDER')
        payload=dict(O=O,H=H,N=N,D=[])
        need(u not in wire(payload) and r['group_key'] not in wire(payload),'ID_LEAK')
        out[part].append(dict(uid=u,x=payload,y=keep+add,cap=r['L_max_illada'],add=add,plan=v))
    for u,x in fit.items():
        r=q[u];z=triples[u]
        need(x['group_key']==r['group_key'] and x['task']=='T2','FIT_KEY')
        s=[];parts=[]
        for k,t in [('H',x['old_dialogue']),('N',x['new_dialogue'])]:
            for j,a in enumerate(t):
                need(a['ref']==f'{k}:{j:06d}' and a['begin']==0 and a['end']==len(a['text']),'SPAN')
                s.append({i:a[i] for i in ('ref','role','begin','end','text')})
            parts.append([[a['role'],a['text']] for a in t])
        O=x['old_items']
        need(dig(dict(O=O,spans=s,kind='H'),True)==r['view_hash']==exp[u]['visible_hash'],'VIEW')
        need(set(z)==({'FULL','PLAN','FILL'} if r['n'] else {'FULL','PLAN'}),'MODES')
        plan=z['PLAN']['target']
        need(all(i['plan']==plan for i in z.values()),'PLAN')
        put(u,O,*parts,z['FULL']['target'],plan,z.get('FILL',{}).get('target',[]),'fit')
    for x,u in zip(d['dev'],dev):
        rid=x['request_id'];a=gold[rid]
        need(m[rid]['group_key']==a['group_key']==q[u]['group_key'] and all(x[k]==a[k] for k in x),'DEV')
        put(u,x['O'],x['H'],x['N'],a['gold_items'],x['plan'],a['G'],'dev')
    need(len({dig(r['x']) for part in out.values() for r in part})==366,'DUP_PROMPT')
    for k in ('O','H','N'):
        need(len({dig(r['x'][k]) for part in out.values() for r in part})==366,'REPEATED '+k)
    return out
if __name__=='__main__':
    data=read()
    for part,rows in check(data).items():
        print(part,len(rows),sum(len(x['y']) for x in rows))
