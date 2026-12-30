"""Reseal copies of real artifacts; no edits to originals."""
import sys,json,tempfile,shutil,contextlib,io
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import replay as r
assert not sys.flags.optimize
jobs,ranks=r.inputs()
def test(msg,mut):
    with tempfile.TemporaryDirectory() as folder:
        d=Path(folder)/'mock'
        shutil.copytree(r.D,d)
        a,b=[json.loads((d/(s+'.json')).read_bytes()) for s in ('pilot','rest')]
        mut(a['records'],b['records'])
        files={}
        prev=None
        ids=[]
        n=lines=0
        for stage,z in zip(('pilot','rest'),[a,b]):
            p=d/(stage+'.json')
            z['forwards']=sum(len(t['fresh']) for t in z['records'])
            n+=z['forwards']
            lines+=sum(len(v['rank']) for t in z['records'] for v in t['fresh'])
            ids.extend(t['id'] for t in z['records'])
            p.write_text(json.dumps(z,ensure_ascii=False,separators=(',',':'))+'\n')
            files[p.name]=r.H(p)
            lk=d/(stage+'.lock')
            doc=json.loads(lk.read_bytes())
            doc.update(files=files,ids=ids,forwards=n,rows=lines,previous=prev)
            lk.write_text(json.dumps(doc,separators=(',',':'))+'\n')
            prev=r.H(lk)
        m=d/'MANIFEST.sha256'
        m.write_text(''.join(r.H(f)+'  '+f.name+'\n' for f in sorted(d.iterdir()) if f!=m))
        try:
            with contextlib.redirect_stdout(io.StringIO()):r.run(jobs,ranks,d,False)
        except AssertionError as err:
            assert str(err)==msg,(msg,err)
            print('REJECT',msg)
        else:raise AssertionError('accepted mutant')
test('request',lambda a,b:b.reverse())
test('step',lambda a,b:a[1]['paths']['T'][3].__setitem__(0,'T43'))
test('state',lambda a,b:a[0]['fresh'][0].update(state='0'*64))
test('order',lambda a,b:a[0]['fresh'][0]['rank'].reverse())
test('positions',lambda a,b:a[1]['fresh'][0]['rank'].pop())
test('surplus',lambda a,b:a[0]['fresh'].append(a[0]['fresh'][0]))
test('terminal',lambda a,b:a[2]['T'][0].__setitem__(0,123))
test('terminal',lambda a,b:a[1]['E'][0].__setitem__(95,123))
