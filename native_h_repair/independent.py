"""Route B. No imports from builder, plan replay, csv decisions or aggregate as inputs to reconstruction."""
from pathlib import Path
from collections import Counter
import csv,hashlib,json,sys,re
here=Path(__file__).resolve().parent
base=here.parent
audit=base/'gmem_research/audits/native_h_targets_01'
def ok(x,tag):
    if not x:raise ValueError(tag)
def digest(raw):return hashlib.sha256(raw).hexdigest()
def dump(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def lines(f,pin):
    buf=f.read_bytes()
    ok(digest(buf)==pin,f.name)
    return buf.decode().splitlines()
def corpus():
    p=base/'experiment_artifacts/ab_maskfix_b13/freeze'
    src=list(map(json.loads,lines(p/'fit_inputs.jsonl','2e526631202ccf60d36771559b5a35262cbc9c029fc072319a1c9943ea516314')))
    full=[z for z in map(json.loads,lines(p/'train.jsonl','ad22563b1a01be2c10d9c88f49940f27d0f62bbf0258a97c463b00e596883289')) if z['mode']=='FULL']
    prior=lines(audit/'train.txt','c6fe42f04b479fc7f565590af22c88b3c020c57762158dc4187e471bb9895d4c')
    edits=lines(here/'edits.txt','9998c180b659d4b2ba733924bbb04d64068ead05b0ccf81aa170cf741584792f')
    hist=list(csv.DictReader(lines(audit/'training_cases.csv','7ad531e068361dcaa25f2370a275e43ec337311b6f50af7a5a1be3c5ee8e22db')))
    ll=[z for z in map(json.loads,lines(base/'experiment_artifacts/native_h0/lengths.jsonl','152c3ebba2e58580816a7cd3d929ec4e43c717094798101604043b4a7ded425e')) if z['part']=='fit']
    for z in (src,full,prior,edits,hist,ll):ok(len(z)==309,'COUNT')
    by={x['group_key']:x for x in full}
    ok(len(by)==len({x['group_key'] for x in src})==309,'GROUP')
    return [(i,f,by[f['group_key']],s,e,h,l) for i,(f,s,e,h,l) in enumerate(zip(src,prior,edits,hist,ll),1)]
def flat(t):return tuple(' '.join(str(a or '').casefold().split()) for a in (t[1],t[0],t[2]))
def one(i,f,t,s,e,h,l):
    num,kind,core,*mods,note=s.split()
    ok(num==h['i']==str(i) and h['typ']==kind[0] and l['uid']==f['uid']==t['uid'],'IDENTITY')
    o=f['old_items']
    y=t['target']
    # Infer original surviving prefix from order, bypass saved drop and n.
    survivor=[]
    for j,a in enumerate(o):
        if y[len(survivor):][:1]==[a]:survivor.append(j)
    g=y[len(survivor):]
    ok(len(g)==int(h['addition']),'SUFFIX')
    info={a[0]:a[1:] for a in mods}
    tohex=lambda j:format(j,'X')
    st=''.join('R' if tohex(j) in kind[1:] else '?' if tohex(j) in info.get('u','') else 'K' for j in range(len(o)))
    active={tohex(j) for j in survivor}|set(info.get('e','')+info.get('x',''))
    stale=sum(x=='R' and tohex(j) in active for j,x in enumerate(st))
    lost=sum(x=='K' and tohex(j) not in active for j,x in enumerate(st))
    good=core.isnumeric() and stale==lost==0
    ok((stale,lost,good)==(int(h['stale']),int(h['lost']),h['effective']=='True'),'BEFORE')
    first,*rest=e.split('|')
    fields=first.split()
    ok(fields[0]==num,'EDIT')
    c=fields[1].strip('-')
    state=list(st)
    for z in fields[2:-1]:
        for a in z[1:]:
            j=int(a,16)
            ok(state[j]=='?','ASSIGN')
            state[j]=z[0]
    ok('?' not in state and len(c)==len(g),'COVERAGE')
    accept=[j for j,x in enumerate(state) if x in 'K+']
    arr=[o[j] for j in accept]
    add={}
    for j,a in enumerate(g):
        if c[j] not in 'mx':
            add[str(j)]=[a[0],a[1],None if a[2]=='unknown' else a[2]]
        if c[j]=='m':
            ok(any(flat(a)[1]==flat(o[int(b,16)])[1] for b in info['e']),'MERGED_VALUE')
    for patch in rest:
        if patch[0]=='~':
            for j in range(6,14):
                v,b,u=o[j]
                add['B'+str(j)]=[v.replace('Wife ','Partner ',1),b,u]
        else:
            j,scope,val,label=re.fullmatch(r'([+0-9]) (.) ([^@]+)(?:@(.+))?',patch).groups()
            add[j]=[add[j][0] if val=='=' else val,label or add[j][1],
                   dict(p='past',s='short_term',u=None,n='current',l='long_term')[scope]]
    tail=sorted(add.values(),key=flat)
    target=arr+tail
    core_ok=(core!='-' and core[-1] in add and c[int(core[-1])]=='c') or (i in [132,185] and '+' in add)
    ok(core_ok==('R' in st),'CORE_LINK')
    if core.startswith('p'):ok(add[core[1]]!=g[int(core[1])],'PARTIAL')
    if i==230:ok('+' in add,'PHONE')
    if i==255:ok('+' in add,'DOG')
    row=dict(uid=f['uid'],group_key=f['group_key'],task='T2',view_id='H',mode='FULL',schema='value_label_time_scope',
             view_hash=t['view_hash'],S_assumed=t['S_assumed'],S_cert=t['S_cert'],source=digest(dump(f)),original=digest(dump(y)),
             target=target,plan=dict(n=len(tail),drop=[j for j in range(len(o)) if j not in accept]))
    def nb(a):return len(dump(a).replace(b'<',b'\\u003c').replace(b'>',b'\\u003e'))
    old=sum(g[j]==add.get(str(j)) for j in range(len(g)))
    return row,dict(i=i,typ=kind[0],R=st.count('R'),K=st.count('K'),plus=state.count('+'),minus=state.count('-'),
        stale0=stale,lost0=lost,core0=int(core.isdigit()),effective0=int(good),core1=int(core_ok),
        stale1=sum(x=='R' and o[j] in target for j,x in enumerate(st)),lost1=sum(x=='K' and o[j] not in target for j,x in enumerate(st)),
        A=old,W=len(c)-old-c.count('x')-c.count('m'),X=c.count('x'),M=c.count('m'),Z=int('+' in add),
        B=sum(k.startswith('B') for k in add),n0=len(g),n1=len(tail),items0=len(y),items1=len(target),same=int(target==y),
        bytes0=nb(y),bytes1=nb(target),p=l['p'],y0=l['y'])
def verify(row,ref):
    for k in ('uid','group_key','view_hash','source','original','mode','task','schema','view_id','S_assumed','S_cert','plan','target'):
        ok(dump(row.get(k))==dump(ref[k]),'DIFF '+k)
    ok(set(row)==set(ref),'FIELDS')
def main():
    raw=Path(sys.argv[1]).read_bytes()
    data=list(map(json.loads,raw.splitlines()))
    ok(len(data)==309,'ROWS')
    cases=[]
    replica=b''
    for args,row in zip(corpus(),data):
        ref,stats=one(*args)
        verify(row,ref)
        replica+=dump(ref)+b'\n'
        cases.append(stats)
    ok(replica==raw and digest(raw)==(here/'full.sha256').read_text().strip(),'BYTES')
    w=csv.DictWriter(sys.stdout,fieldnames=list(cases[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(cases)
if __name__=='__main__':main()
