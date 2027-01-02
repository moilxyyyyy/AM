"""Existing evidence only. Never imports a model or executes generation code."""
import os, sys, json, hashlib, tempfile, platform, re
from pathlib import Path
from collections import Counter
from importlib import metadata
os.environ.update(CUDA_VISIBLE_DEVICES='',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',
    USE_TORCH='0',USE_TF='0',USE_FLAX='0',TOKENIZERS_PARALLELISM='false',HF_HUB_DISABLE_TELEMETRY='1')
D=Path(__file__).resolve().parent
R=D.parent
ART=R/'experiment_artifacts'
FIX=ART/'ab_maskfix_b13/train/FIX'
ENV=R/'gmem_research/runs'
PARENT='5cff0234fd9097a3e1e3f469575f18852d0d63fb'
LOCK='a61ff9949efa0a0c34bc999f4670703942e9138b2fb2635fe99a2a40f60d4701'
HFILE='ca9ba3692a67067714b1fa6f4bb00196ebc8a1e05b7ead865ea923093732aa5b'
HSTATE='b9d90cdcd5b119846b734d85c65b0327e15d5451491daf9e59ab00af6bf29d57'
HTRAIN='025c764ed4fda03e0be566e9052fa46e4e5c488d6050efe1361bef4064983e7b'
def need(v,msg):
    if not v: raise ValueError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def pin(f):
    with f.open('rb') as stream: return hashlib.file_digest(stream,'sha256').hexdigest()
def js(f): return json.loads(f.read_bytes())
def wire(x): return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()

def lock():
    manifest=D/'inputs.sha256'
    need(pin(manifest)==LOCK,'SOURCE_LOCK')
    for line in manifest.read_text().splitlines():
        h,p=line.split('  ')
        f=R/p
        need(f.resolve()==f and pin(f)==h,'SOURCE '+p)
lock()
sys.path[:0]=[str(R/x) for x in ('native_h_paired','native_h0','gmem_research/src')]
import paired as P
import audit
from gmem.models import sampler_v3, prompt_v3
C=P.C
for m,f in [(P,'native_h_paired/paired.py'),(audit,'native_h0/audit.py'),(C,'native_h1/contract.py'),
            (sampler_v3,'gmem_research/src/gmem/models/sampler_v3.py'),
            (prompt_v3,'gmem_research/src/gmem/models/prompt_v3.py')]:
    need(Path(m.__file__).resolve()==R/f,'MODULE')
def names():
    for i in range(32):
        for j,t in enumerate(C.TARGETS):
            layer='self_attn' if j<4 else 'mlp'
            yield f'model.layers.{i}.{layer}.{t}.weight'
def peft(n,side,full=False):
    return 'base_model.model.'+n[:-7]+'.lora_'+side+('.default' if full else '')+'.weight'

