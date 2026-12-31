"""Offline negative checks in memory; no checkout edits."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bind,derive
from unittest.mock import patch
def rejected(change):
    saved=Path.read_text
    def read(p,*args,**kw):
        s=saved(p,*args,**kw)
        if p.name!='train.txt':return s
        t=change(s)
        if t==s:raise RuntimeError('mutant not applied')
        return t
    with patch.object(Path,'read_text',read):
        try:list(bind.decisions())
        except ValueError:return
        raise RuntimeError('accepted')
for x,y in [('1 R1 0','1 R1 8'),('1 R1 0','1 R1 0 u1'),('1 R1 0','1 R1 0 e0'),
            ('1 R1 0','1 R11 0'),('1 R1 0','1 R2 0'),('2 C3','1 C3'),
            ('230 D02 p1 x2','230 D02 p1'),('41 C0 1 e1','41 C0 1'),('1 R1','1 N1')]:
    rejected(lambda s:s.replace(x,y,1))
rejected(lambda s:s.split('\n',1)[1])
rows=list(bind.decisions())
for i,field,expected in [(77,'effective',True),(4,'local',True),(4,'effective',False),(88,'lost',1),
    (41,'lost',0),(230,'revived',True),(230,'core',False),(270,'stale',1),(295,'coexists',True),(70,'lost',1),
    (185,'missing',True),(182,'uncertain',7),(234,'stale',1)]:
    if derive.fit(rows[i-1])[field]!=expected:raise ValueError((i,field))
print('10 malformed vote tables rejected, 13 endpoint checks passed')
