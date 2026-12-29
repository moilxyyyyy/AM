"""Public export is built from the exact allow-list of the final verified lock."""
from pathlib import Path
import sys,shutil
from inspect_run import validate as verify,read,STEPS,digest,need,inventory,public
def export(w,d):
    verify(w,'evidence-rest')
    expected=inventory(w,'evidence-rest')
    d.mkdir()
    out=[]
    for p in sorted(list(expected)+[s+'.lock' for s in STEPS]):
        path=d/p
        path.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(w/p,path)
        out.append(digest(path)+'  '+p+'\n')
    (d/'MANIFEST.sha256').write_text(''.join(out))
    public(d,(w/'code').read_text().strip())
if __name__=='__main__':
    export(Path(sys.argv[1]),Path(sys.argv[2]))