def evidence():
    d=audit.read()
    panel=audit.check(d)
    docs=C.validate_tree()
    hist=P.history(docs,C.schedule(docs))
    need([x['uid'] for x in panel['fit']+panel['dev']]==[x['uid'] for x in docs],'ORDER')
    source=ENV/'ab_maskfix_12/env/model_fingerprints.json'
    old=js(source)['files']['illada']
    need(d['fp']['matches_parent'] and old==d['fp']['files']['illada'],'BASE_FILES')
    prov=js(FIX/'provenance.json')
    ok=js(FIX/'ADAPTER_OK.json')
    summary=js(FIX/'summary.json')
    env=js(ENV/'ab_maskfix_b13/env/environment.json')
    run=js(ART/'native_h1/run.json')
    need([env[k] for k in ('python','torch','transformers','peft')]==run['versions'][:4],'VERSIONS')
    need(ok['summary_sha256']==pin(FIX/'summary.json') and ok['provenance_sha256']==pin(FIX/'provenance.json')
         and ok['train_arm']==prov['train_arm']==summary['train_arm']=='FIX' and ok['run_id']==prov['run_id']
         and prov['role']=='illada' and prov['global_step']==174 and summary['status']=='ADAPTER_OK'
         and all(summary['checks'].values()) and summary['reload']['lora_tensors_equal'],'FIX_SEAL')
    need(pin(source)==prov['base_fingerprint_sha256'] and
         pin(ART/'ab_maskfix_b13/freeze/train.jsonl')==prov['train_sha256'],'TRAIN')
    cfg=FIX/'adapter/adapter_config.json'
    conf=js(cfg)
    need(pin(cfg)==prov['adapter_files']['adapter_config.json'] and conf['peft_type']=='LORA' and
         (conf['r'],conf['lora_alpha'],conf['lora_dropout'],conf['bias'])==(16,32,.05,'none')
         and set(conf['target_modules'])==set(C.TARGETS) and not conf['use_rslora'] and not conf['use_dora'],'CONFIG')
    need(HFILE==ok['adapter_model_sha256']==prov['adapter_files']['adapter_model.safetensors']==summary['adapter_model_sha256']
         and prov['endpoint_tensors_digest']==HSTATE and
         set(prov['endpoint_tensor_sha256'])=={peft(n,s) for n in names() for s in 'AB'},'FIX_ID')
    metrics=P.lines(FIX/'metrics.jsonl')
    need([x['step'] for x in metrics]==list(range(1,175)) and metrics[-1]['trainable_sha256']==HTRAIN,'FIX_END')
    need(run['adapter']==P.FINAL and run['generator']==C.UP and run['frozen']==P.BASE,'INTACT_ID')
    rows=P.table(R/'native_h0b/panel.csv')
    need([sum(x['semantic']==k for x in rows) for k in ('ADD','KEEP','REMOVE')]==[104,88,53],'OBLIGATIONS')
    cost=[]
    for i,(doc,r,b) in enumerate(zip(docs[309:],panel['dev'],hist,strict=True),1):
        n=doc['p']
        need(b['seq']==i and b['prefix']==doc['prefix'] and b['uid']==r['uid'] and n+640<=min(8192,r['cap']),'PREFIX')
        obj=r['x']
        need(set(obj)=={'O','H','N','D'} and obj['D']==[],'INPUT')
        view=prompt_v3.render_payload(obj['O'],obj['H'],obj['N'],[])
        expected=d['common']+'\n\nTASK=T2 MODE=FULL\n'+d['full']+'\nDATA\n'+audit.wire(obj).replace('<',r'\u003c').replace('>',r'\u003e')
        need(prompt_v3.messages('T2','FULL',view)==[{'role':'user','content':expected}],'PROMPT')
        full=64*(n+640)
        var=sum(32*(n+k) for k in range(32,641,32))
        need(var==C.expected_calls(640,n),'VAR')
        cost.append([i,n,full,var,b['calls'],b['tokens'],b['prefix']])
    sums=[sum(x[i] for x in cost) for i in range(1,6)]
    need(sums==[216476,16189184,150801920,5696,22268224],'BUDGET')
    need(2*sums[1]+sums[2]==183180288 and 57*(64*2+640)==43776,'TOTAL')
    return d,panel,docs,prov,run,cost

def static():
    *_,cost=evidence()
    return dict(fit=309,dev=57,cache=57,old_calls=5696,old_positions=22268224,
        p_min=min(x[1] for x in cost),p_max=max(x[1] for x in cost),p_sum=sum(x[1] for x in cost),
        fixed_positions=16189184,var_positions=150801920,new_max_calls=43776,
        new_max_positions=183180288,binding=sha(wire(cost)))

def unique(pairs):
    data=dict(pairs)
    need(len(data)==len(pairs),'DUPLICATE')
    return data

def header(path):
    with path.open('rb') as f:
        length=int.from_bytes(f.read(8),'little')
        need(1<=length<=32*1024**2 and length+8<=path.stat().st_size,'HEADER')
        table=json.loads(f.read(length),object_pairs_hook=unique)
    table.pop('__metadata__',None)
    return length+8,table

