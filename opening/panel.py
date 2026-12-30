"""Fixed public inputs. One-based rounds, zero-based slot coordinates."""
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = 'de68dd70fb038bdaff7189141a04ec22f507ccd1'
OLD = ROOT / 'experiment_artifacts/memory_value_generation_01'
KEY = ROOT / 'gmem_research/audits/memory_value_generation_01/advisor/rounds.csv'
ASSETS = ROOT / 'experiment_artifacts/memory_boundary_01/assets.json'
MOUNT = 'da4ac33c402382b8cfcf77fcbfc82e05a2857581657b5f69d968139827a03510'
WIDTH = 155136
BAN = {0, 1, 5, 6}
SOURCE = [6, 13, 18, 26, 29, 31, 36, 37, 40, 44, 51, 56]
COUNTS = [4, 3, 4, 3, 2, 4, 1, 0, 0, 1, 4, 1]
STAGES = ('root', 'pilot', 'rest')
TAGS = ('D', 'F', 'FD', 'L', 'near', 'far')
NATURAL = {'X': 40, 'D': 41, 'L': 52, 'near': 51}


def need(ok, why):
    if not ok:
        raise ValueError(why)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def encode(v):
    return json.dumps(v, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()


def stamp(v):
    return sha(encode(v))


def inputs():
    m = OLD/'MANIFEST.sha256'
    need(digest(m) == '89680120bbeb3e80a85390a4f5250ca0f179f1f59d54f3c13b57dbcdb4555e52', 'MANIFEST_OLD')
    need(digest(KEY) == '48079effd4833d5e0e3458ba251093e91acb388a0fd1a4967ad65d35fdbf1b60', 'KEY')
    hashes = {line[66:]: line[:64] for line in m.read_text().splitlines()}

    def frozen(name):
        b = (OLD/name).read_bytes()
        need(sha(b) == hashes[name], 'OLD '+name)
        return b

    ctx = json.loads(frozen('context.json'))
    need(digest(ASSETS) == ctx['assets'], 'ASSETS')
    plan = json.loads(frozen('plan.json'))['rows']
    blind = [json.loads(x) for x in frozen('blind.jsonl').splitlines()]
    pairs = {c['id']: (c, b) for c, b in zip(plan, blind, strict=True)}
    with KEY.open(encoding='utf-8-sig', newline='') as f:
        keys = [r for r in csv.DictReader(f) if r['panel']=='new' and r['arm']=='V']
    need(len(pairs)==384 and len({k['id'] for k in keys})==len(keys)==48, 'IDS')
    out = []
    for j, k in enumerate(keys):
        i = k['id']
        c, b = pairs[i]
        need((int(k['seq']), int(k['target']), k['kind']) ==
             (SOURCE[j//4], j//2%2, ('front','near')[j%2]), 'ORDER')
        need(i == b['id'] == sha((b['content']+'\n1').encode())[:24] and b['n']==1, 'BLIND')
        r = json.loads(frozen('runs/'+i+'.json'))
        prefix = c['prefix'] + c['headers'][0]
        off = len(prefix)
        need(r['id']==i and r['mount']==MOUNT and r['arm']=='TRI' and r['canvas']==stamp(c)
             and r['spans']==[[off, off+95]] and 5 not in prefix, 'CANVAS')
        out.append(dict(id=i, seq=int(k['seq']), plan=c, blind=b, prefix=prefix,
                        trace=r['trace'][:52], picks=[int(k['p0_'+str(t)]) for t in (38,39,40)]))
    return out, ctx['packages']


def build(r):
    """Restore only actual writes. Never use final tokens as a canvas."""
    off = len(r['prefix'])
    slot = [5]*96
    tops = []
    for t, s in enumerate(r['trace'][:40], 1):
        rank = s['rank']
        need(s['t']==t and sorted(q-off for q,_,_ in rank)==[q for q,v in enumerate(slot) if v==5]
             and s['commits']==[z[:2] for z in rank[:(2 if t<=32 else 1)]], 'TRACE')
        if t>=38:
            tops.append(next((v for q,v,_ in rank if q==off), None))
        if t==40:
            break
        for q,v in s['commits']:
            slot[q-off]=v
    need(stamp(r['prefix']+slot)==s['x_sha256'], 'X')
    states = {'X': slot}
    f = tops[-1]
    if f is not None and len(set(tops))==1 and f not in (2,7257) and s['commits'][0][1]==2:
        need(tops==r['picks'] and s['commits']==[[off+24,2]] and
             slot==[5]*25+[2]*71 and f not in BAN, 'ELIGIBLE')
        late = slot.copy()
        for n,step in enumerate(r['trace'][39:51]):
            need(step['commits']==[[off+24-n,2]], 'ADVANCE')
            late[24-n]=2
        for tag, edits in [('D',{24:2}),('F',{0:f}),('FD',{0:f,24:2}),
                           ('L',{}),('near',{13:5}),('far',{24:5})]:
            y = (late if tag in ('L','near','far') else slot).copy()
            for q,v in edits.items():
                y[q]=v
            states[tag]=y
    return states


def jobs(rows):
    todo = [(r,build(r)) for r in rows]
    triggers = [(r,s) for r,s in todo if 'F' in s]
    need([sum(r['seq']==k for r,_ in triggers) for k in SOURCE]==COUNTS, 'STRATA')
    stages = [[(r,'X',s['X']) for r,s in todo]]
    for part in (triggers[:4],triggers[4:]):
        stages.append([(r,tag,s[tag]) for r,s in part for tag in TAGS])
    need(list(map(len,stages))==[48,24,138], 'BUDGET')
    return stages


if __name__=='__main__':
    batches=jobs(inputs()[0])
    print([(len(b),sum(s.count(5) for _,_,s in b)) for b in batches])
    print(stamp([[r['id'],t,stamp(r['prefix']+s)] for b in batches for r,t,s in b]))
