"""No model, logits, generation or training. Altered copies only."""
import sys, tempfile, json, struct, hashlib, copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check as c
assert __debug__
failures=[]
def reject(code,fun,*args):
    try: fun(*args)
    except ValueError as e:
        assert str(e)==code,(code,str(e))
        failures.append(code)
    else: raise AssertionError('accepted '+code)
def put(path,t,b):
    raw=json.dumps(t).encode()
    path.write_bytes(len(raw).to_bytes(8,'little')+raw+b)

def test(tmp):
    # Literal PEFT keys and independently constructed tiny fixtures.
    k='base_model.model.model.layers.0.self_attn.q_proj.lora_'
    a,b=k+'A.weight',k+'B.weight'
    ka,kb=k+'A.default.weight',k+'B.default.weight'
    dims={a:[1,2],b:[2,1]}
    meta={a:dict(dtype='F32',shape=[1,2],data_offsets=[0,8]),b:dict(dtype='F32',shape=[2,1],data_offsets=[8,16])}
    data=struct.pack('<4f',1,-1,2,-2)
    fix=tmp/'fix'
    intact=tmp/'intact'
    put(fix,meta,data)
    put(intact,{ka:meta[a],kb:meta[b]},data)
    h=lambda s: hashlib.sha256(s).hexdigest()
    pieces={a:h(data[:8]),b:h(data[8:])}
    old=h(a.encode()+data[:8]+b.encode()+data[8:])
    train=h(ka.encode()+data[:8]+kb.encode()+data[8:])
    normalized=h(('["'+ka+'",[1,2],"torch.float32"]').encode()+data[:8]+
                 ('["'+kb+'",[2,1],"torch.float32"]').encode()+data[8:])
    def run():return c.adapter(fix,dims,True,pieces,old,train)
    assert run()==c.adapter(intact,dims,False,{},normalized)==normalized
    reject('KEYS',c.adapter,intact,dims,True,pieces,old,train)
    reject('ENDPOINT',c.adapter,intact,dims,False,{},train)
    reject('TRAINABLE',c.adapter,fix,dims,True,pieces,old,normalized)
    for key,v,err in [('shape',[2,1],'SHAPE'),('dtype','BF16','SHAPE'),('data_offsets',[8,16],'OVERLAP'),('data_offsets',[0,4],'SPAN')]:
        bad=copy.deepcopy(meta)
        bad[a][key]=v
        put(fix,bad,data)
        reject(err,run)
    put(fix,{a:meta[a]},data)
    reject('KEYS',run)
    put(fix,meta,data+b'0')
    reject('LENGTH',run)
    put(fix,meta,struct.pack('<f',float('nan'))+data[4:])
    reject('FINITE',run)
    put(fix,meta,data[::-1])
    reject('TENSOR',run)
    reject('ABSOLUTE_EXISTING_PATH',c.abspath,'fix')
    doc=dict(p=3,prefix=c.C.dig([1,2,3]))
    c.compare_prefix(doc,[1,2,3,4],[1,2,3])
    reject('PROMPT_IDS',c.compare_prefix,doc,[1,2,3,4],[1,3,2])
    reject('PROMPT_IDS',c.compare_prefix,doc,[1,2,3,4],[1,2,3,4])
    # Validate the schedule by arithmetic only, without calling a sampler.
    assert c.sampler_v3.schedule(1,640,64,'joint')==[((0,),64)]
    assert c.C.expected_calls(640,7250)==sum(32*(7250+32*j) for j in range(1,21))
    reject('BLOCK',c.C.expected_calls,640,7553)
    reject('BLOCK',c.C.expected_calls,33,7250)
    # Historical binding mutations after regenerating the outer manifest.
    docs=c.C.validate_tree()
    batches=c.C.schedule(docs)
    data=c.P.load(c.P.OLD)
    meta=json.loads(data['run.json'])
    args=(meta['ref'],meta['doc'],docs,batches)
    assert c.C.verify(data,*args)==41568
    for key,val,label in [('model',c.P.INIT,'BIND'),('prefix','0'*64,'BIND'),('uid','1'*64,'BIND'),
                         ('tokens',1,'BUDGET'),('queue_digest','2'*64,'CONTENT')]:
        steps,req,queue=[list(map(json.loads,data[f+'.jsonl'].splitlines())) for f in ('steps','bindings','queue')]
        req[57][key]=val
        reject(label,c.C.verify,c.C.assemble(meta,steps,req,queue),*args)
    assert 'torch' not in sys.modules
with tempfile.TemporaryDirectory() as d:test(Path(d))
print('CPU_ONLY',len(failures),'rejected; no model calls')

# In-memory public parser fixture only, not field evidence.
def reports():
    src=c.evidence()
    d,_,_,_,info,cost=src
    ref='4'*40
    task=c.pin(c.D/'TASK.md')
    x=dict(ref=ref,task=task,status='WAIT_INDEPENDENT_REVIEW',forwards=0,training=False,inference=False,
        base_files=c.sha(c.wire(d['fp']['files']['illada'])),fix_file=c.HFILE,fix_state=c.HSTATE,
        fix_trainable=c.HTRAIN,fix_common='c'*64,intact_state=c.P.FINAL,official=c.C.UP,versions=info['versions'],
        keys_each=448,params_each=41943040,prefixes=57,binding=c.sha(c.wire(cost)),lock=c.LOCK)
    def parse(r): c.validate_public(r,c.wire(r)+b'\n',ref,task,src)
    parse(x)
    for k,v in [('inference',True),('forwards',1),('prefixes',56),('keys_each',447),('binding','a'*64),
                ('intact_state',c.P.INIT),('extra',1),('ref','9'*40)]:
        reject('RECEIPT',parse,{**x,k:v})
    reject('COMMON',parse,dict(x,fix_common=c.P.FINAL))
    print('TOTAL_NEGATIVE',len(failures))
reports()
