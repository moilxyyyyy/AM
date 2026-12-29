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
LOCK=['6683575342825f8a8afeca830c76caf7e8273612701fa9647e49691e5c5f51f9','ebccf8cde4a4cb10449f344150c36ff7d720a841467f4e5398d57fedaadb4afb']
def parent():
    need(digest(P/'MANIFEST.sha256')=='0c9724d163a186489bf6ab0af2cdfe3674e6b37c599958ab8d44175d7a1ad50a','HISTORY')
    for l in (P/'MANIFEST.sha256').read_text().splitlines():
        h,n=l.split('  ',1)
        need(digest(P/n)==h,'HISTORY:'+n)
    for name,h in v.LOCKS.items():need(digest(ROOT/name)==h,'SOURCE')
    need(digest(OLD/'MANIFEST.sha256')=='20f09353ab9a5f589d99a25ab5ccf784ed44c7b98459ab614c8730b07744e3ec','OLD_LOCK')
    need(digest(OLD/'proof/assets.json')==dict((x[66:],x[:64]) for x in (OLD/'MANIFEST.sha256').read_text().splitlines())['proof/assets.json'],'ASSET_REF')

def stimuli(d,p):
    f=d/'input.jsonl'

    b=lines(f)
    if p=="length":need(digest(f)==LOCK[0],"FREE_LOCK")
    need(len(b)==len(set(x['id'] for x in b))==(48 if p=='length' else 256),'SIZE')
    if p=='length':
        need(f.read_bytes()==(P/'free/panel/blind.jsonl').read_bytes(),'IDENTICAL')
        return b
    need(digest(HERE/'controls.json')=='f482959a0516f78e5ee90d10aa625873220b8438557e07f38f6eb4054eb78063','CONTROL_TEXT')
    ctrl=read(HERE/'controls.json')
    key=lines(P/'choice/panel/key.jsonl')
    prior=lines(P/'choice/panel/blind.jsonl')
    ref={(k['seq'],k['target'],k['rotation'],k['kind']):r for k,r in zip(key,prior)}
    need(b[:16]==prior[-16:],'TOY')
    need(not set(x['id'] for x in prior).intersection(x['id'] for x in b[16:]),'OLD_JOB')
    for idx,(i,j,drop) in enumerate([
        (4,0,{1}),(7,1,{2}),(12,1,{5}),(14,0,{0}),(20,0,{1}),(23,0,{0}),
        (25,1,{0}),(33,1,{0}),(35,1,{0}),(42,0,{0}),(45,1,{1,3}),(50,1,{0})]):
        for r in range(4):
            source=ref[i,j,r,'within']['content']
            head,body=source.split('\nDATA\n')
            data,tail=body.split('\nTOPIC\n')
            obj=json.loads(data)
            turns=ctrl[str(i)][1]
            other=[[x[0],turns[q]] for q,x in enumerate(obj['N'])]
            keep=[x for q,x in enumerate(obj['O']) if q not in drop]
            alt=tail.splitlines()
            line=2+[(r+z)%4 for z in (0,1,3,2)].index(1)
            alt[line]=chr(63+line)+'. '+ctrl[str(i)][0]
            for h in range(5):
                z=b[16+20*idx+5*r+h]
                msg=z['content']
                prefix,body=msg.split('\nDATA\n')
                raw,opts=body.split('\nTOPIC\n')
                need(prefix==head and opts==('\n'.join(alt) if h==4 else tail),'OPTIONS')
                need(v.parse(raw)==dict(obj,O=obj['O'] if h==2 else keep,N=[obj['N'],[],other,other,[]][h]),'CROSS')
                need(z['id']==hashlib.sha256((msg+'\n1').encode()).hexdigest()[:24],'RID')
    need(digest(f)==LOCK[1],'STIMULUS')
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
    need(set(o)=={'probe','rounds','tokens','text'},'MODE_FIELDS')
    need(len(o['rounds'])==64 and (o['probe'] is None)==(m=='floor'),'ROUNDS')
    expected=[]
    for t,s in enumerate(o['rounds'],1):
        free=[q for q,vv in enumerate(z) if vv==5]
        need(set(s)=={'t','before','after','rank','write'},'ROUND_FIELDS')
        rank=s['rank']
        need(s['t']==t and stamp(z)==s['before'],'BEFORE')
        need(sorted(q for q,_,_ in rank)==free and all(v.natural(j) and j<155136 and j not in ban for _,j,_ in rank),'RANK')
        need(rank==sorted(rank,key=lambda a:(v.entropy(a[2]),a[0])),'ORDER')
        if t==57 and m=='natural':
            u=o['probe']
            other=[5 if q==start+16 and j==2 else j for q,j in enumerate(z)]
            need(set(u)=={'before','after','pairs'} and u['before']==stamp(z) and u['after']==stamp(other) and
                 [tup[0] for tup in u['pairs']]==[q for q in free if q<start+8],'PROBE')
            for q,a,b in u['pairs']:
                for n,obj in enumerate([a,b]):
                    fn=f'p-{q}-{n}.f32'
                    expected.append(fn)
                    _,j,h=next(y for y in rank if y[0]==q)
                    inspect_row(obj,ban,folder/fn if folder else None,j if not n else None,h)
                if z==other:need(a==b,'SHAM')
        need(len(s['write'])==math.ceil(len(free)/(65-t)),'BUDGET')
        for (q,j,h),(pos_written,w,info) in zip(rank,s['write']):
            fn=str(q)+'.f32'
            expected.append(fn)
            inspect_row(info,ban,folder/fn if folder else None,j,h)
            need(q==pos_written and w==(info[2] if m=='floor' and j==2 and q<start+8 else j),'POLICY')
            if t==57 and m=='natural' and q<start+8:
                need(next(a for pos,a,_ in u['pairs'] if pos==q)==info,'PROBE_ROW')
            z[q]=w
        need(stamp(z)==s['after'],'AFTER')
    ids=z[start:]
    need(o['tokens']==ids and 5 not in ids and type(o['text'])==str,'FINAL')
    if tok:
        need(o['text']==tok.decode(ids[:ids.index(2)] if 2 in ids else ids,skip_special_tokens=False,clean_up_tokenization_spaces=False),'TEXT')
    if folder:exact(folder,expected)
    return len(expected)

