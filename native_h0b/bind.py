"""Validate frozen inputs, join by identity, never infer semantic decisions from text."""
import csv, hashlib, json, re
from pathlib import Path
D=Path(__file__).resolve().parent
R=D.parent
def check(b,k):
    if not b: raise ValueError(k)
def h(b):return hashlib.sha256(b).hexdigest()
def read(p,digest):
    b=(R/p).read_bytes()
    check(h(b)==digest,p)
    return b.decode()
def data():
    index=json.loads(read('native_h0/inputs.json','df14a35362db0ad72261ff08adac2ce4e5f164111b7d160da9c99c622967593b'))
    src={k:read(*v) for k,v in index.items()}
    def lines(k):return list(map(json.loads,src[k].splitlines()))
    table=list(csv.DictReader(read('native_h0/actions.tsv','419a462bb6a8c136db97d609fda09830ca932d8181c12fe743018fffdcd21ad7').splitlines(),delimiter='\t'))
    docs=list(map(json.loads,read('experiment_artifacts/native_h0/lengths.jsonl','152c3ebba2e58580816a7cd3d929ec4e43c717094798101604043b4a7ded425e').splitlines()))
    dev=lines('dev')
    ids=[json.loads(src['maps'])[r['request_id']]['uid'] for r in dev]
    fit=[r['uid'] for r in lines('fit')]
    check(len(set(ids+fit))==366 and len(fit)==309 and len(ids)==57,'ids')
    check([(r['uid'],r['part']) for r in docs]==[(i,'fit') for i in fit]+[(i,'dev') for i in ids],'parts')
    gold={x['request_id']:x for x in lines('gold')}
    q={x['row_key']:x for x in lines('queue')}
    idx=json.loads(src['idx'])['rows']
    votes=json.loads(src['ledger'])['accepted']
    keys=set()
    for x in table:
        k=x['row_key']
        i=int(x['seq'])-1
        v=dev[i]
        mode,j=x['action'].split(':')
        j=int(j)
        check(k not in keys and idx[k]['uid']==ids[i] and idx[k]['action_id']==q[k]['action_id']==x['action'] and x['v2']==votes[k],'key')
        if mode!='ADD':check(mode==('REMOVE' if j in v['plan']['drop'] else 'KEEP'),'old')
        check(q[k]['item']==(gold[v['request_id']]['G'] if mode=='ADD' else v['O'])[j],'item')
        keys.add(k)
    check(len(keys)==266 and keys==set(q)==set(idx)==set(votes),'pool')
    todo=[x for x in table if x['v2']!='YES' or x['flag']=='CHECK']
    todo.sort(key=lambda x:h(('INTACT:'+x['seq']).encode()))
    check(len(todo)==73 and len({x['seq'] for x in todo})==40,'subset')
    return table,todo,dev,docs[:309]
def validate(labels,todo,dev):
    check(len(labels)==len(todo),'coverage')
    for x,y in zip(labels,todo):
        check(all(x[k]==y[k] for k in ('seq','action','row_key')),'identity')
        mode=x['action'].split(':')[0]
        check(x['vote'] in list({'ADD':'APXUM','REMOVE':'AKU','KEEP':'ADU'}[mode]),'vote')
        check(len(x['reason'])>=8,'reason')
        for term in x['evidence'].split('/'):
            check(re.fullmatch('[HN][0-9]+(,[0-9]+)*',term),'evidence')
            for j in term[1:].split(','):
                v=dev[int(x['seq'])-1][term[0]]
                check(int(j)<len(v) and v[int(j)][1].strip(),'turn')
def sealed():
    table,todo,dev,fit=data()
    for ln in (D/'SEAL.sha256').read_text().splitlines():
        digest,p=ln.split('  ')
        check(h((D/p).read_bytes())==digest,p)
    labels=list(csv.DictReader((D/'judgments.tsv').read_text().splitlines(),delimiter='\t'))
    validate(labels,todo,dev)
    return table,labels,fit
if __name__=='__main__':
    print('BIND_OK',*[len(x) for x in sealed()])
