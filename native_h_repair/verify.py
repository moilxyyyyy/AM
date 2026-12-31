"""CPU verification and semantic regression fixtures. No model, tokenizer or external packages."""
from pathlib import Path
from copy import deepcopy
import json,sys,subprocess,tempfile
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import materialize as a
import independent as b
def expect(name,tag,fun):
    try:fun()
    except ValueError as e:
        if str(e).split()[-1]!=tag:raise
        print(name,tag)
        return
    raise AssertionError(name)
def guard(i,o,y):
    s=' '.join(a[0] for a in y).casefold()
    anchors={40:('sister',),49:('mother taught','father worked in healthcare','harmonious','strictness','compassion'),
             68:('one-off','light snack'),87:('2018','placeholder'),132:('not a sustained interest',),
             145:('30 may 2023','july 1 fine','moving day'),175:('dislikes science fiction','thrillers'),
             185:('assignment','not an electrician'),230:('standard xiaomi 12','20w','30w','pd','portability'),
             234:('not married','event planning'),247:('friend','about 50','parties'),
             248:('fictional','vinland saga','golden kamuy'),255:('neighbor','exceptionally intelligent'),
             302:('revised text','draft describes','human resource management')}
    a.require(all(txt in s for txt in anchors.get(i,())),'DETAIL')
    if i==234:
        a.require('wife' not in s and all(['Partner '+z[0][5:],z[1],z[2]] in y for z in o[6:]),'REBIND')
    if i==230:a.require('owns a xiaomi 12 pro' not in s,'OWNER')
    if i==295:a.require('prefers tactical rpgs' not in s,'CONFLICT')
def main():
    f,t,q,h,lines=a.load()
    rows,_=a.build(f,t,q,h,lines)
    args=b.corpus()
    for i,r in enumerate(rows,1):
        ref,_=b.one(*args[i-1])
        b.verify(r,ref)
        guard(i,f[i-1]['old_items'],r['target'])
    with tempfile.TemporaryDirectory() as tmp:
        def run(script,*flags,success=True):
            p=subprocess.run([sys.executable,'-I','-B',str(D/script),*flags],cwd=tmp,capture_output=True)
            a.require((p.returncode==0)==success,script+' '+p.stderr.decode()[-180:])
            return p
        path=Path(tmp)/'local.jsonl'
        run('materialize.py','--private',path)
        a.require(path.stat().st_mode&0o777==0o600 and path.read_bytes()==a.blob(rows),'PRIVATE')
        p=run('materialize.py','--private',path,success=False)
        a.require(b'FileExistsError' in p.stderr and path.read_bytes()==a.blob(rows),'OVERWRITE')
        for cmd,flags,name in [('materialize.py',['--table'],'targets.csv'),('independent.py',[path],'cases.csv'),('compare.py',[],'summary.json')]:
            a.require(run(cmd,*flags).stdout==(D/name).read_bytes(),'COLD '+name)
    # Re-encode every modified object and rebind the outer digest, so tests reach interior checks.
    def copy(x):
        raw=a.wire(x).encode()
        return envelope(raw,a.sha(raw))
    expect('missing','POOL',lambda:a.build(f[:-1],t,q,h,lines))
    expect('duplicate','POOL',lambda:a.build(f,[t[1],*t[1:]],q,h,lines))
    expect('foreign','POOL',lambda:a.build(f,t,[copy(dict(q[0],uid='other')),*q[1:]],h,lines))
    def edit(i,line=None,change=None):
        s=deepcopy(f[i-1])
        z=deepcopy(next(y for y in t if y['uid']==s['uid']))
        u=next(y for y in q if y['uid']==s['uid'])
        v=h[i-1].copy()
        if change:change(s,z,v)
        a.repair(i,*copy([s,z,u,v,line or lines[i-1]]))
    def tamper(s,z,v):
        s['new_dialogue'][0]['role']='other'
        v['source']=a.dig(s)
    expect('altered-role-rehashed','VIEW',lambda:edit(1,change=tamper))
    expect('target','ORIGINAL',lambda:edit(1,change=lambda s,z,v:z['target'].pop()))
    expect('mode','JOIN',lambda:edit(1,change=lambda s,z,v:z.update(mode='PLAN')))
    for i,line,tag in [(14,'14 c3 skip','U_DECISION'),(14,'14 c3 -3 +3 twice','U_DECISION'),
         (1,'1 c4 -0 drop','U_DECISION'),(1,'1 c9 far','ANCHOR'),(1,'1 x4 miss','CORE'),
         (1,'1 c4 extra|+ n False@Tasks/Other','EXTRAS'),(1,'1 c4 same|1 n =|1 n =','PATCH'),
         (1,'1 c missing','ROW'),(1,'1 cm merge','MERGE'),(40,'40 c4 missing','PARTIAL'),
         (132,'132 5 absent','EXTRAS'),(234,'234 c gap|~ 6789ABC','REBIND')]:
        expect('edit-'+str(i),tag,lambda:edit(i,line))
    o=f[0]['old_items']
    y=rows[0]['target']
    for name,bad,tag in [('old-drift',[['changed','b',None]]+y[1:],'KEEP'),('sort',y[:1]+y[:0:-1],'ORDER'),
        ('duplicate',y[:2]+y[1:2],'DUP'),('stale',y[:1]+[[o[1][0].swapcase()+' ','different',None]],'REENTRY'),
        ('empty-label',y[:1]+[['z','',None]],'TRIPLE'),('unknown',y[:1]+[['z','a','unknown']],'META')]:
        expect(name,tag,lambda:a.check(o,copy(bad),[1],len(bad)-1))
    for i,phrase in [(49,'harmonious'),(145,'July 1 fine'),(230,'standard Xiaomi 12'),(248,'Golden Kamuy'),(255,'exceptionally intelligent')]:
        bad=copy(rows[i-1]['target'])
        for z in bad:z[0]=z[0].replace(phrase,'?')
        expect('fragment-'+str(i),'DETAIL',lambda:guard(i,f[i-1]['old_items'],copy(bad)))
    expect('spouse','REBIND',lambda:guard(234,f[233]['old_items'],copy(rows[233]['target'][:-1])))
    for i,val,tag in [(230,'Owns a Xiaomi 12 Pro','OWNER'),(295,'Prefers tactical RPGs','CONFLICT')]:
        expect('suffix-'+str(i),tag,lambda:guard(i,[],copy(rows[i-1]['target']+[[val,'a',None]])))
    for field in ('uid','group_key','source','view_hash','original','mode','plan','target'):
        bad=deepcopy(rows[0])
        if field=='target':bad[field][-1][2]='past' if bad[field][-1][2]!='past' else 'current'
        elif field=='plan':bad[field]['drop']=[]
        else:bad[field]='other'
        expect('B-'+field,field,lambda:b.verify(copy(bad),b.one(*args[0])[0]))
    print('PASS 309 CPU cold/private/exclusive/dual')
def envelope(buf,pin):
    a.require(a.sha(buf)==pin,'OUTER')
    return json.loads(buf)
if __name__=='__main__':main()