def schema(base):
    weights=js(base/'model.safetensors.index.json')['weight_map']
    tables={}
    arch={}
    for n in names():
        path=base/weights[n]
        if path not in tables: tables[path]=header(path)[1]
        row=tables[path][n]
        m,k=row['shape']
        need(row['dtype'] in ('BF16','F16','F32') and min(m,k)>0,'PROJECTION')
        arch[peft(n,'A')]=[16,k]
        arch[peft(n,'B')]=[m,16]
    need(len(arch)==448 and sum(a*b for a,b in arch.values())==41943040,'GEOMETRY')
    return arch

def mapped(key):
    need(key.endswith('.weight'),'SUFFIX')
    return key[:-7]+'.default.weight'

def adapter(path,arch,fix,perkey,expected,expected_train=None):
    import numpy as np
    offset,table=header(path)
    mapping={k if fix else mapped(k):k for k in arch}
    need(len(mapping)==len(arch) and set(table)==set(mapping),'KEYS')
    ranges=[]
    for k,v in table.items():
        sh=arch[mapping[k]]
        need(v['dtype']=='F32' and v['shape']==sh,'SHAPE')
        a,b=v['data_offsets']
        need(type(a)==type(b)==int and b-a==4*sh[0]*sh[1],'SPAN')
        ranges.append((a,b))
    last=0
    for a,b in sorted(ranges):
        need(a==last,'OVERLAP')
        last=b
    need(last+offset==path.stat().st_size,'LENGTH')
    state=hashlib.sha256()
    training=hashlib.sha256()
    normalized=hashlib.sha256()
    with path.open('rb') as f:
        for key in sorted(table):
            meta=table[key]
            a,b=meta['data_offsets']
            f.seek(offset+a)
            data=f.read(b-a)
            need(len(data)==b-a and np.isfinite(np.frombuffer(data,dtype='<f4')).all(),'FINITE')
            common=mapped(mapping[key])
            spec=wire([common,meta['shape'],'torch.float32'])
            if fix:
                need(sha(data)==perkey[key],'TENSOR')
                training.update(common.encode())
                training.update(data)
            state.update(key.encode() if fix else spec)
            state.update(data)
            normalized.update(spec)
            normalized.update(data)
    need(state.hexdigest()==expected,'ENDPOINT')
    if fix: need(training.hexdigest()==expected_train,'TRAINABLE')
    return normalized.hexdigest()

def compare_prefix(doc,ids,other):
    need(len(other)==doc['p'] and other==ids[:doc['p']] and 5 not in other
         and C.dig(other)==doc['prefix'],'PROMPT_IDS')

def real_tokens(model,d,panel,docs):
    import field
    need(Path(field.__file__).resolve()==R/'native_h0/field.py','TOKENIZER_IMPORT')
    with tempfile.TemporaryDirectory() as tmp:
        tok=field.native(model,Path(tmp),d)
        need(tok.eos_token_id==2 and tok.eos_token and tok.convert_tokens_to_ids('<[MASK]>')==5
             and 2 in tok.all_special_ids and '<[MASK]>' in tok.decode([5],skip_special_tokens=False),'SPECIAL')
        for doc,r in zip(docs[309:],panel['dev'],strict=True):
            record,ids=field.material(r,d,tok)
            need(dict(record,part='dev')==doc,'MATERIAL')
            C.verify_ids(doc,ids)
            x=r['x']
            payload=prompt_v3.render_payload(x['O'],x['H'],x['N'],[],prompt_v3.special_token_strings(tok))
            compare_prefix(doc,ids,prompt_v3.chat_ids(tok,'T2','FULL',payload))

def base_files(model,pins):
    files={n for n in pins if n.endswith(('.json','.jinja','.py','.safetensors'))}
    need({f.name for f in model.glob('*.safetensors')}=={n for n in files if n.endswith('.safetensors')},'SHARDS')
    for n in sorted(files):
        f=model/n
        need(f.is_file() and f.stat().st_size==pins[n]['size'] and pin(f)==pins[n]['sha256'],'PIN '+n)

