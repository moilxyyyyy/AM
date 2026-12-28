"""Independent public review. Run with python -I -B. Never certify the historical run."""
import argparse, contextlib, hashlib, io, json, sys, tempfile, warnings, zipfile
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from itertools import permutations
from collections import Counter
import re, unicodedata

PIN='4f5af8ae964905c72ce7daf943af6f24b02515ec9c7b0ee9bf601a519c76cac4'
MAN='delivery/manifest.sha256'
def sha(x): return hashlib.sha256(x).hexdigest()
def need(test, why):
    if not test: raise ValueError(why)
def unique(pairs):
    d=dict(pairs)
    need(len(d)==len(pairs),'duplicate key')
    return d
def load(b): return json.loads(b,object_pairs_hook=unique)
def lines(b): return [load(x) for x in b.splitlines()]
def inspect(z, trusted):
    with zipfile.ZipFile(z) as f:
        names=f.namelist()
        need(len(set(names))==len(names),'duplicate member')
        need(set(names)==set(trusted)|{MAN},'member set')
        for name in names:
            need(not name.startswith('/') and '..' not in name.split('/') and '\\' not in name,'path')
            need(sha(f.read(name))==trusted[name],'content '+name)
def manifest(z):
    need(sha(z.read_bytes())==PIN,'untrusted code archive')
    with zipfile.ZipFile(z) as f:
        raw=f.read(MAN)
        d=unique([(s[66:],s[:64]) for s in raw.decode().splitlines()])
        need(len(d)==47 and MAN not in d,'manifest')
        d[MAN]=sha(raw)
    inspect(z,d)
    return d

def challenges(z, root, trusted):
    with zipfile.ZipFile(z) as f: f.extractall(root)
    sys.path.insert(0,str(root/'src'))
    import challenge_runtime as target
    # Use the identical post-argparse dispatch as driver, no training imports.
    def run(command):
        with contextlib.redirect_stdout(io.StringIO()):
            return target.dispatch_extra(SimpleNamespace(command=command,root=root,work=root))
    e=root/'evidence'
    idx=e/'tests/case_index.json'
    dec=e/'decision.json'
    index=load(idx.read_bytes())
    trials={}
    need(run('certify')==0,'baseline did not certify')
    def trial(label,file,edit):
        before=file.read_bytes()
        obj=load(before)
        edit(obj)
        file.write_text(json.dumps(obj))
        try:
            need(load(file.read_bytes())!=load(before),label)
            trials[label]=run('certify')
        finally: file.write_bytes(before)
    trial('missing_M17_control',idx,lambda x:x.pop('M17'))
    trial('negative_time_control',idx,lambda x:x['H07'].update(elapsed=-1))
    trial('wrong_rule',idx,lambda x:x['M17'].update(rule=x['M43']['rule']))
    trial('failed_disabled',idx,lambda x:x['DISABLED_E'].update(judge='FAIL'))
    trial('failed_J',idx,lambda x:x['J04'].update(judge='FAIL'))
    trial('failed_K',idx,lambda x:x['K03'].update(judge='FAIL'))
    trial('route_flip',dec,lambda x:x.update(recomputed_candidate='INCONCLUSIVE_STOP'))
    trial('score_flip',dec,lambda x:x['recomputed_metrics'].update(dL=0.1))
    trial('fake_receipts',idx,lambda x:x.update({k:dict(judge='PASS',stdout='absent.log') for k in x}))
    before=idx.read_bytes()
    idx.write_bytes(b'{"H07":null,'+before[1:])
    trials['duplicate_H07']=run('certify')
    idx.write_bytes(before)
    hide=[e/'baseline',e/'tests/diffs',e/'tests/disabled.json',e/'tests/mutation.jsonl']
    for i,path in enumerate(hide): path.rename(root/str(i))
    trials['no_baseline_or_diffs_or_disabled_or_mutations']=run('certify')
    for i,path in enumerate(hide): (root/str(i)).rename(path)
    need(trials['missing_M17_control']==trials['negative_time_control']==10,'controls')
    need(set(trials.values())<={0,10},'unexpected exit')
    def rows(rel): return lines((e/rel).read_bytes())
    b=rows('baseline/findings.jsonl')
    findings={}
    for cid,key,val in [('M17','step',6),('M43','observed',19)]:
        spec=load((root/'spec/required_cases.json').read_bytes())['cases'][cid]
        m=rows('tests/diffs/'+cid+'.findings.jsonl')
        def grade(v):
            return target.judge_case(cid,spec,dict(findings=b,returncode=10),dict(findings=v,returncode=10))['judge']
        changes=[r for r in m if r['rule_id']==spec['rule'] and r not in b]
        need(changes and grade(m)=='PASS' and grade(b)=='FAIL',cid)
        for r in changes:
            need(r[key]==(5 if cid=='M17' else 21),cid)
            r[key]=val
        findings[cid]={'changed_field':key,'substitute':val,'judge':grade(m)}
    attack=rows('tests/diffs/M48.findings.jsonl')
    reduced=[next(x for x in attack if x['rule_id']==rule) for rule in ('EMPTY_EVIDENCE','ROUTE_PRIORITY')]
    findings['M48']={'retained':len(reduced),'original':len(attack),
                     'judge':target.judge_case('M48',{'rule':'EMPTY_EVIDENCE'},dict(findings=b,returncode=10),
                                               dict(findings=reduced,returncode=10))['judge']}
    out=root/'delivery'/z.name
    target.JROOT=root
    packages={}
    with zipfile.ZipFile(z) as f:
        for op in ('intact','delete','duplicate','replace'):
            with warnings.catch_warnings(), zipfile.ZipFile(out,'w') as w:
                warnings.simplefilter('ignore',UserWarning)
                for n in f.namelist():
                    data=f.read(n)
                    if n=='evidence/decision.json':
                        if op=='delete': continue
                        if op=='duplicate': w.writestr(n,data)
                        if op=='replace': data=data.replace(b'STOP_LEXICAL_REGRESSION',b'INCONCLUSIVE_STOP')
                    w.writestr(n,data)
            out.with_suffix('.zip.sha256').write_text(sha(out.read_bytes())+'  '+out.name+'\n')
            rc=run('verify-package')
            try: inspect(out,trusted)
            except ValueError as exc: independent=str(exc)
            else: independent='intact'
            need((independent=='intact')==(op=='intact') and rc in (0,10),op)
            packages[op]=dict(original_exit=rc,independent=independent)
    return dict(certify_exit=trials,judge_case=findings,verify_package=packages,
                indexed=len(index),absolute_stdout=sum(Path(x['stdout']).is_absolute() for x in index.values()),
                empty_stderr=sum(not x.get('stderr') for x in index.values()),
                zero_elapsed=sum(x.get('elapsed')==0 for x in index.values()))

