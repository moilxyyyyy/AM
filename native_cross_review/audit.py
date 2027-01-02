"""Independent public replay only, no project imports or private files."""
import csv
import hashlib
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT/'experiment_artifacts'
B = ART/'ab_maskfix_b13'
FIX = B/'train/FIX'
I = ART/'native_h1'
T = ROOT/'native_cross'
SITE = ART/'native_cross_00/report.json'
REF = '86fe2148675b0038f986a6387b85830f8573e8af'
# Post-delivery pin. This is a site observation, not derived from public tensors.
COMMON = '1d02be31cce134430bb2d962c64430605d2e0697ced2c52e0a6b104b1993bf99'

def sha(b):
    return hashlib.sha256(b).hexdigest()

def wire(x):
    return json.dumps(x, sort_keys=True, separators=(',',':'), ensure_ascii=False).encode()

def read(path):
    return json.loads(path.read_bytes())

def rows(path):
    return list(map(json.loads, path.read_bytes().splitlines()))

def index(records,key):
    out = {r[key]:r for r in records}
    assert len(out)==len(records)
    return out

def audit():
    if not __debug__:
        raise ValueError('disable optimization')
    assert sha((T/'TASK.md').read_bytes())=='04756b8f6eb2bc5ccb7a9d47968b130d20159c9b94a7ae43bd4637ea6d94efe6'
    assert sha((T/'inputs.sha256').read_bytes())=='a61ff9949efa0a0c34bc999f4670703942e9138b2fb2635fe99a2a40f60d4701'
    for base,f,n in [(T,'CODE.sha256',6),(ROOT,'inputs.sha256',141)]:
        entries = [x.split('  ') for x in (T/f).read_text().splitlines()]
        assert len(entries)==len({p for _,p in entries})==n
        for h,p in entries:
            assert sha((base/p).read_bytes())==h,p
    p = read(FIX/'provenance.json')
    ok = read(FIX/'ADAPTER_OK.json')
    summary = read(FIX/'summary.json')
    metrics = rows(FIX/'metrics.jsonl')
    assert ok['provenance_sha256']==sha((FIX/'provenance.json').read_bytes())
    assert ok['summary_sha256']==sha((FIX/'summary.json').read_bytes())
    assert summary['status']=='ADAPTER_OK' and all(summary['checks'].values())
    assert ok['adapter_model_sha256']==p['adapter_files']['adapter_model.safetensors']==summary['adapter_model_sha256']
    assert p['global_step']==174 and [m['step'] for m in metrics]==list(range(1,175))
    assert [m['train_arm'] for m in metrics]==['FIX4']*4+['FIX']*170
    assert sum(m['real_n'] for m in metrics)==2778 and all(m['finite'] for m in metrics)
    assert p['train_sha256']==sha((B/'freeze/train.jsonl').read_bytes())
    cfg = read(FIX/'adapter/adapter_config.json')
    assert (cfg['r'],cfg['lora_alpha'],cfg['lora_dropout'],cfg['bias'])==(16,32,.05,'none')
    names = set()
    for layer in range(32):
        for part,projs in [('mlp','gate up down'),('self_attn','q k v o')]:
            for proj in projs.split():
                for side in 'AB':
                    names.add(f'base_model.model.model.layers.{layer}.{part}.{proj}_proj.lora_{side}.weight')
    assert names==set(p['endpoint_tensor_sha256'])
    env=ROOT/'gmem_research/runs'
    fp=env/'ab_maskfix_12/env/model_fingerprints.json'
    assert p['base_fingerprint_sha256']==sha(fp.read_bytes())
    base=read(fp)['files']['illada']
    assert base==read(env/'ab_maskfix_b13/env/model_fingerprints.json')['files']['illada']
    run=read(I/'run.json')
    steps=rows(I/'steps.jsonl')
    assert [s['t'] for s in steps]==list(range(1,229)) and steps[-1]['checkpoint']==run['adapter']
    assert run['settings']==dict(steps=32,gen_length=640,block_length=32,temperature=0,cfg_scale=0,
        mask_id=5,remasking='low_confidence',end_think_token_ids=None,end_think_logit_boost=0,end_think_boost_power=2)
    eligible=index([r for r in rows(ART/'ab_maskfix_12/source/qualification.jsonl') if r['keep']],'uid')
    train=rows(B/'freeze/train.jsonl')
    assert Counter(t['mode'] for t in train)==dict(FULL=309,FILL=308,PLAN=309)
    full=index([r for r in train if r['mode']=='FULL'],'uid')
    dev=rows(B/'infer/inputs.jsonl')
    mapping=read(B/'maps/infer.json')
    docs=index(rows(ART/'native_h0/lengths.jsonl'),'uid')
    bind=index([x for x in rows(I/'bindings.jsonl') if x['arm']=='INTACT'],'uid')
    assert len(bind)==len(dev)==len(mapping)==len(set(x['group_key'] for x in mapping.values()))==57
    assert full.keys().isdisjoint(bind) and set(full)|set(bind)==set(eligible)==set(docs)
    q=index(rows(I/'queue.jsonl'),'key')
    votes=index(rows(ROOT/'gmem_research/audits/native_h1/advisor/judgments.jsonl'),'key')
    assert set(q)==set(votes) and len(q)==114
    panel=list(csv.DictReader((ROOT/'native_h0b/panel.csv').read_text().splitlines()))
    assert len(panel)==len(index(panel,'row_key'))==266
    assert [sum(x['semantic']==s for x in panel) for s in ['ADD','KEEP','REMOVE']]==[104,88,53]
    costs=[]
    positives={}
    valid=0
    for i,d in enumerate(dev,1):
        group=mapping[d['request_id']]
        u=group['uid']
        h=bind[u]
        doc=docs[u]
        assert eligible[u]['group_key']==group['group_key'] and doc['part']=='dev'
        for key in 'OHN':
            assert sha(wire(d[key]))==eligible[u][key+'_sha256']
        assert doc['template_exact'] and doc['inline'] and doc['prefix']==h['prefix'] and h['model']==run['adapter']
        n=doc['p']
        assert n+640<=min(8192,eligible[u]['L_max_illada'])
        item=q[h['key']]
        v=votes[h['key']]
        assert i==v['seq']==item['seq']==h['seq']
        assert sha(item['text'].encode())==v['text_sha'] and sha(wire(item))==h['queue_digest']
        valid+=v['valid']
        actions={x['row_key']:x['semantic'] for x in panel if int(x['seq'])==i}
        hits=Counter(actions[k] for k in v['hits'])
        need=Counter(actions.values())
        if v['valid'] and not v['unsafe'] and hits['KEEP']==need['KEEP'] and hits['REMOVE']==need['REMOVE'] and hits['ADD']:
            positives[i]=Fraction(hits['ADD'],need['ADD'])
        t=h['calls']
        assert t in range(32,641,32)
        positions=[n+32+32*(j//32) for j in range(640)]
        assert sum(positions[:t])==h['tokens']
        costs.append([i,n,sum([n+640]*64),sum(positions),t,h['tokens'],h['prefix']])
    assert valid==49 and sorted(positives)==[8,51,53,56] and sum(positives.values())/57==Fraction(5,114)
    assert [sum(x[k] for x in costs) for k in range(1,6)]==[216476,16189184,150801920,5696,22268224]
    assert 57*(640+2*64)==43776 and sum(2*x[2]+x[3] for x in costs)==183180288
    report=dict(base_files=sha(wire(base)),binding=sha(wire(costs)),fix_common=COMMON,
                fix_file=ok['adapter_model_sha256'],fix_state=p['endpoint_tensors_digest'],
                fix_trainable=metrics[-1]['trainable_sha256'],forwards=0,inference=False,
                intact_state=run['adapter'],keys_each=len(names),lock=sha((T/'inputs.sha256').read_bytes()),
                official=run['generator'],params_each=summary['model']['trainable_parameters'],
                prefixes=len(costs),ref=REF,status='WAIT_INDEPENDENT_REVIEW',
                task=sha((T/'TASK.md').read_bytes()),training=False,versions=run['versions'])
    assert SITE.read_bytes()==wire(report)+b'\n'
    assert sha(SITE.read_bytes())=='84e8204c4e04c6726b882983aba61bc206a8f8c48216dc7fb46b59f4216ad377'
    print('PUBLIC REPLAY OK',len(full),len(costs),valid,sum(positives.values())/57,report['binding'])

if __name__=='__main__':
    audit()
