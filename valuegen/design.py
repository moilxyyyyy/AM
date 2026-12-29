"""Frozen inputs and outcome-free, global tokenizer matching."""
import sys,itertools,hashlib,csv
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
PREV=A/'memory_evidence_localization_01'
HIST=ROOT/'gmem_research/audits/memory_evidence_localization_01/advisor'
BASE='99d1eb86fff1d24acb65f8b29212562e17652791'
OLD=[1,5,8,10,15,16,19,21,24,27,28,32,38,39,41,46,47,48,52,55]
NEW=[6,13,18,26,29,31,36,37,40,44,51,56]
SEQ=OLD+NEW
PIN={HERE/'evidence.tsv':'17d39cf1ce2f655db536e908564fc84f00f0d059b64ae549b5e327278755309f',
 B/'maps/infer.json':'e747c648cdd65e5611f0244fb76911103e0a63984feb883ca0d9110329c53bba',
 D/'assets.json':'4c167470843effc11dc583acd004b05d19b0b4e8fce3fe28ddd71c3b5b73f8f7',
 A/'memory_layers_01/proof/packages.txt':'cacd7c60053b1e9d3f3a23a6d591af98efe55421d1317d3844df23b6d24bff2e',
 PREV/'MANIFEST.sha256':'2bbbb83b20d115d7ffba2e7811dfd234373b7f074523fcd153c8ed70bba9e47d',
 HIST/'target_summary.csv':'8ba3fbf4259591a476ecdf25379be39d81d4c19e9c2b283afd1aa6c0a7a5d7e2',
 ROOT/'localization/evidence.tsv':'eca1a5f23d74a760e9c6dce21beb981828fc00feb8e183dda5601578fa4ca593'}
need(digest(PREV/'MANIFEST.sha256')==PIN[PREV/'MANIFEST.sha256'],'OLD_MANIFEST')
prior={k:h for h,k in (s.split('  ') for s in (PREV/'MANIFEST.sha256').read_text().splitlines())}
need(digest(PREV/'positions.json')==prior['positions.json'],'OLD_POS')
HISTORY=read(PREV/'positions.json')
SENT=[r['A'] for r in HISTORY]
PIN.update({PREV/k:prior[k] for k in ['positions.json','blind.jsonl','plan.json']+['runs/'+i+'.json' for i in SENT]})

def sources():
    for f,h in list(PIN.items())+[(ROOT/f,v) for f,v in audit.LOCKS.items() if 'score/gold' not in f]:
        need(digest(f)==h,'PIN '+f.name)
    x=lines(B/'infer/inputs.jsonl')
    m=read(B/'maps/infer.json')
    t=lines(B/'freeze/train.jsonl')
    groups=[m[r['request_id']]['group_key'] for r in x]
    need(len(set(groups))==len(x)==len(m)==57 and len(t)==926 and len(set(SEQ))==32 and
         not set(groups).intersection(r['group_key'] for r in t) and set(SEQ).isdisjoint(audit.SEQS),'GROUP')
    def table(f,sep):
        with f.open(encoding='utf-8-sig') as src:return list(csv.DictReader(src,delimiter=sep))
    rows=table(HERE/'evidence.tsv','\t')
    old=table(ROOT/'localization/evidence.tsv','\t')
    need([{k:v for k,v in r.items() if k!='atoms'} for r in rows[:40]]==old,'OLD_ITEMS')
    need([(int(r['seq']),int(r['target'])) for r in rows]==list(itertools.product(SEQ,[0,1])),'DESIGN')
    hist={(int(r['seq']),int(r['target'])):'empty6' if r['six_fragments']=='True' else
          'hit' if r['any_target']=='True' else 'off' for r in table(HIST/'target_summary.csv',',')}
    need([list(hist.values()).count(k) for k in ['empty6','off','hit']]==[15,7,18],'STRATA')
    bank={}
    for r in rows:
        s,j=int(r['seq']),int(r['target'])
        E=list(map(int,r['E'].split(',')))
        atoms=r['atoms'].split('|')
        need(E==sorted(set(E)) and len(E) in (1,2) and all(0<=n<len(x[s-1]['N']) and
             x[s-1]['N'][n][0]=='user' for n in E) and len(set(atoms))==3 and all(atoms),'USER')
        if j:need(max(bank[s,0]['E'])<min(E),'OVERLAP')
        bank[s,j]=dict(r,E=E,atoms=atoms,history=hist[s,j] if s in OLD else 'new')
    return x,bank

# Rewrite only the output clause. No alternatives, selectors, examples or padding in any prompt.
COMMON=PROMPT.rsplit('\n',1)[0]+'\n'
TAIL=' Do not write headings, a plan or explanations.'
def clauses(arm):
    starts=['In each slot, write','In each slot, return','For each slot, output','Return','Output']
    if arm=='B':
        bodies=['one JSON array [value,label,time_scope].','a single JSON array [value,label,time_scope].']
        rules=['Use nonempty strings for value and label and a string or null for time_scope.',
               'Both value and label must be nonempty strings. Use a string or null for time_scope.',
               'Use nonempty text strings for value and label. Use a string or null for time_scope.']
        ends=['Stop after the closing bracket.','End immediately after the closing bracket.','Stop there.','Stop.']
    else:
        bodies=['only the memory value as plain text.','just the memory value in plain text.',
                'the memory value alone as plain text.','only the plain text of the memory value.']
        rules=['Do not include a label, time_scope, JSON, brackets or surrounding quotes.',
               'Do not add a label or time_scope. Do not wrap the text in quotes, brackets or JSON.',
               'Do not include a label or a time_scope field. Do not use JSON, brackets or surrounding quotation marks.',
               'Omit the label and time_scope fields. Do not put the value inside a JSON array or enclose it in quotation marks.']
        ends=['Stop after the value.','End immediately after the value.','Stop there.','Stop.']
    return [' '.join(x) for x in itertools.product(starts,bodies,rules,ends)]
