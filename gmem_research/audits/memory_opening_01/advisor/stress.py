"""On real public copies: regenerate file hashes and chained locks before validation."""
from pathlib import Path
import sys,json,tempfile,shutil,subprocess,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit import ROOT,D,REF
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,separators=(',',':'))+'\n')
def state(a):a[5]['state']=a[4]['state']
def duplicate(a):a[6]=a[0]
def drop(a):a[2]['rank'].pop()
def old(a):a[0]['rank'][0][3]='0'*64
def winner(a):
    z=a[1]['rank'][0]
    z[1]=2 if z[1]!=2 else z[5]
def reverse(a):a[2]['rank'].reverse()
for change,msg in [(state,'STATE'),(duplicate,'PAIR'),(drop,'FREE'),(old,'HISTORY'),(winner,'WINNER'),(reverse,'ORDER')]:
    with tempfile.TemporaryDirectory() as folder:
        tmp=Path(folder)/'copy'
        shutil.copytree(D,tmp)
        path=tmp/'rest.json'
        data=json.loads(path.read_bytes())
        change(data['records'])
        save(path,data)
        prev=None
        for stage in ('root','pilot','rest'):
            lock=tmp/(stage+'.lock')
            x=json.loads(lock.read_bytes())
            x['files']={name:h(tmp/name) for name in x['files']}
            x['previous']=prev
            save(lock,x)
            prev=h(lock)
        (tmp/'MANIFEST.sha256').write_text(''.join(h(p)+'  '+p.name+'\n' for p in sorted(tmp.iterdir()) if p.suffix!='.sha256'))
        r=subprocess.run([sys.executable,'-IB',str(ROOT/'opening/check.py'),str(tmp),REF,REF],capture_output=True,text=True)
        assert r.returncode!=0 and r.stderr.strip().endswith('ValueError: '+msg),r.stderr
        print(change.__name__,msg)
