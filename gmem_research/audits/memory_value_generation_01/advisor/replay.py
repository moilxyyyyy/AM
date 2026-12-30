"""Run with python -B from the fixed repository root. No scorer, tokenizer or GPU."""
from pathlib import Path as P
import json, csv, hashlib, math, re, sys, collections, ast
assert __debug__
D=P('experiment_artifacts/memory_value_generation_01')
L=D.with_name('memory_evidence_localization_01')
B=D.with_name('ab_maskfix_b13')
H=P('gmem_research/audits/memory_evidence_localization_01/advisor')
DOC='89ea948940b7bf9cb4a3aeadbd1cdc50774944ef'
TIP='1a18080625491e6a42a904ce0aba30a87c94e59b'
def sha(b): return hashlib.sha256(b).hexdigest()
def dig(f):return sha(f.read_bytes())
def compact(o):return json.dumps(o,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def stamp(o):return sha(compact(o).encode())
def unique(pairs):
    assert len(dict(pairs))==len(pairs)
    return dict(pairs)
def read(f):return json.loads(f.read_bytes(),object_pairs_hook=unique)
def lines(f):return [json.loads(t,object_pairs_hook=unique) for t in f.read_bytes().splitlines()]
def table(f,delim=','):return list(csv.DictReader(f.open(encoding='utf-8-sig'),delimiter=delim))
def run(root,i):return read(root/'runs'/(i+'.json'))
def replay():
    mf=D/'MANIFEST.sha256'
    assert dig(mf)=='89680120bbeb3e80a85390a4f5250ca0f179f1f59d54f3c13b57dbcdb4555e52'
    files={p.relative_to(D).as_posix():dig(p) for p in D.rglob('*') if p.is_file() and p!=mf}
    assert len(files)==393 and not any(f.is_symlink() for f in D.rglob('*'))
    assert mf.read_bytes()==''.join(files[x]+'  '+x+'\n' for x in sorted(files)).encode()
    ctx=read(D/'context.json')
    assert ctx['choice']==[1,5] and ctx['doc']==DOC and len(ctx['code'])==13
    assert all(dig(P('valuegen')/k)==v for k,v in ctx['code'].items())
    x=lines(B/'infer/inputs.jsonl');m=read(B/'maps/infer.json');tr=lines(B/'freeze/train.jsonl')
    dev={m[v['request_id']]['group_key'] for v in x}
    assert len(dev)==len(m)==len(x)==57 and len(tr)==926 and dev.isdisjoint(t['group_key'] for t in tr)
    ev=table(P('valuegen/evidence.tsv'),'\t')
    hist={(int(v['seq']),int(v['target'])):'empty6' if v['six_fragments']=='True' else 'hit' if v['any_target']=='True' else 'off' for v in table(H/'target_summary.csv')}
    assert collections.Counter(hist.values())==dict(empty6=15,hit=18,off=7)
    old=read(L/'positions.json');op={v['id']:v for v in read(L/'plan.json')['rows']}
    ob={v['id']:v for v in lines(L/'blind.jsonl')}
    A=ast.literal_eval(next(n.value for n in ast.parse(P('basediag/prepare.py').read_text()).body if isinstance(n,ast.Assign) and getattr(n.targets[0],'id',None)=='PROMPT'))
    common=A[:A.rfind('\n')+1];end=' Do not write headings, a plan or explanations.'
    heads=dict(A=A,B=common+'In each slot, write one JSON array [value,label,time_scope]. Use nonempty strings for value and label and a string or null for time_scope. End immediately after the closing bracket.'+end,
        V=common+'In each slot, write only the memory value as plain text. Do not add a label or time_scope. Do not wrap the text in quotes, brackets or JSON. End immediately after the value.'+end)
    pos=read(D/'positions.json');plan=read(D/'plan.json');p={v['id']:v for v in plan['rows']}
    assert len(p)==len(plan['rows'])==384 and len(pos)==128 and len(ev)==64
    jobs=[];sent=[];diffs={};fixed={};ne=0
    for z,row in enumerate(ev):
        s,j=int(row['seq']),int(row['target']);u=x[s-1]
        E=list(map(int,row['E'].split(',')));ne+=len(E)
        assert all(u['N'][i][0]=='user' for i in E) and len(set(row['atoms'].split('|')))==3
        data='DATA\n'+compact(dict(O=u['O'],H=[],N=u['N'],D=[])).replace('<',r'\u003c').replace('>',r'\u003e')
        top='TOPICS\n'+compact([row['topic']])
        for w,kind in enumerate(['front','near']):
            group=[];k=dict(seq=s,target=j,kind=kind,E=E,category=row['class'],history=hist.get((s,j),'new'))
            for a,h in heads.items():
                msg='\n'.join([h]+([data,top] if w else [top,data]))
                i=k[a]=sha((msg+'\n1').encode())[:24]
                job=dict(id=i,n=1,content=msg);group.append(job)
                if a=='A' and z<40:
                    assert old[len(sent)]['A']==i and op[i]==p[i] and ob[i]==job
                    sent.append(i)
                pre=p[i]['prefix']
                assert pre[:3]==[0,4169,326] and pre[-8:]==[2,0,712,14300,326,59426,326,144]
                assert p[i]['headers']==[[326,152861,348,143,326]] and len(pre)+101<=8192
                assert fixed.setdefault(a,pre[:187])==pre[:187]
            jobs+=sorted(group,key=lambda r:stamp(['value-order-2701',r['id']]))
            aa,b,v=[p[k[a]]['prefix'] for a in 'ABV']
            assert len(aa)==len(b)==len(v) and aa[:135]==b[:135]==v[:135] and aa[174:]==b[174:]==v[174:]
            for code,left,right in [('AB',aa,b),('BV',b,v)]:
                sig=[[i,l,r] for i,(l,r) in enumerate(zip(left,right)) if l!=r]
                assert diffs.setdefault(code,sig)==sig
            d=[e[0] for e in sig]
            assert d==list(range(140,174))
            assert pos[2*z+w]==dict(k,base_len=len(aa),matched_len=len(b),changed=d,protected=stamp(b[:140]+b[174:]))
    ids=[v['id'] for v in jobs]
    assert ids==list(p) and ne==85 and len(sent)==80 and sent==ctx['sentinels']
    assert (D/'blind.jsonl').read_bytes()==''.join(compact(v)+'\n' for v in jobs).encode()
    prev=None;names=['blind.jsonl','plan.json','positions.json','context.json'];sessions=[]
    for stage,start,n in [('plan',0,0),('pilot',0,24),('rest',24,384)]:
        if n:
            names.append(stage+'.json');rec=read(D/names[-1])
            assert rec.pop('ids')==ids[start:n] and rec['forwards']==64*(n-start)
            assert rec['layers']==224 and rec['mount']==rec['exit_mount']==read(D.with_name('memory_boundary_01')/'assets.json')['TRI'][1]
            sessions.append(rec)
        f=D/(stage+'.lock')
        assert read(f)==dict(doc=DOC,stage=stage,previous=prev,ids=ids[:n],forwards=n*64,private_rows=n*64,files={a:files[a] for a in names+['runs/'+i+'.json' for i in ids[:n]]})
        prev=dig(f)
    assert all(sessions[0][k]==sessions[1][k] for k in ['device','gpu_hash','name','mount']) and sessions[0]['end']<=sessions[1]['start']
    txt={():''};bindings=set();writes=ranks=rounds=cap=0
    for i,c in p.items():
        r=run(D,i);start=len(c['prefix'])+5
        assert r['id']==i and r['canvas']==stamp(c) and r['spans']==[[start,start+95]] and r['mount']==sessions[0]['mount'] and r['arm']=='TRI'
        state=c['prefix']+c['headers'][0]+[5]*96;cap=max(cap,len(state))
        assert state.count(5)==96 and len(r['trace'])==64
        nr=0
        for t,q in enumerate(r['trace'],1):
            assert q['t']==t and stamp(state)==q['x_sha256'] and re.fullmatch('[0-9a-f]{64}',q['row'])
            free=[a for a in range(start,start+96) if state[a]==5]
            assert sorted(e[0] for e in q['rank'])==free
            order=[]
            for a,y,h in q['rank']:
                assert type(y)==type(a)==int and 0<=y<155136 and y not in [0,1,5,6]
                ent=float.fromhex(h);assert math.isfinite(ent) and 0<=ent<13
                order.append((ent,a,y))
            assert order==sorted(order)
            take=[[a,y] for _,a,y in order[:2 if t<=32 else 1]]
            assert q['commits']==take
            for a,y in take:state[a]=y
            assert stamp(state)==q['z_sha256']
            nr+=len(free);writes+=len(take);rounds+=1
        assert nr==2608 and 5 not in state and [state[start:]]==r['tokens']
        ranks+=nr;y=state[start:];t,=r['texts'];prefix=tuple(y[:(y+[2]).index(2)])
        assert txt.setdefault(prefix,t)==t
        bindings.add(stamp([i,'natural',y,t]))
        if i in sent:
            ref=run(L,i);ref.pop('wall');r.pop('wall')
            assert compact(ref)==compact(r)
    assert (len(bindings),ranks,rounds,writes,cap)==(384,1001472,24576,36864,1529)
    return dict(TIP=TIP,DOC=DOC,manifest=dig(mf),files=len(files)+1,choice=ctx['choice'],E=ne,triples=len(pos),A_equal=128,old_A=len(sent),signature=diffs,sessions=sessions,rounds=rounds,ranks=ranks,writes=writes,max_canvas=cap,bindings=len(bindings))
if __name__=='__main__':print(json.dumps(replay(),indent=2))
