"""Exercise substantive checks in temporary copies, independent of output manifests."""
import tempfile,shutil,subprocess,sys,csv
from pathlib import Path
assert __debug__
D=Path(__file__).resolve().parent
tests=[('dev.txt','1 I 0 0C','1 I 1 0C','bind.py'),('dev.txt','24 O 1 C0','24 O 1 CC','bind.py'),('train.txt','1 G ','1 - ','bind.py'),('bindings.csv',',',',','bind.py'),('summary.json','"eligible": 252','"eligible": 251','second.py'),('matches.csv','','','second.py'),('development.csv','persistent','gain','second.py'),('copy.csv','','','check.py')]
with tempfile.TemporaryDirectory() as root:
 root=Path(root)
 for name in ['native_h1','native_h_preflight','native_h_preflight_review','valuegen','gmem_research','native_h0','native_h0b','native_h_repair','native_h_paired_review','experiment_artifacts']:
  (root/name).symlink_to(D.parent/name,target_is_directory=True)
 w=root/D.name
 w.mkdir()
 for p in D.iterdir():
  if p.is_file():shutil.copy(p,w/p.name)
 def invoke(script):return subprocess.run([sys.executable,'-I','-B',str(w/script)],capture_output=True)
 for script in ('bind.py','second.py','check.py'):
  proc=invoke(script);assert proc.returncode==0,proc.stderr
 for file,a,b,entry in tests:
  p=w/file;s=p.read_text()
  if file in ('bindings.csv','matches.csv','copy.csv'):
   rows=list(csv.reader(p.open()))
   if file=='bindings.csv':rows[1][1]=rows[2][1]
   if file=='matches.csv':rows[1][rows[0].index('main')]=rows[2][rows[0].index('main')]
   if file=='copy.csv':rows[1][rows[0].index('new_only_old_values')]='1'
   with p.open('w') as f:csv.writer(f,lineterminator='\n').writerows(rows)
  else:p.write_text(s.replace(a,b,1))
  assert p.read_text()!=s
  if file in ('dev.txt','train.txt'):
   import hashlib
   lines=[]
   for l in (D/'drafts.txt').read_text().splitlines():
    cols=l.split()
    if cols[1]==file:cols[-1]=hashlib.sha256(b''.join(p.read_bytes().splitlines(True)[:int(cols[2])])).hexdigest()
    lines.append(' '.join(cols))
   (w/'drafts.txt').write_text('\n'.join(lines)+'\n')
  proc=invoke(entry)
  assert proc.returncode and b'AssertionError' in proc.stderr,(file,proc.stderr)
  p.write_text(s);shutil.copy(D/'drafts.txt',w/'drafts.txt')
  print('rejected',file,entry)
