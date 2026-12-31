"""Standalone CPU gate. Python -I -B. No trainer/model dependencies."""
import os,sys,platform,tempfile,re
os.environ.update(CUDA_VISIBLE_DEVICES='',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',
    TOKENIZERS_PARALLELISM='false',USE_TORCH='0',USE_TF='0',USE_FLAX='0',HF_HUB_DISABLE_TELEMETRY='1')
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit import *
import packing,local
FILES=['tokenizer.json','tokenizer_config.json','special_tokens_map.json','chat_template.jinja']
def native(source,tmp,d):
    import transformers as hf
    for f in FILES:
        b=(source/f).read_bytes()
        need(sha(b)==d['fp']['files']['illada'][f]['sha256'],'TOKENIZER_PIN '+f)
        (tmp/f).write_bytes(b)
    # Only these four files are accessible to the tokenizer loader.
    tok=hf.AutoTokenizer.from_pretrained(str(tmp),use_fast=True,local_files_only=True,trust_remote_code=False)
    need(tok.is_fast and tok.eos_token_id==2 and
         tok.convert_tokens_to_ids(tok.convert_ids_to_tokens(5))==5,'SPECIAL_IDS')
    need(tok.get_chat_template().strip()==(tmp/'chat_template.jinja').read_text().strip(),'TEMPLATE')
    return tok

def material(r,d,tok):
    def safe(obj):
        s=wire(obj).replace('<','\\u003c').replace('>','\\u003e')
        for t in tok.all_special_tokens:
            if t and t in s: s=s.replace(t,'\\u%04x'%ord(t[0])+t[1:])
        need(json.loads(s)==obj and all(t not in s for t in tok.all_special_tokens if t),'ESCAPE')
        return s
    prompt=d['common']+'\n\nTASK=T2 MODE=FULL\n'+d['full']+'\nDATA\n'+safe(r['x'])
    m=[dict(role='user',content=prompt)]
    y=safe(r['y'])
    enc=lambda s:tok.encode(s,add_special_tokens=False,truncation=False)
    prefix=tok.apply_chat_template(m,tokenize=False,add_generation_prompt=True)
    p=enc(prefix)
    need(p==list(tok.apply_chat_template(m,tokenize=True,add_generation_prompt=True)),'PREFIX')
    need(prompt in prefix and 5 not in p and p,'PROMPT')
    if tok.bos_token_id is not None:need(p[:2]!=[tok.bos_token_id]*2,'DOUBLE_BOS')
    a=enc(y)
    need(a and not set(a).intersection(set(tok.all_special_ids)|{2,5}),'ANSWER_SPECIAL')
    need(tok.decode(a,skip_special_tokens=False,clean_up_tokenization_spaces=False)==y,'ANSWER_DECODE')
    # Separately encode the historical FULL target so the inference prefix cannot change.
    ids=p+a+[2]
    rendered=tok.apply_chat_template(m+[dict(role='assistant',content=y)],tokenize=False,add_generation_prompt=False)
    exact=enc(rendered)==ids
    compatible=rendered.rstrip()==prefix+y+tok.eos_token
    inline=enc(prefix+y+tok.eos_token)==ids
    return dict(p=len(p),y=len(a),uid=r['uid'],prefix=dig(p),target=dig(a),seq=dig(ids),
         template_exact=exact,template_text=compatible,inline=inline,
         fits=len(p)+640<=8192 and len(a)+1<=640 and len(p)+640<=r['cap']),ids

def summary(doc,ids=None):
    reasons=[]
    if not all(i['fits'] for i in doc):reasons.append('CAP')
    if not all(i['template_text'] and i['inline'] for i in doc):reasons.append('TEMPLATE_OR_BOUNDARY')
    pairs=[(x['p'],x['y']) for x in doc[:309]]
    lengths=[a+b+1 for a,b in pairs]
    result=dict(forwards=0,training=0,fit=309,dev=57,issues=reasons,
                template_exact=sum(x['template_exact'] for x in doc),tokens=sum(lengths),
                response_tokens=sum(y for p,y in pairs),terminal=309)
    if max(lengths)<=8192:
        g=packing.geometry(lengths)
        s=packing.probes(pairs,ids)
        if not g['gate']:reasons.append('EXPOSURE')
        if s['stats']['intact_no_answer_signal']:reasons.append('NO_INTACT_SUPERVISION')
        result.update(geometry=g,noise=s)
    result['decision']='HOLD' if reasons else 'WAIT_INDEPENDENT_REVIEW'
    return result

