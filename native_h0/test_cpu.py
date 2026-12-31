"""Fixtures and direct post-digest mutations, zero learned parameters."""
import sys,random,tempfile,copy,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import field,local,loss,panel,packing
from audit import *

class TokenFixture:
    all_special_tokens=['<e>'];all_special_ids=[2,5];eos_token='<e>';bos_token_id=None
    def encode(self,s,**kw):
        return [ord(c)+20 if c!='\x01' else 2 for c in s.replace('<e>','\x01')]
    def decode(self,a,**kw):return ''.join(chr(i-20) for i in a)
    def apply_chat_template(self,m,tokenize,**kw):
        s='U'+m[0]['content']+'A'+(m[1]['content']+'<e>' if len(m)>1 else '')
        return self.encode(s) if tokenize else s
def main():
    d=read();rs=check(d);rejects=[]
    def reject(f,why):
        try:f()
        except ValueError as err:
            need(str(err)==why,'WRONG_ERROR '+str(err));rejects.append(why);return
        raise RuntimeError('ACCEPTED '+why)
    need(wire(local.run(),True)==wire(json.loads((HERE/'STATIC.json').read_text()),True),'STATIC')
    print('PASS source replay / v2 actions / numerical loss (FP32 vs scalar, 5 negative controls)')
    def mutation(key,mutate,reason):
        before=d[key];d[key]=copy.deepcopy(before);mutate(d[key])
        reject(lambda:panel.panel(d,check(d)['dev']),reason)
        d[key]=before
    mutation('fit',lambda v:v.pop(),'COUNT uid')
    mutation('q',lambda v:v[0].update(I_common=1-v[0]['I_common']),'QUALIFY')
    mutation('train',lambda v:v[0].update(target=[]),'EXP0_PARITY')
    mutation('fit',lambda v:v[0]['new_dialogue'][0].update(begin=3),'SPAN')
    mutation('dev',lambda v:v[0].update(N=[]),'DEV')
    mutation('gold',lambda v:v[0].update(G=[]),'DELTA')
    mutation('queue',lambda v:v[0].update(item=[]),'ITEM')
    mutation('ledger',lambda v:v['accepted'].pop(next(iter(v['accepted']))),'QUEUE')
    # Directly index a flat segment map; do not call the production cut iterator.
    lengths=[x['cap']-320 for x in rs['fit']]
    seen=[0]*309
    for e in range(12):
        seq=list(range(309));random.Random(42+e).shuffle(seq)
        rand=random.Random(1000042+e)
        labels=bytearray()
        for i in range(0,sum(lengths),8192):
            n=min(8192,sum(lengths)-i)
            marker=i//8192
            if n==8192 and rand.random()<.30:
                a=rand.randint(1,8191)
                labels+=bytes([marker])*a+bytes([255])*(n-a)
            else:labels+=bytes([marker])*n
        a=0
        for j in seq:
            b=a+lengths[j]
            seen[j]+=len(set(labels[a:b]))==1
            a=b
    need(seen==packing.geometry(lengths)['per_source'],'DIRECT')
    print('PASS two interval checks + flat per-token oracle, 3708 exposures')
    reject(lambda:packing.geometry([8193]*309),'LENGTH')
    sample=TokenFixture()
    a={'x':{'H':['甲<乙']},'y':[['a','b',None]],'cap':8192,'uid':'dummy'}
    r,t=field.material(a,d,sample)
    need(r['inline'] and r['template_exact'] and t[-1]==2 and t.count(2)==1,'TEMPLATE')
    bad=TokenFixture();bad.decode=lambda *a,**kw:'wrong'
    reject(lambda:field.material(a,d,bad),'ANSWER_DECODE')
    tiny=[dict(a,uid=x['uid'],x={'i':x['uid']}) for x in rs['fit']+rs['dev']]
    # Short synthetic messages avoid real-data leakage into fixture receipts.
    doc,ids=field.records(sample,dict(common='C',full='F'),dict(fit=tiny[:309],dev=tiny[309:]))
    meta=dict(python='3',tokenizers='0.fixture',transformers='0.fixture',numpy='0.fixture',ref='r',doc='d')
    field.validate(doc,rs,meta)
    rep=field.summary(doc,ids)
    need(rep['geometry']['gate'] and rep['decision']=='WAIT_INDEPENDENT_REVIEW','FIXTURE')
    need(rep['noise']['stats']['eos']==3708,'EOS')
    bad=copy.deepcopy(ids);bad[0][-1]=5
    reject(lambda:packing.probes([(x['p'],x['y']) for x in doc[:309]],bad),'CLEAN')
    alt=copy.deepcopy(doc);alt[0]['inline']=False
    need(field.summary(alt)['decision']=='HOLD','HOLD')
    with tempfile.TemporaryDirectory() as name:
        out=Path(name)
        def put(doc=doc,rep=rep):
            for k,v in field.outputs(doc,rep,meta).items():(out/k).write_bytes(v.encode())
        def checkit():field.verify(out,'r','d')
        put();checkit()
        for badrep in [dict(rep,forwards=1),dict(rep,decision='GO'),dict(rep,noise={}),
                       dict(rep,geometry=dict(rep['geometry'],intact=1))]:
            put(rep=badrep);reject(checkit,'REPLAY report.json')
        for k,v,why in [('uid','x','UID'),('part','dev','UID'),('p',8193,'CAP'),('y',0,'SIZE'),('raw','leak','KEYS')]:
            alt=copy.deepcopy(doc);alt[0][k]=v
            put(alt);reject(checkit,why)
        put();(out/'extra').touch()
        reject(checkit,'FILES')
    print('PASS mock tokenizer, split isolation, no-mask, single EOS, HOLD, regenerated manifest')
    print('REJECT',len(rejects),rejects)
    print('NO MODEL / NO REAL TOKENIZER / FORWARDS=0')
if __name__=='__main__':main()
