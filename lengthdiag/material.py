import json,hashlib
from pathlib import Path
root=Path(__file__).resolve().parents[1]
src=root/'experiment_artifacts/memory_topic_recognition_01'
def lines(p):
    return list(map(json.loads,p.read_bytes().splitlines()))
def compact(o):
    return json.dumps(o,ensure_ascii=False,separators=(',',':'))
def gen(task):
    if task=='length':
        yield from lines(src/'free/panel/blind.jsonl')
        return
    # target, old indices, source of neutral N, count from turn zero
    grid={4:(0,[1],25,3),7:(1,[2],33,5),12:(1,[5],42,-1),14:(0,[0],25,8),
          20:(0,[1],33,5),23:(0,[0],25,3),25:(1,[0],33,4),33:(1,[0],25,8),
          35:(1,[0],35,3),42:(0,[0],12,-1),45:(1,[1,3],45,9),50:(1,[0],50,5)}
    source=lines(root/'experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl')
    panel=src/'choice/panel'
    pairs=list(zip(lines(panel/'blind.jsonl'),lines(panel/'key.jsonl'),strict=True))
    def parts(b):
        start,t=b['content'].split('\nDATA\n')
        data,end=t.split('\nTOPIC\n')
        return start,json.loads(data),end
    local={k['seq']:parts(b)[1]['N'] for b,k in pairs if k['kind']=='within'}
    for b,k in pairs:
        if k['kind']=='toy':
            yield b
    for b,k in pairs:
        if k['kind']!='within':continue
        i=k['seq']
        j,drop,donor,m=grid[i]
        if j!=k['target']:continue
        start,d,end=parts(b)
        neutral=local[donor] if m<0 else source[donor-1]['N'][:m]
        for evidence in (d['N'],[],neutral):
            for old in (d['O'],[x for l,x in enumerate(d['O']) if l not in drop]):
                obj=compact(dict(d,O=old,N=evidence)).replace('<',r'\u003c').replace('>',r'\u003e')
                text=start+'\nDATA\n'+obj+'\nTOPIC\n'+end
                yield dict(id=hashlib.sha256((text+'\n1').encode()).hexdigest()[:24],n=1,content=text)
def build(w,task):
    d=w/task
    d.mkdir()
    (d/'input.jsonl').write_text(''.join(compact(x)+'\n' for x in gen(task)))