def records(tok,d,rs):
    doc=[];ids=[]
    for part in ('fit','dev'):
        for r in rs[part]:
            rec,x=material(r,d,tok)
            rec['part']=part;doc.append(rec)
            if part=='fit':ids.append(x)
    return doc,ids

def outputs(doc,report,meta):
    data={'lengths.jsonl':''.join(wire(x,True)+'\n' for x in doc),
          'report.json':wire(report,True)+'\n','runtime.json':wire(meta,True)+'\n'}
    data['MANIFEST.sha256']=''.join(sha(v.encode())+'  '+k+'\n' for k,v in sorted(data.items()))
    return data
def validate(doc,rs,meta):
    need(set(meta)=={'python','transformers','tokenizers','numpy','ref','doc'} and
         all(isinstance(v,str) and 0<len(v)<80 for v in meta.values()),'META')
    need(all(re.fullmatch(r'[0-9][0-9a-zA-Z.+_-]{0,39}',meta[k]) for k in ('python','numpy','transformers','tokenizers')),'VERSION_TEXT')
    need(len(doc)==366,'COUNT')
    for i,(x,r) in enumerate(zip(doc,rs['fit']+rs['dev'])):
        need(set(x)==set('part uid p y prefix target seq template_text template_exact inline fits'.split()),'KEYS')
        need(x['uid']==r['uid'] and x['part']==('fit' if i<309 else 'dev'),'UID')
        need(all(type(x[k])==int and x[k]>0 for k in ['p','y']),'SIZE')
        need(all(type(x[k])==bool for k in ['template_text','template_exact','inline','fits']),'BOOL')
        need(x['fits']==(x['p']+640<=min(8192,r['cap']) and x['y']<640),'CAP')
        need(all(len(x[k])==64 and all(z in '0123456789abcdef' for z in x[k]) for k in ('prefix','seq','target')),'HASH')
    need(len({x['prefix'] for x in doc})==366,'DUP')
def verify(path,ref,commit):
    need(path.is_dir() and not path.is_symlink(),'PATH')
    fields={'lengths.jsonl','runtime.json','report.json','MANIFEST.sha256'}
    need({p.name for p in path.iterdir()}==fields and all(not p.is_symlink() and p.is_file() for p in path.iterdir()),'FILES')
    doc=[json.loads(l) for l in (path/'lengths.jsonl').read_text().splitlines()]
    meta=json.loads((path/'runtime.json').read_text())
    validate(doc,check(read()),meta)
    need(meta['ref']==ref and meta['doc']==commit,'VERSION')
    for name,s in outputs(doc,summary(doc),meta).items():
        need((path/name).read_bytes()==s.encode(),'REPLAY '+name)
    print('CPU_REPLAY_PASS',sha((path/'MANIFEST.sha256').read_bytes()))
def main(args):
    mode,path,ref,commit,*extra=args
    dest=Path(path)
    if mode=='verify':return verify(dest,ref,commit)
    need(mode=='run' and len(extra)==1 and not dest.exists(),'ARGS_OR_REUSE')
    need(wire(local.run(),True)==wire(json.loads((HERE/'STATIC.json').read_text()),True),'STATIC')
    d=read();rs=check(d)
    with tempfile.TemporaryDirectory() as tmp:
        tok=native(Path(extra[0]),Path(tmp),d)
        doc,ids=records(tok,d,rs)
    import transformers,tokenizers,numpy
    meta=dict(python=platform.python_version(),transformers=transformers.__version__,
              tokenizers=tokenizers.__version__,numpy=numpy.__version__,ref=ref,doc=commit)
    validate(doc,rs,meta)
    report=summary(doc,ids)
    need(not any(x in sys.modules for x in ('torch','tensorflow','jax')),'BACKEND')
    dest.mkdir(parents=True,exist_ok=False)
    for k,v in outputs(doc,report,meta).items():(dest/k).write_bytes(v.encode())
    verify(dest,ref,commit)
    print(report['decision'],report['issues'],'FORWARDS=0')
if __name__=='__main__':main(sys.argv[1:])
