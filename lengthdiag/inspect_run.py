"""Independent public replay and offline local validation. No producer imports."""
import sys,json,math,re,hashlib
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(1,str(ROOT/'topicdiag'))
from verify import v,need,stamp,digest,read,lines,MOUNTS,exact,response,OLD
P=ROOT/'experiment_artifacts/memory_topic_recognition_01'
STEPS=[p+'-'+s for p in ['length','evidence'] for s in ['plan','pilot','rest']]
LOCK=['6683575342825f8a8afeca830c76caf7e8273612701fa9647e49691e5c5f51f9','159a62cfa78745fc0d33e0b7ce19a5621e9e351485b1b0dff3001e9d3228aaa1']
def parent():
    need(digest(P/'MANIFEST.sha256')=='0c9724d163a186489bf6ab0af2cdfe3674e6b37c599958ab8d44175d7a1ad50a','HISTORY')
    for l in (P/'MANIFEST.sha256').read_text().splitlines():
        h,n=l.split('  ',1)
        need(digest(P/n)==h,'HISTORY:'+n)
    for name,h in v.LOCKS.items():need(digest(ROOT/name)==h,'SOURCE')
    need(digest(OLD/'proof/assets.json')==dict((x[66:],x[:64]) for x in (OLD/'MANIFEST.sha256').read_text().splitlines())['proof/assets.json'],'ASSET_REF')

