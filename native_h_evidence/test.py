"""Change one local fixture at a time, refresh checksums, require a semantic rejection."""
from pathlib import Path
import hashlib, subprocess, tempfile, sys
root=Path.cwd()
d=Path('native_h_evidence')
checks=['INPUTS.sha256','SEAL.sha256','MANIFEST.sha256']
files={str(d/p) for p in checks}
for p in checks:
    files.update(line.split('  ',1)[1] for line in (d/p).read_text().splitlines())
def check(path, script):
    r=subprocess.run([sys.executable,'-I','-B',str(d/script)],cwd=path,capture_output=True,text=True)
    if r.returncode: assert 'AssertionError' in r.stderr, r.stderr[-250:]
    return r.returncode==0
def trial(f='',a='',b='',script='build.py'):
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        t=Path(tmp)
        for p in files:
            (t/p).parent.mkdir(parents=True,exist_ok=True)
            (t/p).write_bytes((root/p).read_bytes())
        if f:
            x=t/d/f
            s=x.read_text()
            assert a in s and a!=b
            x.write_text(s.replace(a,b,1))
            for p in checks:
                p=t/d/p
                names=[line.split('  ',1)[1] for line in p.read_text().splitlines()]
                p.write_text(''.join(hashlib.sha256((t/q).read_bytes()).hexdigest()+'  '+q+'\n' for q in names))
        for p in checks:
            subprocess.run(['sha256sum','--status','-c',str(d/p)],cwd=t,check=True)
        assert check(t,script)==(not f),f
trial()
trial(script='second.py')
trial('cards.tsv','short responses','short answers')
trial('cards.tsv','I rank','I never rank')
trial('cards.tsv','1\t10\t','1\t11\t')
trial('direct.tsv','1\t10\t','1\t9\t')
trial('screen.csv',',inspect,',',move,','second.py')
trial('cells.csv','4,0,0,0,above','4,0,0,0,below','second.py')
trial('cells.csv','4,0,0,0,above,1','4,0,0,0,above,0','second.py')
trial('cells.csv',',1280,1333,',',1280,1334,','second.py')
trial('cells.csv',',1363,234,',',1363,235,','second.py')
print('Two positive controls. Nine changed copies rejected.')