def abspath(p):
    f=Path(p)
    need(f.is_absolute() and f.exists(),'ABSOLUTE_EXISTING_PATH')
    return f.resolve(strict=True)

def field_checks(paths):
    need(len(paths)==4,'ARGS')
    model,fix,intact,official=map(abspath,paths)
    d,panel,docs,prov,run,cost=evidence()
    versions=[platform.python_version()]+[metadata.version(k) for k in ('torch','transformers','peft','tokenizers')]
    need(versions==run['versions'],'ENV')
    need(pin(official)==C.UP,'OFFICIAL')
    weights=fix/'adapter_model.safetensors'
    need(pin(fix/'adapter_config.json')==prov['adapter_files']['adapter_config.json'],'FIX_CONFIG')
    need(pin(weights)==HFILE,'FIX_BYTES')
    need(intact.is_file() and intact.stat().st_size<200*1024**2 and not intact.samefile(weights),'INTACT_FILE')
    base_files(model,d['fp']['files']['illada'])
    arch=schema(model)
    one=adapter(weights,arch,True,prov['endpoint_tensor_sha256'],HSTATE,HTRAIN)
    two=adapter(intact,arch,False,{},P.FINAL)
    need(one!=two,'SAME')
    real_tokens(model,d,panel,docs)
    need(not {'torch','peft','jax','tensorflow'}.intersection(sys.modules),'MODEL_RUNTIME')
    return dict(status='WAIT_INDEPENDENT_REVIEW',forwards=0,training=False,inference=False,
        base_files=sha(wire(d['fp']['files']['illada'])),fix_file=HFILE,fix_state=HSTATE,
        fix_trainable=HTRAIN,fix_common=one,intact_state=two,official=C.UP,versions=versions,
        keys_each=len(arch),params_each=sum(a*b for a,b in arch.values()),prefixes=57,
        binding=sha(wire(cost)),lock=LOCK)

def receipt(ref,task):
    need(re.fullmatch('[a-f0-9]{40}',ref) and task==pin(D/'TASK.md'),'REF_TASK')
    return dict(ref=ref,task=task)

def verify(data,ref,task):
    x=json.loads(data,object_pairs_hook=unique)
    validate_public(x,data,ref,task,evidence())

def validate_public(x,data,ref,task,source):
    d,_,_,_,run,cost=source
    other=x['fix_common']
    need(C.hashok(other) and other not in (HFILE,HSTATE,HTRAIN,P.FINAL,P.INIT,P.BASE,'0'*64),'COMMON')
    expected=dict(receipt(ref,task),status='WAIT_INDEPENDENT_REVIEW',forwards=0,training=False,inference=False,
        base_files=sha(wire(d['fp']['files']['illada'])),fix_file=HFILE,fix_state=HSTATE,
        fix_trainable=HTRAIN,fix_common=other,intact_state=P.FINAL,official=C.UP,versions=run['versions'],
        keys_each=448,params_each=41943040,prefixes=57,binding=sha(wire(cost)),lock=LOCK)
    need(wire(expected)+b'\n'==data,'RECEIPT')

def main(cmd,*args):
    if cmd=='static' and not args:
        print(wire(static()).decode())
    elif cmd=='verify' and len(args)==3:
        ref,task,file=args
        verify(Path(file).read_bytes(),ref,task)
        print('PUBLIC_OK',pin(Path(file)))
    elif cmd=='field' and len(args)==7:
        ref,task,file,*paths=args
        out=Path(file)
        need(out.is_absolute() and not out.exists() and not out.is_symlink(),'OUTPUT')
        meta=receipt(ref,task)
        result=wire(dict(meta,**field_checks(paths)))+b'\n'
        verify(result,ref,task)
        with out.open('xb') as f: f.write(result)
        need(out.read_bytes()==result,'WRITE')
        print('FIELD_STATIC_ONLY',pin(out))
    else: raise ValueError('COMMAND')
if __name__=='__main__': main(*sys.argv[1:])