def pair(r,c,special,folder=None,tok=None):
    need(set(r)=={'mount','id','wall','canvas','natural','floor'} and math.isfinite(r['wall']),'PAIR_FIELDS')
    need(r['mount']==MOUNTS['TRI'] and r['id']==c['id'] and r['canvas']==stamp(c) and r['wall']>0,'BIND')
    ban=(set(special)|{5})-{2}
    total=sum(replay(c,m,r[m],ban,folder/m if folder else None,tok) for m in ['natural','floor'])
    for x,y in zip(r['natural']['rounds'],r['floor']['rounds']):
        need(x['before']==y['before'] and x['rank']==y['rank'] and
             [q[2] for q in x['write']]==[q[2] for q in y['write']],'PREFIX')
        if x['after']!=y['after']:break
    else:need(r['natural']['text']==r['floor']['text'],'UNCHANGED')
    return total

def reference(r):
    old=read(P/'free/TRI'/(r['id']+'.json'))
    n=r['natural']
    need(n['tokens']==old['tokens'][0] and n['text']==old['texts'][0],'NATURAL')
    for a,b in zip(n['rounds'],old['trace'],strict=True):
        need(a['rank']==b['rank'] and [x[:2] for x in a['write']]==b['commits'] and
             a['write'][0][2][0]==b['row'],'NATURAL_TRACE')


def arms(p):return ['TRI'] if p=='length' else ['TRI','AR']
def jobs(p,step,b):
    pilot=8 if p=='length' else 36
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

def validate(w,step,asset=None,seal=False,pin=None):
    if pin is None:
        import subprocess
        pin=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    need((w/'code').read_text()==pin+'\n','CODE_REF')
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
            local=asset and (p==phase or step=='evidence-rest')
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
                need(set(plan)=={'rows','arm','eos','special'} and len({tuple(c['x']) for c in plan['rows']})==len(b),'PLAN_UNIQUE')
                if tok:need(sorted(set(tok.all_special_ids))==plan['special'] and tok.eos_token_id==plan['eos'],'TOK')
                parts={c['id']:c for c in old['rows']}
                need(len(plan['rows'])==len(b) and plan['arm']==a and plan['special']==old['special'] and plan['eos']==old['eos'],'PLAN')
                for c,r in zip(plan['rows'],b):
                    need(set(c)=={'id','x','letters'} and all(v.natural(t) and t<(155136 if a=='TRI' else 152064) for t in c['x']) and len(c['x'])>1 and c['id']==r['id'] and c['letters']==old['rows'][0]['letters'] and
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
            last=0
            for s in ([] if level=='plan' else ['pilot'] if level=='pilot' else ['pilot','rest']):
                run=read(path/(s+'.json'))
                batch=jobs(p,s,plan['rows'])
                need(set(run)=={'start','end','ids','device','peak','mount'} and run['device'].isdigit()
                     and last<=run['start'] and math.isfinite(run['end']),'SESSION_META')
                last=run['end']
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
                        reference(r)
                        if folder:exact(folder,['natural','floor'])
                    else:
                        response(r,c,a,folder)
                        if i in parts:
                            history=read(P/'choice'/a/(i+'.json'))
                            need(all(r[k]==history[k] for k in ('scores','row','top')),'TOY_DRIFT')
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
    if step=='evidence-rest':
        need(count=={'length-TRI':[48,9764],'evidence-TRI':[256,256],'evidence-AR':[256,256]},'TOTAL')
        if asset:
            exact(w/'rows',['length','evidence'])
            for phase in ['length','evidence']:exact(w/'rows'/phase,arms(phase))
    print(step,count,digest(w/(step+'.lock')),file=sys.stderr)

def public(w,pin):
    validate(w,'evidence-rest',pin=pin)
    files=set(inventory(w,'evidence-rest'))|{s+'.lock' for s in STEPS}
    content=''.join(digest(w/f)+'  '+f+'\n' for f in sorted(files))
    need((w/'MANIFEST.sha256').read_bytes()==content.encode(),'MANIFEST')
    paths=list(w.rglob('*'))
    need(not any(p.is_symlink() for p in paths) and
         {str(p.relative_to(w)) for p in paths if not p.is_dir()}==files|{'MANIFEST.sha256'},'PUBLIC_SCOPE')

if __name__=='__main__':
    if sys.argv[2]=='public':public(Path(sys.argv[1]),sys.argv[3])
    else:validate(Path(sys.argv[1]),sys.argv[2])