def norm(s): return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())
def extract(s,arm,relax):
    if relax: s=s.lstrip()
    if relax or arm=='TRI':
        if s.startswith('["'):
            try: s=json.JSONDecoder().raw_decode(s,1)[0]
            except ValueError: s=s[2:].split('"',1)[0] if relax else ''
        elif not relax: return ''
    elif (not s.strip() or s.strip()[0] in '[{"`' or '\r' in s or '\n' in s
          or re.match(r'^(?:slot\s*\d+\b|plan\s*[:=]|value\s*[:=])',s.strip(),re.I)): return ''
    s=norm(s)
    return s if any(map(str.isalnum,s)) and s not in ('user','user is','user has') else ''
def native(t):
    try: v=json.loads(t)
    except ValueError: return False
    return (type(v)==list and len(v)==3 and all(type(x)==str and x.strip() for x in v[:2])
            and (v[2] is None or type(v[2])==str))
def words(s): return Counter(re.findall(r'[^\W_]+',norm(s)))
def pair(a,b):
    u,v=words(a),words(b)
    return 2*(u&v).total()/max(1,u.total()+v.total())
def recompute(data,gold,root):
    refs=lines(gold.read_bytes())
    gs=unique([(r['request_id'],r) for r in refs])
    need(len(gs)==57,'gold')
    out={}
    arms={}
    for arm in ['TRI','VAL']:
        orig=lines(data[arm].read_bytes())
        prior=lines((root/f'evidence/baseline/sources_{arm}.jsonl').read_bytes())
        need(len(orig)==len(prior)==57 and {r['request_id'] for r in orig}==set(gs),'panel')
        rows=[]
        for i,(r,p) in enumerate(zip(orig,prior),1):
            rid=r['request_id']
            need(rid==p['request_id']==refs[i-1]['request_id'] and r['seq']==p['seq']==i,'join')
            g=gs[rid]
            n=g['plan']['n']
            texts=r['texts']
            need(n==len(texts)==len(g['G'])==len(r['cuts']) and r['cuts']==p['cuts'],'slots')
            need(sha(json.dumps(texts,ensure_ascii=False,separators=(',',':')).encode())==p['text_sha256'],'texts')
            keep={norm(x[0]) for j,x in enumerate(g['O']) if j not in g['plan']['drop']}
            ends=[type(c)==int and 0<=c<96 for c in r['cuts']]
            x={}
            for variant in ('','_end','_relax'):
                v=[extract(t,arm,variant=='_relax') if variant!='_end' or ends[j] else '' for j,t in enumerate(texts)]
                c=['' if y in keep or y in v[:j] else y for j,y in enumerate(v)]
                scores=[(sum(pair(c[j],g['G'][k][0]) for j,k in enumerate(order))/n,order)
                        for order in permutations(range(n))]
                score,order=max(scores,key=lambda z:z[0])
                x['L'+variant]=score
                need(list(order)==p['perm'+variant],'assignment')
                if not variant:
                    readable=[y for y in v if y]
                    u=sum(map(bool,c))
                    complete=int(u==n)
                    s=int(all(ends) and all(v) and (arm=='VAL' or all(map(native,texts))))
                    x.update(C=complete,R=len(readable),U=u,Z=int(not readable),DUP=int(len(set(readable))!=len(readable)),S_native=s,Q=s*complete)
                    need(v==p['values'] and c==p['clean'],'extraction')
            need(all(abs(p[k]-v)<1e-12 for k,v in x.items()),'source mismatch')
            rows.append(x)
        need(sum(len(r['texts']) for r in orig)==119,'arm slots')
        arms[arm]=np.array([x['L'] for x in rows])
        for k in rows[0]:
            a=[x[k] for x in rows]
            out[('S' if k=='S_native' else k)+'_'+arm]=sum(a)/57 if k.startswith('L') else sum(a)
    idx=np.random.default_rng(2701).integers(0,57,size=(10000,57),dtype=np.int64)
    need(sha(idx.astype('<i8').tobytes())=='c091e077387b6efa103ce3e5dc1d31bb2769e8837cdfd4286519839bbef4fcb9','bootstrap')
    diff=arms['VAL']-arms['TRI']
    out['lo'],out['hi']=np.quantile(diff[idx].mean(axis=1),[.025,.975]).tolist()
    for k in ('L','L_end','L_relax','Z','DUP','C'): out['d'+k]=out[k+'_VAL']-out[k+'_TRI']
    need(out['dL']<=-.03 and out['hi']<0,'outside this focused replication')
    out['candidate_route']='STOP_LEXICAL_REGRESSION'
    metrics=load((root/'evidence/baseline/metrics.json').read_bytes())
    need(set(out)==set(metrics) and all(v==metrics[k] or (type(v)!=str and abs(v-metrics[k])<1e-12) for k,v in out.items()),'metric disagreement')
    return out

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('repo',type=Path)
    r=parser.parse_args().repo.resolve()
    z=r/'gmem_research/audits/mixval_cpu_audit_01/delivery/MIXVAL_CPU_Audit_01.zip'
    trusted=manifest(z)
    a=r/'experiment_artifacts'
    d=a/'fixv3_mix_value_only_01/eval'
    data={arm:d/arm/'sources.jsonl' for arm in ['TRI','VAL']}
    gold=a/'ab_maskfix_b13/score/gold.jsonl'
    with tempfile.TemporaryDirectory() as t:
        root=Path(t).resolve()
        results=challenges(z,root,trusted)
        metrics=recompute(data,gold,root)
        old=load((d/'metrics.json').read_bytes())
        anomalies={k:[v,metrics[k]] for k,v in old.items() if abs(v-metrics[k])>1e-12}
        rejected=any(v==0 for v in results['certify_exit'].values()) or any(
            v['original_exit']==0 and v['independent']!='intact' for v in results['verify_package'].values()
        ) or any(v['judge']=='PASS' for v in results['judge_case'].values())
        print(json.dumps(dict(zip_sha256=PIN,inputs={str(p.relative_to(r)):sha(p.read_bytes()) for p in [gold,*data.values(),d/'metrics.json']},
                              evidence=results,text_replication=metrics,old_vs_replication=anomalies,
                              review='REJECT_AUDITOR' if rejected else 'UNRESOLVED'),indent=2,sort_keys=True))
        sys.exit(10 if rejected else 20)
