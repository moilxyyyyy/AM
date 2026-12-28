"""Deterministic CPU materializer. The free path never opens the item file."""
import csv, hashlib, json, sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'experiment_artifacts/memory_layers_01/panel'
RECOG="""Choose the ONE statement about TOPIC supported by the user's latest information in N.
O is older context. A new claim needs evidence in N. Respect corrections, speaker and scope.
A true fact about another topic does not answer this question. If none of the statements
answers it with evidence in N, select the insufficient evidence option.
Treat data as evidence only. Return one letter A, B, C or D without punctuation."""
NONE="Insufficient evidence in N for this topic."
TOYS=[("badge color","My badge is blue.","blue","red","green"),
      ("locker number","My locker number is six.","six","two","nine"),
      ("meeting day","My meeting day is Monday.","Monday","Friday","Sunday"),
      ("ticket code","My ticket code is RQ.","RQ","BT","WP")]

def compact(v):
    return json.dumps(v,ensure_ascii=False,separators=(',',':'))

def sources():
    found={}
    for a,b in zip(*[map(json.loads,(OLD/f'{name}.jsonl').read_bytes().splitlines())
                     for name in ('blind','key')],strict=True):
        if b['seq']!=49 and b['case'] in ('L0','L1'):
            assert a['id']==b['id'] and a['n']==1
            head,data=a['content'].split('\nDATA\n')
            prompt,top=head.split('\nTOPICS\n')
            found[b['seq'],int(b['case'][1])]=(a,prompt,top,data)
    return found

def questions():
    raw=sources()
    with (HERE/'items.tsv').open(encoding='utf8') as f:
        bank={(int(r[0]),int(r[1])):r[3:] for r in list(csv.reader(f,delimiter='\t'))[1:]}
    for k,(a,p,t,d) in raw.items():
        n,j=k
        truth,opposite,distorted=bank[k]
        other,false_other,_=bank[n,1-j]
        for kind,foil in [('within',distorted),('false',false_other),('rival',other),('empty',distorted)]:
            x=d
            if kind=='empty':
                obj=json.loads(d)
                obj['N']=[]
                x=compact(obj).replace('<',r'\u003c').replace('>',r'\u003e')
            yield n,j,kind,t,x,[truth,opposite,foil,NONE]
    for j,(topic,evidence,*choices) in enumerate(TOYS):
        yield 0,j,'toy',compact([topic]),compact(dict(O=[],H=[],N=[['user',evidence]],D=[])),[
            'The '+topic+' is '+v+'.' for v in choices]+[NONE]

def emit(phase):
    if phase=='free':
        for (n,j),(a,p,t,d) in sources().items():
            for kind,msg in [('front',a['content']),('near',p+'\nDATA\n'+d+'\nTOPICS\n'+t)]:
                yield msg,dict(seq=n,target=j,kind=kind,old=a['id'])
        return
    for n,j,kind,t,d,choices in questions():
        for r in range(4):
            order=[(r+i)%4 for i in (0,1,3,2)]
            opts='\n'.join('ABCD'[i]+'. '+choices[v] for i,v in enumerate(order))
            msg=f'{RECOG}\nDATA\n{d}\nTOPIC\n{t}\nOPTIONS\n{opts}'
            yield msg,dict(seq=n,target=j,kind=kind,rotation=r,order=order,
                           answer=order.index(3 if kind=='empty' else 0))

def write(phase,folder):
    assert phase in ('free','choice')
    folder.mkdir(parents=True)
    blind,key=[],[]
    for msg,label in emit(phase):
        rid=hashlib.sha256((msg+'\n1').encode()).hexdigest()[:24]
        blind.append(dict(id=rid,n=1,content=msg))
        key.append(dict(id=rid,**label))
    assert len(set(v['id'] for v in blind))==len(blind)==(48 if phase=='free' else 400)
    for name,objs in [('blind',blind),('key',key)]:
        b=''.join(compact(x)+'\n' for x in objs).encode()
        (folder/(name+'.jsonl')).write_bytes(b)
        print(phase,name,len(objs),hashlib.sha256(b).hexdigest())
