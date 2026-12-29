"""Public inputs only. Use the same DATA in every arm except for the row metadata."""
import csv,sys,json,hashlib,itertools
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT/'basediag'))
import audit
from audit import read,lines,digest,need,stamp
from prepare import PROMPT,compact
from run_local import canvas
A=ROOT/'experiment_artifacts'
D=A/'memory_boundary_01'
B=A/'ab_maskfix_b13'
PREV=A/'memory_competition_01'
BASE='fe49278f2743925058734e397ae5872beecc7f44'
SEQ=[1,5,8,10,15,16,19,21,24,27,28,32,38,39,41,46,47,48,52,55]
SENT=['976476b9310a1024382f806f','2d45726954524cfe033d69cd']
PIN={HERE/'evidence.tsv':'eca1a5f23d74a760e9c6dce21beb981828fc00feb8e183dda5601578fa4ca593',
 B/'maps/infer.json':'e747c648cdd65e5611f0244fb76911103e0a63984feb883ca0d9110329c53bba',
 D/'assets.json':'4c167470843effc11dc583acd004b05d19b0b4e8fce3fe28ddd71c3b5b73f8f7',
 A/'memory_layers_01/proof/packages.txt':'cacd7c60053b1e9d3f3a23a6d591af98efe55421d1317d3844df23b6d24bff2e',
 PREV/'plan.json':'65edfd0581748ec591a0c12527dd4bc8fd21803e68d6982f24333f290b135074',
 PREV/'blind.jsonl':'ca1435ff619e491c14767a14b350f43a7f8ea6f5124f185e5869c8d5da47d70b',
 PREV/'runs'/(SENT[0]+'.json'):'ad2599bf639019b5c74b03015247563f79d3de7f433a028d865f152e44fbd411',
 PREV/'runs'/(SENT[1]+'.json'):'fb4c7bca74a1550385723f9ef95c74a1f2689b4b2c07a7ae0a8520a7b9d30192'}
NOTE='Each N row is [row_index,mark,role,text]. Indices start at 0. A 1 marks a user row to consult for this topic. A 0 gives no hint and does not rule out evidence. Read the whole dialogue. Do not output indices or marks.'
def sources():
    for f,h in list(PIN.items())+[(ROOT/f,v) for f,v in audit.LOCKS.items() if 'score/gold' not in f]:
        need(digest(f)==h,'PIN '+f.name)
    x=lines(B/'infer/inputs.jsonl')
    m=read(B/'maps/infer.json')
    t=lines(B/'freeze/train.jsonl')
    groups=[m[r['request_id']]['group_key'] for r in x]
    need(len(set(groups))==len(x)==len(m)==57 and len(t)==926 and
         not set(groups).intersection(r['group_key'] for r in t) and set(SEQ).isdisjoint(audit.SEQS),'GROUP')
    with (HERE/'evidence.tsv').open(encoding='utf8') as f:
        rows=list(csv.DictReader(f,delimiter='\t'))
    need([(int(r['seq']),int(r['target'])) for r in rows]==list(itertools.product(SEQ,[0,1])),'DESIGN')
    bank={}
    for r in rows:
        s,j=int(r['seq']),int(r['target'])
        E=list(map(int,r['E'].split(',')))
        need(E==sorted(set(E)) and len(E) in (1,2) and all(0<=n<len(x[s-1]['N']) and
             x[s-1]['N'][n][0]=='user' for n in E) and bool(r['required']),'USER')
        if j:need(set(E).isdisjoint(bank[s,0]['E']),'OVERLAP')
        bank[s,j]=dict(r,E=E)
    return x,bank

def prompt(x,topic,E,position,arm):
    n=x['N'] if arm=='A' else [[q,int(arm=='L' and q in E),*r] for q,r in enumerate(x['N'])]
    obj=dict(O=x['O'],H=[],N=n,D=[])
    data='DATA\n'+compact(obj).replace('<',r'\u003c').replace('>',r'\u003e')
    top='TOPICS\n'+compact([topic])
    head=PROMPT+('' if arm=='A' else '\n'+NOTE)
    msg='\n'.join([head,top,data] if position=='front' else [head,data,top])
    return dict(id=hashlib.sha256((msg+'\n1').encode()).hexdigest()[:24],n=1,content=msg)

def panel():
    x,bank=sources()
    prior={r['id']:r for r in lines(PREV/'blind.jsonl')}
    jobs=[prior[i] for i in SENT]
    keys=[]
    for s,j,k in itertools.product(SEQ,[0,1],['front','near']):
        row=bank[s,j]
        item={a:prompt(x[s-1],row['topic'],row['E'],k,a) for a in 'ACL'}
        key=dict(seq=s,target=j,kind=k,E=row['E'],category=row['class'],**{a:b['id'] for a,b in item.items()})
        keys.append(key)
        jobs.extend(sorted(item.values(),key=lambda v:stamp(['order-2701',v['id']])))
    need(len(keys)==80 and len(jobs)==len({z['id'] for z in jobs})==242,'IDS')
    return jobs,keys

def make_plan(tok,jobs):
    return dict(arm='TRI',eos=2,special=[0,1,2,6],rows=[canvas(tok,b,False) for b in jobs])

def positions(jobs,keys,plan,tok=None):
    blind={z['id']:z for z in jobs}
    audit.validate_plan(plan,'TRI',{i:(r,) for i,r in blind.items()},tok)
    need(plan['special']==[0,1,2,6],'SPECIAL')
    idx={c['id']:c for c in plan['rows']}
    hist={r['id']:r for r in read(PREV/'plan.json')['rows']}
    need(all(idx[i]==hist[i] for i in SENT),'HIST_PLAN')
    result=[]; token_pair=None
    for key in keys:
        a,c,l=[idx[key[q]] for q in 'ACL']
        b,u=[blind[key[q]]['content'] for q in 'CL']
        ci,li=c['prefix'],l['prefix']
        need(a['headers']==c['headers']==l['headers'] and len(ci)==len(li),'LENGTH_MATCH')
        diff=[i for i,(v,w) in enumerate(zip(ci,li)) if v!=w]
        need(len(diff)==len(key['E']),'MARK_COUNT')
        for i in diff:
            token_pair=token_pair or (ci[i],li[i])
            need(token_pair==(ci[i],li[i]),'MARK_VALUE')
        # Confirm the only changed tokens encode exactly the specified digit in each user row.
        chars=[i for i,(v,w) in enumerate(zip(b,u,strict=True)) if v!=w]
        need(len(chars)==len(diff) and all(b[i]=='0' and u[i]=='1' for i in chars),'DIGITS')
        if tok is not None:
            for text,ids in [(b,ci),(u,li)]:
                rendered=tok.apply_chat_template([dict(role='user',content=text)],tokenize=False,
                                                 add_generation_prompt=True,enable_thinking=False)
                need(rendered.count(text)==1,'RENDER_ONCE')
                offset=rendered.index(text)
                enc=tok(rendered,add_special_tokens=False,return_offsets_mapping=True)
                need(enc['input_ids']+tok.encode('COUNT\n1',add_special_tokens=False)==ids,'OFFSETS')
                need(all(tuple(enc['offset_mapping'][q])==(offset+i,offset+i+1)
                         for i,q in zip(chars,diff)),'OUTSIDE_EDIT')
        result.append(dict(**key,base_len=len(a['prefix']),matched_len=len(ci),changed=diff,
                           chars=chars,values=list(token_pair),protected=stamp([t for q,t in enumerate(ci) if q not in diff])))
    return result
