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
    grid={4:(0,[1]),7:(1,[2]),12:(1,[5]),14:(0,[0]),20:(0,[1]),23:(0,[0]),
          25:(1,[0]),33:(1,[0]),35:(1,[0]),42:(0,[0]),45:(1,[1,3]),50:(1,[0])}
    controls=json.loads(Path(__file__).with_name('controls.json').read_text())
    panel=src/'choice/panel'
    pairs=list(zip(lines(panel/'blind.jsonl'),lines(panel/'key.jsonl'),strict=True))
    def parts(b):
        start,t=b['content'].split('\nDATA\n')
        data,end=t.split('\nTOPIC\n')
        return start,json.loads(data),end
    for b,k in pairs:
        if k['kind']=='toy':
            yield b
    for b,k in pairs:
        if k['kind']!='within':continue
        i=k['seq']
        j,drop=grid[i]
        if j!=k['target']:continue
        start,d,end=parts(b)
        alternative,turns=controls[str(i)]
        neutral=[[actor,t] for (actor,_),t in zip(d['N'],turns,strict=True)]
        kept=d['O']
        cut=[x for l,x in enumerate(kept) if l not in drop]
        opts=end.splitlines()
        slot=k['order'].index(1)+2
        opts[slot]=opts[slot][:3]+alternative
        for evidence,old,suffix in [(d['N'],cut,end),([],cut,end),(neutral,kept,end),
                                    (neutral,cut,end),([],cut,'\n'.join(opts))]:
            obj=compact(dict(d,O=old,N=evidence)).replace('<',r'\u003c').replace('>',r'\u003e')
            text=start+'\nDATA\n'+obj+'\nTOPIC\n'+suffix
            yield dict(id=hashlib.sha256((text+'\n1').encode()).hexdigest()[:24],n=1,content=text)
def build(w,task):
    d=w/task
    d.mkdir()
    (d/'input.jsonl').write_text(''.join(compact(x)+'\n' for x in gen(task)))
