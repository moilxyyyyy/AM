"""Independent verifier. No imports from the generator, model worker, orchestration or scorer."""
import math,sys,collections,csv
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT/'basediag'))
import audit as v
from audit import need,parse,read,lines,stamp,digest,MOUNTS
OLD=ROOT/'experiment_artifacts/memory_layers_01'
N=[4,7,12,14,20,23,25,33,35,42,45,50]
LOCK={'free':('6683575342825f8a8afeca830c76caf7e8273612701fa9647e49691e5c5f51f9',
              'f5020c11f5c5ffbac74f98fb2864f4145b5de845daf5f16b1e00143f22bd0f0e'),
      'choice':('f05a385e0157dc436cae324557e877d739939faab33f5c0957fef604d9100bd0',
                '04e6feca503f443f5d42572dd226bc6202e39ccda4a6a0c400b79a9751af0621')}
STEPS=('free-plan','free-pilot','free-rest','choice-plan','choice-pilot','choice-rest')

def parent():
    need(digest(OLD/'MANIFEST.sha256')=='20f09353ab9a5f589d99a25ab5ccf784ed44c7b98459ab614c8730b07744e3ec','PARENT')
    for line in (OLD/'MANIFEST.sha256').read_text().splitlines():
        h,name=line.split('  ',1)
        need(digest(OLD/name)==h,'OLD:'+name)
    return {(i,c):(r,rid) for rid,(r,i,c) in v.panel(ROOT,OLD/'panel').items()}

def panel(d,phase):
    prev=parent()
    blind,key=[lines(d/(s+'.jsonl')) for s in ['blind','key']]
    need(len(blind)==len(key)==(48 if phase=='free' else 400) and
         len({r['id'] for r in blind})==len(key),'PANEL_COUNT')
    if phase=='choice':
        path=HERE/'items.tsv'
        need(digest(path)=='d3a199abbbc1cafd809fe344af5e6a0e45f366084c8e3a55a0a94a3baa543a90','ITEMS')
        with path.open(encoding='utf8') as f:
            items={(int(r[0]),int(r[1])):r[2:] for r in list(csv.reader(f,delimiter='\t'))[1:]}
        src=lines(ROOT/v.B/'infer/inputs.jsonl')
        need(set(items)=={(i,j) for i in N for j in range(2)},'COVERAGE')
        for (i,j),it in items.items():
            lo,hi=v.FIRST[v.SEQS.index(i)],v.LAST[v.SEQS.index(i)]
            need(all(lo<=int(t)<=hi and src[i-1]['N'][int(t)][0]=='user' for t in it[0].split(',')),'EVIDENCE')
    for r,k in zip(blind,key):
        need(r['id']==k['id'] and set(r)=={'content','id','n'} and r['n']==1,'ID')
        i,j=k['seq'],k['target']
        if i:
            old,ident=prev[i,'L'+str(j)]
            main,body=old['content'].split('\nDATA\n')
            lead,topic=main.split('\nTOPICS\n')
        if phase=='free':
            want=old['content'] if k['kind']=='front' else lead+'\nDATA\n'+body+'\nTOPICS\n'+topic
            need(k['old']==ident and r['content']==want,'MOVE_ONLY')
        else:
            text,opts=r['content'].split('\nOPTIONS\n')
            a,top=text.split('\nTOPIC\n')
            payload=parse(a.split('\nDATA\n')[1])
            options=opts.splitlines()
            need([x[:3] for x in options]==[x+'. ' for x in 'ABCD'] and len(set(x[3:] for x in options))==4,'OPTIONS')
            if i:
                base=parse(body)
                typ=k['kind']
                if typ=='empty':
                    base['N']=[]
                need(payload==base and top==topic,'EVIDENCE_VIEW')
                values=items[i,j][1:]+['Insufficient evidence in N for this topic.']
                if typ in ('false','rival'):
                    values[2]=items[i,1-j][2 if typ=='false' else 1]
                need(sorted(k['order'])==[0,1,2,3] and
                     [x[3:] for x in options]==[values[t] for t in k['order']],'OPTION_BIND')
                answer=values[3 if typ=='empty' else 0]
                need(options[k['answer']][3:]==answer,'ANSWER')
            else:
                need(options[k['answer']][3:].split()[-1]==payload['N'][0][1].split()[-1],'TOY')
    for idx,name in enumerate(['blind','key']):
        need(digest(d/(name+'.jsonl'))==LOCK[phase][idx],'LOCK_'+name)
    return blind,key