OPTIONS={q:clauses(q) for q in 'BV'}

def head(q,choice):
    if q=='A':return PROMPT
    return COMMON+OPTIONS[q][choice['BV'.index(q)]]+TAIL

def job(msg):
    return dict(id=hashlib.sha256((msg+'\n1').encode()).hexdigest()[:24],n=1,content=msg)

def panel(choice=(0,0)):
    need(len(choice)==2 and all(type(n)==int and 0<=n<len(OPTIONS[q]) for n,q in zip(choice,'BV')),'CHOICE')
    x,bank=sources()
    prior_jobs={r['id']:r for r in lines(PREV/'blind.jsonl')}
    jobs=[];keys=[]
    for s,j,k in itertools.product(SEQ,[0,1],['front','near']):
        r=bank[s,j]
        obj=dict(O=x[s-1]['O'],H=[],N=x[s-1]['N'],D=[])
        data='DATA\n'+compact(obj).replace('<',r'\u003c').replace('>',r'\u003e')
        topic='TOPICS\n'+compact([r['topic']])
        tail='\n'+'\n'.join([topic,data] if k=='front' else [data,topic])
        item={a:job(head(a,choice)+tail) for a in 'ABV'}
        key=dict(seq=s,target=j,kind=k,E=r['E'],category=r['class'],history=r['history'],
                 **{a:b['id'] for a,b in item.items()})
        if s in OLD:
            h=HISTORY[len(keys)]
            need(all(h[f]==key[f] for f in ('seq','target','kind','A','E')) and
                 item['A']==prior_jobs[key['A']],'DRIFT_INPUT')
        keys.append(key)
        jobs.extend(sorted(item.values(),key=lambda v:stamp(['value-order-2701',v['id']])))
    need(len(keys)==128 and len(jobs)==len({z['id'] for z in jobs})==384,'IDS')
    return jobs,keys

def choose(tok):
    # First old front cell only. Prefer exact A length, then nearest, then frozen order.
    a=next(z for z in lines(PREV/'blind.jsonl') if z['id']==SENT[0])
    suffix=a['content'][len(PROMPT):]
    base=len(canvas(tok,a,False)['prefix'])
    lengths={}
    for q in 'BV':
        first=lengths[q]={}
        for i,clause in enumerate(OPTIONS[q]):
            n=len(canvas(tok,job(COMMON+clause+TAIL+suffix),False)['prefix'])
            first.setdefault(n,i)
            if n==base:break
        # If the other arm misses base, complete the first arm below.
    if all(base in d for d in lengths.values()):return [lengths[q][base] for q in 'BV']
    for q in 'BV':
        if base not in lengths[q]:continue
        for i,clause in enumerate(OPTIONS[q]):
            n=len(canvas(tok,job(COMMON+clause+TAIL+suffix),False)['prefix'])
            lengths[q].setdefault(n,i)
    common=set(lengths['B'])&set(lengths['V'])
    need(common,'NO_LENGTH_MATCH')
    n=min(common,key=lambda n:(abs(n-base),n))
    return [lengths[q][n] for q in 'BV']

def make_plan(tok,jobs):
    return dict(arm='TRI',eos=2,special=[0,1,2,6],rows=[canvas(tok,b,False) for b in jobs])

def positions(jobs,keys,plan,choice,tok=None):
    blind={z['id']:z for z in jobs}
    audit.validate_plan(plan,'TRI',{i:(r,) for i,r in blind.items()},tok)
    need(plan['special']==[0,1,2,6],'SPECIAL')
    idx={c['id']:c for c in plan['rows']}
    hist={r['id']:r for r in read(PREV/'plan.json')['rows']}
    need(all(idx[i]==hist[i] for i in SENT),'HIST_PLAN')
    result=[];pattern=None
    for k in keys:
        a,b,v=[idx[k[q]] for q in 'ABV']
        bi,vi=b['prefix'],v['prefix']
        need(a['headers']==b['headers']==v['headers'] and len(bi)==len(vi),'LENGTH_MATCH')
        delta=[i for i,(x,y) in enumerate(zip(bi,vi)) if x!=y]
        need(delta,'EMPTY_EDIT')
        signature=[(i,bi[i],vi[i]) for i in delta]
        pattern=pattern or signature
        need(pattern==signature,'EDIT_PATTERN')
        if tok is not None:
            for arm,ids in [('B',bi),('V',vi)]:
                text=blind[k[arm]]['content']
                rendered=tok.apply_chat_template([dict(role='user',content=text)],tokenize=False,
                                                 add_generation_prompt=True,enable_thinking=False)
                need(rendered.count(text)==1,'RENDER_ONCE')
                offset=rendered.index(text)
                enc=tok(rendered,add_special_tokens=False,return_offsets_mapping=True)
                need(enc['input_ids']+tok.encode('COUNT\n1',add_special_tokens=False)==ids,'OFFSETS')
                lo=offset+len(COMMON)
                hi=offset+len(head(arm,choice))-len(TAIL)
                need(all(lo<=enc['offset_mapping'][i][0]<enc['offset_mapping'][i][1]<=hi for i in delta),'OUTSIDE_EDIT')
        result.append(dict(**k,base_len=len(a['prefix']),matched_len=len(bi),changed=delta,
                           protected=stamp(bi[:delta[0]]+bi[delta[-1]+1:])))
    return result
