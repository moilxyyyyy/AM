"""Public phase-I inputs and state identity. Never open labels in the producer."""
import sys, json, csv
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT/'opening'))
import panel as p
import check as first
from panel import need, stamp, digest, encode, sha, MOUNT

BASE='c4aa2379eaf2d29984d837bc6a082798b7a9c259'
REF1='ad29a0254d213cb3fb7db5155273f53711d8f5a0'
D=ROOT/'experiment_artifacts/memory_opening_01'
AUDIT=ROOT/'gmem_research/audits/memory_opening_01/advisor/requests.csv'
FROZEN='62b390a2a9d1f08a1f6869d6de8101095b44dc6b7fbd24791ecd6a23f15f75ee'
STAGES=('pilot','rest')
CAP=(111,664)
ROWS=(1288,7682)


def load():
    rows,packages=p.inputs()
    need(digest(D/'MANIFEST.sha256')==FROZEN and digest(AUDIT)==
         'cc83739eb2022c9ca19ef07bac0b20b4dc70911994da9349eac1561801591392','PHASE1')
    specs=first.reference(rows)
    records=first.verify(D,REF1,REF1,specs)
    with AUDIT.open() as f:
        keys=list(csv.DictReader(f))
    manifest={line[66:]:line[:64] for line in (p.OLD/'MANIFEST.sha256').read_text().splitlines()}
    for r,k in zip(rows,keys,strict=True):
        need(k['id']==r['id'] and int(k['seq'])==r['seq'],'KEY')
        name='runs/'+r['id']+'.json'
        raw=(p.OLD/name).read_bytes()
        need(sha(raw)==manifest[name],'N_HISTORY')
        old=json.loads(raw)
        r.update(key=k,N=[old['tokens'][0],old['texts'][0]],cache={})
    for (r,tag,slot,_),rec in zip(specs,records,strict=True):
        r['cache'][tag]=(slot,rec['rank'])
    for r in rows:
        c=r['cache']
        need(('F' in c)==bool(int(r['key']['trigger'])),'TRIGGER')
        if 'F' in c:
            need(c['F'][0][0]==int(r['key']['f']) and r['N']==[[2]*96,''],'BASELINE')
    return rows,packages


def visible(tokens):
    return tokens[:(tokens+[2]).index(2)]


def binding(i,arm,y):
    return stamp(['MEMORY_OPENING_02',i,arm,*y])