def stimuli(d,p):
    f=d/'input.jsonl'
    need(digest(f)==LOCK[int(p=='evidence')],'STIMULUS')
    b=lines(f)
    need(len(b)==len(set(x['id'] for x in b))==(48 if p=='length' else 304),'SIZE')
    if p=='length':
        need(f.read_bytes()==(P/'free/panel/blind.jsonl').read_bytes(),'IDENTICAL')
        return b
    raw=lines(ROOT/v.B/'infer/inputs.jsonl')
    key=lines(P/'choice/panel/key.jsonl')
    prior=lines(P/'choice/panel/blind.jsonl')
    ref={(k['seq'],k['target'],k['rotation'],k['kind']):r for k,r in zip(key,prior)}
    need(b[:16]==prior[-16:],'TOY')
    for idx,(i,j,drop,don,lo,end) in enumerate([
        (4,0,{1},25,0,3),(7,1,{2},33,0,5),(12,1,{5},42,10,13),(14,0,{0},25,0,8),
        (20,0,{1},33,0,5),(23,0,{0},25,0,3),(25,1,{0},33,0,4),(33,1,{0},25,0,8),
        (35,1,{0},35,0,3),(42,0,{0},12,8,11),(45,1,{1,3},45,0,9),(50,1,{0},50,0,5)]):
        for r in range(4):
            a=16+idx*24+r*6
            need(b[a]==ref[i,j,r,'within'] and b[a+2]==ref[i,j,r,'empty'],'CONTROL')
            def split(z):
                start,y=z['content'].split('\nDATA\n')
                x,t=y.split('\nTOPIC\n')
                return (start,t),json.loads(x)
            seed,obj=split(b[a])
            for h,z in enumerate(b[a:a+6]):
                head,x=split(z)
                need(head==seed and x==dict(obj,N=[obj['N'],[],raw[don-1]['N'][lo:end]][h//2],
                    O=[u for q,u in enumerate(obj['O']) if h%2==0 or q not in drop]),'CROSS')
    return b

def inspect_row(info,ban,path,top=None,ent=None):
    h,e,j,b=info
    need(v.sha(h) and math.isfinite(e) and math.isfinite(b) and v.natural(j) and j<155136 and j not in ban|{2},'PAIR')
    if top is not None:
        need(top in (2,j) and (top==2)==(e>b or e==b and j>2),'WIN')
    if path:
        if top is not None:v.row_test(path,h,top,ent,ban,155136)
        need(digest(path)==h,'DIGEST')
        x=np.fromfile(path,dtype='<f4')
        need(len(x)==155136 and np.isfinite(x).all() and x[2].item()==e,'FLOAT')
        x[list(ban|{2})]=-np.inf
        need(x.argmax()==j and x[j].item()==b,'ALTERNATIVE')

def replay(c,m,o,ban,folder=None,tok=None):
    z=list(c['prefix'])+c['headers'][0]
    start=len(z)
    z.extend([5]*96)
    need(len(o['rounds'])==64 and (o['probe'] is None)==(m=='floor'),'ROUNDS')
    expected=[]
    for t,s in enumerate(o['rounds'],1):
        free=[q for q,vv in enumerate(z) if vv==5]
        rank=s['rank']
        need(s['t']==t and stamp(z)==s['before'],'BEFORE')
        need(sorted(q for q,_,_ in rank)==free and all(v.natural(j) and j<155136 and j not in ban for _,j,_ in rank),'RANK')
        need(rank==sorted(rank,key=lambda a:(v.entropy(a[2]),a[0])),'ORDER')
        if t==57 and m=='natural':
            u=o['probe']
            other=[5 if start+8<=q<start+17 and j==2 else j for q,j in enumerate(z)]
            need(u['before']==stamp(z) and u['after']==stamp(other) and
                 [tup[0] for tup in u['pairs']]==[q for q in free if q<start+8],'PROBE')
            for q,a,b in u['pairs']:
                for n,obj in enumerate([a,b]):
                    fn=f'p-{q}-{n}.f32'
                    expected.append(fn)
                    _,j,h=next(y for y in rank if y[0]==q)
                    inspect_row(obj,ban,folder/fn if folder else None,j if not n else None,h)
                if z==other:need(a==b,'SHAM')
        need(len(s['write'])==math.ceil(len(free)/(65-t)),'BUDGET')
        for (q,j,h),(u,w,info) in zip(rank,s['write']):
            fn=str(q)+'.f32'
            expected.append(fn)
            inspect_row(info,ban,folder/fn if folder else None,j,h)
            need(q==u and w==(info[2] if m=='floor' and j==2 and q<start+8 else j),'POLICY')
            z[q]=w
        need(stamp(z)==s['after'],'AFTER')
    ids=z[start:]
    need(o['tokens']==ids and 5 not in ids and type(o['text'])==str,'FINAL')
    if tok:
        need(o['text']==tok.decode(ids[:ids.index(2)] if 2 in ids else ids,skip_special_tokens=False,clean_up_tokenization_spaces=False),'TEXT')
    if folder:exact(folder,expected)
    return len(expected)

def pair(r,c,special,folder=None,tok=None):
    need(r['mount']==MOUNTS['TRI'] and r['id']==c['id'] and r['canvas']==stamp(c) and r['wall']>0,'BIND')
    ban=(set(special)|{5})-{2}
    total=sum(replay(c,m,r[m],ban,folder/m if folder else None,tok) for m in ['natural','floor'])
    for x,y in zip(r['natural']['rounds'],r['floor']['rounds']):
        need(x['before']==y['before'] and x['rank']==y['rank'] and
             [q[2] for q in x['write']]==[q[2] for q in y['write']],'PREFIX')
        if x['after']!=y['after']:break
    else:need(r['natural']['text']==r['floor']['text'],'UNCHANGED')
    return total

def arms(p):return ['TRI'] if p=='length' else ['TRI','AR']
def jobs(p,step,b):
    pilot=8 if p=='length' else 40
    return b[:pilot] if step=='pilot' else b[pilot:]
def inventory(w,step):
    out=['code','assets.json']
    for u in STEPS[:STEPS.index(step)+1]:
        p,s=u.split('-')
        name=p+'/input.jsonl'
        if s=='plan':out.append(name)
        for a in arms(p):
            pre=p+'/'+a+'/'
            out.append(pre+s+'.json')
            if s!='plan':out.extend(pre+x['id']+'.json' for x in jobs(p,s,lines(w/name)))
    return {x:digest(w/x) for x in sorted(out)}

def validate(w,step,asset=None,seal=False):
    parent()
    need(re.fullmatch('[0-9a-f]{40}',(w/'code').read_text().strip()),'PIN')
    need(read(w/'assets.json')==read(P/'assets.json'),'ASSETS')
    phase,state=step.split('-')
    if asset and state=='rest':need(v.asset_check(ROOT,asset)==read(w/'assets.json'),'RECHECK')
    count={}
    for p in (['length'] if phase=='length' else ['length','evidence']):
        d=w/p
        exact(d,['input.jsonl']+arms(p))
        level=state if p==phase else 'rest'
        b=stimuli(d,p)
        for a in arms(p):
            path=d/a
            tok=None
            local=asset and p==phase
            if local:
                from transformers import AutoTokenizer
                tok=AutoTokenizer.from_pretrained(str(asset/'models'/('iLLaDA-8B-Instruct' if a=='TRI' else 'Qwen2.5-7B-Instruct')),
                                                local_files_only=True,trust_remote_code=a=='TRI')
            plan=read(path/'plan.json')
            old=read(P/('free' if p=='length' else 'choice')/a/'plan.json')
            if p=='length':
                need(plan==old,'FREE_PLAN')
                v.validate_plan(plan,a,{r['id']:(r,) for r in b},tok)
            else:
                parts={c['id']:c for c in old['rows']}
                need(len(plan['rows'])==len(b) and plan['arm']==a and plan['special']==old['special'] and plan['eos']==old['eos'],'PLAN')
                for c,r in zip(plan['rows'],b):
                    need(c['id']==r['id'] and c['letters']==old['rows'][0]['letters'] and
                         (c['id'] not in parts or c==parts[c['id']]) and len(c['x'])<8192 and
                         (a=='AR' or c['x'].count(5)==1 and c['x'][-1]==5),'CUE')
                    if tok:
                        raw=tok.apply_chat_template([dict(role='user',content=r['content'])],tokenize=True,
                                                    enable_thinking=False,add_generation_prompt=True)
                        need(c['x']==list(raw if isinstance(raw,list) else raw['input_ids'])+([5] if a=='TRI' else []),'RENDER')
                        need(all(tok.decode([i],skip_special_tokens=False,clean_up_tokenization_spaces=False)==j for i,j in zip(c['letters'],'ABCD')),'CODE')
            ids=[]
            files=['plan.json']
            rows=0
            for s in ([] if level=='plan' else ['pilot'] if level=='pilot' else ['pilot','rest']):
                run=read(path/(s+'.json'))
                batch=jobs(p,s,plan['rows'])
                need(run['ids']==[x['id'] for x in batch] and run['mount']==MOUNTS[a] and run['end']>run['start'] and run['peak']>0,'SESSION')
                files.append(s+'.json')
                for c in batch:
                    i=c['id']
                    ids.append(i)
                    files.append(i+'.json')
                    r=read(path/(i+'.json'))
                    folder=w/'rows'/p/a/i if local else None
                    if p=='length':
                        rows+=pair(r,c,plan['special'],folder,tok)
                        if folder:exact(folder,['natural','floor'])
                    else:
                        response(r,c,a,folder)
                        if folder:exact(folder,['1.f32'])
                        rows+=1
            exact(path,files)
            if local and ids:exact(w/'rows'/p/a,ids)
            count[p+'-'+a]=[len(ids),rows]
    for n,u in enumerate(STEPS[:STEPS.index(step)+1]):
        f=w/(u+'.lock')
        obj=dict(stage=u,prev=digest(w/(STEPS[n-1]+'.lock')) if n else None,files=inventory(w,u))
        if seal and u==step:
            need(asset is not None,'LOCAL')
            with f.open('x') as fp:json.dump(obj,fp,sort_keys=True)
        need(read(f)==obj,'CHAIN:'+u)
    print(step,count,digest(w/(step+'.lock')))
if __name__=='__main__':validate(Path(sys.argv[1]),sys.argv[2])