def choices(plan,arm,blind,tok):
    ar=arm=='AR'
    cap=152064 if ar else 155136
    need(len(plan['rows'])==400 and plan['arm']==arm and plan['eos']==(151645 if ar else 2),'CHOICE_PLAN')
    old=read(OLD/'results'/arm/'plan.json')
    need(plan['special']==old['special'],'SPECIAL')
    for c,b in zip(plan['rows'],blind,strict=True):
        x,y=c['x'],c['letters']
        need(set(c)=={'x','letters','id'} and c['id']==b['id'] and len(y)==len(set(y))==4 and
             not set(y).intersection(plan['special']) and all(type(vv)==int and 0<=vv<cap for vv in x+y),'CODES')
        need(1<len(x)<=8192-int(ar) and (ar or x[-1]==5 and x.count(5)==1),'ANSWER_POS')
        if tok is not None:
            msg=[dict(role='user',content=b['content'])]
            t=tok.apply_chat_template(msg,tokenize=True,enable_thinking=False,add_generation_prompt=True)
            p=list(t if isinstance(t,list) else t['input_ids'])
            need(x==(p if ar else p+[5]),'RENDER_CHOICE')
            for z,l in zip(y,'ABCD'):
                need(tok.decode([z],skip_special_tokens=False,clean_up_tokenization_spaces=False)==l and
                     tok(l,add_special_tokens=False)['input_ids']==[z],'LETTER')
    need(len({tuple(q['letters']) for q in plan['rows']})==1,'SAME_LABELS')

def response(r,c,arm,folder):
    cap=152064 if arm=='AR' else 155136
    need(set(r)=={'id','arm','mount','canvas','row','scores','top','winner','ties','wall'} and
         r['id']==c['id'] and r['arm']==arm and r['mount']==MOUNTS[arm] and r['canvas']==stamp(c),'BIND')
    s=r['scores']
    need(v.sha(r['row']) and 0<r['wall']<math.inf and v.natural(r['top']) and r['top']<cap and
         len(s)==4 and all(type(f)==float and math.isfinite(f) for f in s),'SCORES')
    best=max(range(4),key=lambda i:s[i])
    need(v.natural(r['winner']) and v.natural(r['ties']) and best==r['winner'] and
         sum(z==s[best] for z in s)==r['ties'],'DECISION')
    if r['top'] in c['letters']:
        need(s[c['letters'].index(r['top'])]==s[best],'TOP')
    if folder is not None:
        p=folder/'1.f32'
        need(digest(p)==r['row'] and p.stat().st_size==4*cap,'ROW_DIGEST')
        a=np.fromfile(p,dtype='<f4')
        need(np.isfinite(a).all() and int(a.argmax())==r['top'] and
             all(float(a[k])==f for k,f in zip(c['letters'],s)),'FLOATS')

def exact(d,names):
    need(d.is_dir() and not d.is_symlink() and {p.name for p in d.iterdir()}==set(names)
         and all(not p.is_symlink() for p in d.iterdir()),'FILES:'+d.name)

