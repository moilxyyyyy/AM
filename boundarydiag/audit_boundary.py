"""Independent validator. No inference, dispatch, plan-builder or score imports."""
import math,re
import numpy as np
from history import D,P,PLAN,ROOT,OLD,parent,read,lines,v,need,digest,stamp,MOUNTS
from verify import exact
STEPS=['plan','pilot','rest']
META=['code','assets.json','blind.jsonl','plan.json','states.json','precision.json']
MOUNT=MOUNTS['TRI']


def archived(file,rec,c,width,scores,low):
    need(digest(file)==rec['row'],'ARCHIVE_SHA')
    x=np.fromfile(file,dtype='<f4')
    need(len(x)==width and np.isfinite(x).all() and int(np.argmax(x))==rec['top']
         and x[c['letters']].tolist()==scores,'ARCHIVE_FLOAT')
    need(int(np.count_nonzero(x.view('<u4')%65536==0))==low,'ALIGNMENT')


def old_rows(report,source=None):
    need(type(report)==list and len(report)==512,'PRECISION_COUNT')
    for idx,a in enumerate(('TRI','AR')):
        path=D/'evidence'/a
        width=155136 if a=='TRI' else 152064
        for n,c in enumerate(read(path/'plan.json')['rows']):
            i=c['id']
            rec=read(path/(i+'.json'))
            item=report[256*idx+n]
            low=item['aligned']
            need(type(low)==int and 0<=low<=width,'GRID')
            scores=rec['scores']
            top=sorted(scores,reverse=True)
            need(item==dict(id=i,arm=a,row=rec['row'],scores=scores,aligned=low,
                            gap=top[0]-top[1],ties=scores.count(top[0])),'PRECISION')
            if source is not None:
                file=source/'evidence'/a/i/'1.f32'
                archived(file,rec,c,width,scores,low)


def state(c,raw):
    offset=len(c['prefix'])+len(c['headers'][0])
    slot=[5]*96
    for step in raw['rounds'][:48]:
        for q,j,_ in step['write']:
            slot[q-offset]=j
    need(slot.count(5)==16 and stamp(c['prefix']+c['headers'][0]+slot)==raw['rounds'][48]['before'],'SNAPSHOT')
    return slot


def row_check(meta,word,hx,ban,file):
    h,e,j,b=meta
    need(v.sha(h) and all(type(x)==float and math.isfinite(x) for x in [b,e]) and
         v.natural(j) and j<155136 and j not in ban|{2},'ROW')
    need(v.natural(word) and word==(2 if e>b or (e==b and j>2) else j),'ARGMAX')
    if file is not None:
        v.row_test(file,h,word,hx,ban,155136)
        x=np.fromfile(file,dtype='<f4')
        need(float(x[2])==e,'EOS_VALUE')
        x[list(ban|{2})]=-np.inf
        need(int(np.argmax(x))==j and float(x[j])==b,'BEST_OTHER')


def replay(c,slot,old,r,special,folder=None,tok=None):
    base=c['prefix']+c['headers'][0]
    off=len(base)
    ban=(set(special)|{5})-{2}
    need(set(r)=={'id','mount','state','wall','root','natural','early'} and r['id']==c['id']
         and r['mount']==MOUNT and r['state']==stamp(base+slot) and 0<r['wall']<math.inf,'BIND')
    files=[]
    def check_rank(rank,y,arm,t):
        need(all(v.natural(r[0]) for r in rank) and len(rank)==65-t and sorted(row[0] for row in rank)==[k for k,j in enumerate(y) if j==5],'FREE')
        order=[(v.entropy(row[2]),row[0]) for row in rank]
        need(order==sorted(order),'ORDER')
        for q,j,h,m in rank:
            name=f'{arm}-{t}-{q}.f32'
            files.append(name)
            row_check(m,j,h,ban,folder/name if folder else None)
    common=r['root']
    check_rank(common,slot,'root',49)
    possible=[z for z in common if z[0] in range(8) and z[1]!=2]
    trigger=common[0][0]==16 and common[0][1]==2 and len(possible)>0
    need((r['early'] is not None)==trigger,'BRANCH')
    for arm in (['natural','early'] if trigger else ['natural']):
        y=list(slot)
        obj=r[arm]
        need(set(obj)=={'steps','tokens','text'} and len(obj['steps'])==16,'STEPS')
        for t,s in enumerate(obj['steps'],49):
            need(set(s)=={'t','before','after','write','rank'} and s['t']==t and s['before']==stamp(base+y),'BEFORE')
            if t==49:
                need(s['rank'] is None,'SHARED')
                rank=common
            else:
                rank=s['rank']
                check_rank(rank,y,arm,t)
            pick=possible[0] if arm=='early' and t==49 else rank[0]
            need(stamp(s['write'])==stamp(pick[:2]),'POLICY')
            q,j=pick[:2]
            if arm=='natural':
                prior=old['rounds'][t-1]
                need([[off+p,w,h] for p,w,h,_ in rank]==prior['rank'] and
                     prior['write']==[[q+off,j,pick[3]]],'REFERENCE')
            y[q]=j
            need(s['after']==stamp(base+y),'AFTER')
        need(stamp(obj['tokens'])==stamp(y) and 5 not in y and type(obj['text'])==str,'END')
        if arm=='natural':need(y==old['tokens'] and obj['text']==old['text'],'NATURAL')
        if y==old['tokens']:need(obj['text']==old['text'],'TEXT_IDENTITY')
        if tok:
            need(tok.decode(y[:(y+[2]).index(2)],skip_special_tokens=False,
                            clean_up_tokenization_spaces=False)==obj['text'],'DECODE')
    if folder:exact(folder,files)
    return int(trigger),len(files)


