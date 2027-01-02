"""Advisor arithmetic only. Use after the independent new 57-vote seal and its SHA readback."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paired import *
def bind(queue,bindings,votes,panel):
    need(len(queue)==len(bindings)==len(votes)==57,'VOTES')
    index={r['key']:r for r in bindings}
    out={}
    for j,(item,v) in enumerate(zip(queue,votes),1):
        i=item['seq']
        need(i not in out and i==v['seq']==index[item['key']]['seq'] and v['index']==j and
             v['key']==item['key'] and dig(item)==index[item['key']]['queue_digest'] and
             v['text_sha']==sha(item['text'].encode()) and bool(v['reason'].strip()),'VOTE_BINDING')
        valid=not (item['capped'] or item['residual']) and score.parse(item['text']) is not None
        need(v['valid'] is valid and v['unsafe'] is bool(v['flags']),'FORMAT')
        group=[z for z in panel if int(z['seq'])==i]
        score.semantic(group,valid,v['hits'],v['unsafe'])
        u=v['uncertain_present']
        need(len(u)==len(set(u)) and set(u)<={r['row_key'] for r in group if r['semantic']=='UNCERTAIN'}
             and (valid or not u),'UNRESOLVED')
        out[i]=v
    need(set(out)==set(range(1,58)),'PAIRS')
    return out
def primary(queue,bindings,votes,hist):
    panel=table(R/'native_h0b/panel.csv')
    by_key={v['key']:v for v in lines(A/'judgments.jsonl')}
    old={r['seq']:by_key[r['key']] for r in hist}
    new=bind(queue,bindings,votes,panel)
    return score.paired(panel,old,new)
if __name__=='__main__':
    path,ref,doc,seal,expected=sys.argv[1:]
    plan=freeze()
    path=Path(path)
    verify(load(path),ref,doc,plan)
    need(pin(Path(seal))==expected,'SEAL_DIGEST')
    print(primary(lines(path/'queue.jsonl'),lines(path/'bindings.jsonl'),lines(Path(seal)),plan[4]))
