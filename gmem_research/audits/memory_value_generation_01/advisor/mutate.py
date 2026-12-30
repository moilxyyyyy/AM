"""Mutations on disposable copies. Recompute outer locks and manifest before calling the frozen public entry point."""
from replay import *
import shutil,tempfile
sys.path.insert(0,str(P('valuegen').resolve()))
import audit_run as ar
assert __debug__
with tempfile.TemporaryDirectory() as root:
 d=P(root)/'public'
 shutil.copytree(D,d)
 pos=read(d/'positions.json')
 for case,rule in [('rank','ORDER'),('old','DRIFT'),('device','GPU_CHANGE'),('prefix','EDIT_PATTERN'),('commit','COMMIT')]:
    k=pos[0];path='runs/'+k['A' if case=='old' else 'B']+'.json'
    if case=='device':path='rest.json'
    if case=='prefix':path='plan.json'
    obj=read(d/path)
    if case=='rank':obj['trace'][0]['rank'][-2:]=obj['trace'][0]['rank'][-2:][::-1]
    if case=='old':obj['texts'][0]+='!'
    if case=='device':obj['gpu_hash']='0'*64
    if case=='prefix':next(r for r in obj['rows'] if r['id']==k['B'])['prefix'][25]+=1
    if case=='commit':obj['trace'][0]['commits'][1][1]=99
    (d/path).write_text(compact(obj))
    prev=None
    for stage in ['plan','pilot','rest']:
        f=d/(stage+'.lock');z=read(f);z['previous']=prev
        z['files']={n:dig(d/n) for n in z['files']}
        f.write_text(compact(z));prev=dig(f)
    names=sorted(f.relative_to(d).as_posix() for f in d.rglob('*') if f.is_file() and f.name!='MANIFEST.sha256')
    (d/'MANIFEST.sha256').write_text(''.join(dig(d/n)+'  '+n+'\n' for n in names))
    try:ar.public(d,DOC)
    except ar.audit.Reject as err:
        assert str(err)==rule,(case,err)
        print(case,rule)
    else:raise RuntimeError(case)
    for n in [path,'plan.lock','pilot.lock','rest.lock','MANIFEST.sha256']:shutil.copyfile(D/n,d/n)