def manifest(w,n):
    paths=list(META)
    if n:
        paths.append('pilot.json')
        if n==2:paths.append('rest.json')
        paths.extend('runs/'+c['id']+'.json' for c in read(PLAN)['rows'][:8 if n==1 else 48])
    return {p:digest(w/p) for p in sorted(paths)}


def lock(w,n):
    return dict(stage=STEPS[n],prev=digest(w/(STEPS[n-1]+'.lock')) if n else None,files=manifest(w,n))


def verify(w,step,pin,assets=None,archive=None,seal=False):
    parent()
    n=STEPS.index(step)
    need(re.fullmatch('[0-9a-f]{40}',pin) and (w/'code').read_bytes()==(pin+'\n').encode(),'PIN')
    need(read(w/'assets.json')==read(D/'assets.json'),'ASSETS')
    need(digest(w/'blind.jsonl')==digest(D/'length/input.jsonl') and digest(w/'plan.json')==digest(PLAN),'PANEL')
    old_rows(read(w/'precision.json'),archive)
    tok=None
    if assets:
        need(archive is not None,'ARCHIVE')
        if n in (0,2):need(v.asset_check(ROOT,assets)==read(w/'assets.json'),'ASSET_CHECK')
        from transformers import AutoTokenizer
        tok=AutoTokenizer.from_pretrained(str(assets/'models/iLLaDA-8B-Instruct'),local_files_only=True,trust_remote_code=True)
    pl=read(w/'plan.json')
    v.validate_plan(pl,'TRI',{b['id']:(b,) for b in lines(w/'blind.jsonl')},tok)
    states=read(w/'states.json')
    ids=[]
    total=forks=0
    for pos,(c,u) in enumerate(zip(pl['rows'],states,strict=True)):
        i=c['id']
        old=read(D/'length/TRI'/(i+'.json'))['natural']
        need(stamp(u)==stamp(dict(id=i,slot=state(c,old))),'STATE')
        if pos>=[0,8,48][n]:continue
        ids.append(i)
        b,num=replay(c,u['slot'],old,read(w/'runs'/(i+'.json')),pl['special'],w/'rows'/i if assets else None,tok)
        forks+=b
        total+=num
    need((forks,total)==[(0,0),(4,1568),(26,9648)][n],'TOTAL')
    exact(w/'runs',[i+'.json' for i in ids])
    if assets:exact(w/'rows',ids)
    last=0
    for z in range(1,n+1):
        a=read(w/(STEPS[z]+'.json'))
        need(set(a)=={'start','end','peak','mount','device','ids'} and a['device'].isdigit()
             and a['peak']>0 and a['mount']==MOUNT and last<=a['start']<a['end']<math.inf
             and a['ids']==(ids[:8] if z==1 else ids[8:]),'SESSION')
        last=a['end']
    for z in range(n+1):
        p=w/(STEPS[z]+'.lock')
        expected=lock(w,z)
        if seal and z==n:
            need(assets is not None and archive is not None,'LOCAL_ONLY')
            import json
            with p.open('x') as f:json.dump(expected,f,sort_keys=True)
        need(read(p)==expected,'LOCK_'+STEPS[z])
    return [len(ids),forks,total,len(ids)*16+forks*15]


def public(w,pin):
    expected=set(META)|{'runs','pilot.json','rest.json','MANIFEST.sha256'}|{s+'.lock' for s in STEPS}
    exact(w,expected)
    stats=verify(w,'rest',pin)
    files=sorted(set(manifest(w,2))|{s+'.lock' for s in STEPS})
    need(len(files)==59 and (w/'MANIFEST.sha256').read_bytes()==
         ''.join(digest(w/f)+'  '+f+'\n' for f in files).encode(),'MANIFEST')
    return stats


if __name__=='__main__':
    import sys
    from pathlib import Path
    print('public',public(Path(sys.argv[1]),sys.argv[2]))