def check_phase(w,phase,state,assets=None):
    root=w/phase
    exact(root,['panel',*MOUNTS])
    exact(root/'panel',['key.jsonl','blind.jsonl'])
    blind,key=panel(root/'panel',phase)
    stats={}
    for arm,m in MOUNTS.items():
        path=root/arm
        ar=arm=='AR'
        tok=None
        if assets is not None:
            from transformers import AutoTokenizer
            tok=AutoTokenizer.from_pretrained(str(assets/'models'/('Qwen2.5-7B-Instruct' if ar else 'iLLaDA-8B-Instruct')),
                                              local_files_only=True,trust_remote_code=not ar)
        plan=read(path/'plan.json')
        if phase=='free':
            v.validate_plan(plan,arm,{r['id']:(r,) for r in blind},tok)
            old=read(OLD/'results'/arm/'plan.json')
            prev={x['id']:x for x in old['rows']}
            need(plan['special']==old['special'] and
                 all(c==prev[k['old']] for c,k in zip(plan['rows'],key) if k['kind']=='front'),'FRONT')
            need(all(plan['rows'][j]['prefix']!=plan['rows'][j+1]['prefix'] for j in range(0,48,2)),'NEAR')
        else:
            choices(plan,arm,blind,tok)
        wanted=['plan.json']
        ids=[]
        forwards=0
        prev_end=0
        for p in ([] if state=='plan' else ['pilot'] if state=='pilot' else ['pilot','rest']):
            jobs=[c for c,k in zip(plan['rows'],key,strict=True) if (k['seq'] in (0,4))==(p=='pilot')]
            session=read(path/(p+'.json'))
            need(session['mount']==m and session['ids']==[c['id'] for c in jobs] and
                 session['peak']>0 and session['device'].isdigit() and
                 prev_end<=session['start']<session['end'],'SESSION')
            prev_end=session['end']
            wanted.append(p+'.json')
            for c in jobs:
                name=c['id']+'.json'
                wanted.append(name)
                ids.append(c['id'])
                r=read(path/name)
                local=w/'rows'/phase/arm/c['id'] if assets is not None else None
                if phase=='choice':
                    response(r,c,arm,local)
                    forwards+=1
                    count=1
                else:
                    forwards+=v.verify_one(r,arm,c,plan['special'],tok,local)
                    count=1 if ar else 64
                if local:
                    exact(local,[f'{t+1}.f32' for t in range(count)])
        exact(path,wanted)
        if assets is not None and ids:
            exact(w/'rows'/phase/arm,ids)
        stats[arm]=[len(ids),forwards]
    return stats

def inventory(w,step):
    phase,state=step.split('-')
    files=['code','assets.json']
    for p in (['free','choice'] if phase=='choice' else ['free']):
        level=state if phase==p else 'rest'
        d=w/p
        files.extend([p+'/panel/'+k+'.jsonl' for k in ('blind','key')])
        meta=lines(d/'panel/key.jsonl')
        for arm in MOUNTS:
            prefix=p+'/'+arm+'/'
            files.append(prefix+'plan.json')
            if level!='plan':
                files.append(prefix+'pilot.json')
                if level=='rest':
                    files.append(prefix+'rest.json')
                files.extend(prefix+k['id']+'.json' for k in meta if level=='rest' or k['seq'] in (0,4))
    return {p:digest(w/p) for p in sorted(files)}

def verify(w,step,assets=None,sealing=False):
    phase,state=step.split('-')
    n=STEPS.index(step)
    need(v.sha((w/'code').read_text().strip().ljust(64,'0')) and len((w/'code').read_text().strip())==40,'CODE')
    need(read(w/'assets.json')==read(OLD/'proof/assets.json')['verified_assets'],'ASSETS')
    if assets is not None and state=='rest':
        need(v.asset_check(ROOT,assets)==read(w/'assets.json'),'RECHECK_ASSETS')
    if phase=='choice':
        check_phase(w,'free','rest')
    stats=check_phase(w,phase,state,assets)
    for k in range(n+1):
        current=STEPS[k]
        receipt=w/(current+'.lock')
        obj=dict(step=current,files=inventory(w,current),previous=digest(w/(STEPS[k-1]+'.lock')) if k else None)
        if sealing and k==n:
            need(assets is not None,'LOCAL_REQUIRED')
            import json
            with receipt.open('x') as f:
                f.write(json.dumps(obj,sort_keys=True)+'\n')
        need(read(receipt)==obj,'BROKEN_CHAIN:'+current)
    print(step,stats,digest(w/(step+'.lock')),flush=True)

if __name__=='__main__':
    w=Path(sys.argv[1])
    verify(w,sys.argv[2])
