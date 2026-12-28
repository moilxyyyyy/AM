"""Run directly from any working directory. No model, no writes to source artifacts."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
import numpy as np
import audit as a
import prepare
import run_local as prod

ROOT=Path(__file__).resolve().parents[1]
D=ROOT/a.V/'pred/TRI'

def mutation(fn, rule, call):
    try:
        call(fn())
    except a.Reject as exc:
        if str(exc)==rule:
            return
        raise
    raise AssertionError('accepted '+rule)

class Historical(unittest.TestCase):
    def test_real_57(self):
        d=[]
        rows=slots=0
        for i in range(1,58):
            f=D/('%03d'%i)
            raw=a.read(f/'raw.json')
            trace=a.lines(f/'trace.jsonl')
            receipt=a.read(f/'receipt.json')
            d.extend(a.digest(f/n) for n in ('raw.json','receipt.json','trace.jsonl'))
            self.assertEqual([receipt['raw_sha256'],receipt['trace_sha256']],[d[-3],d[-1]])
            self.assertEqual(raw['adapter_digest'],a.MOUNTS['TRI'])
            self.assertEqual(raw['input_sha256'],trace[0]['x_sha256'])
            self.assertEqual(raw['seq'],i)
            slots+=len(raw['slots'])
            rows+=a.diffusion(raw['slot_positions'],trace,[s['token_ids'] for s in raw['slots']],{5})
        self.assertEqual(hashlib.sha256(''.join(d).encode()).hexdigest(),'32f504f0927ce3fc2ee8475266bfb83293ec73dc1f5cbedc23dcd63a1c33620d')
        self.assertEqual((slots,rows),(119,3648))

    def test_real_replay_mutations(self):
        def check(t):
            r=a.read(D/'001/raw.json')
            a.diffusion(r['slot_positions'],t,[s['token_ids'] for s in r['slots']],{5})
        for rule,edit in [
                ('ROUNDS',lambda t:t.pop()),
                ('CHAIN',lambda t:t[12].update(x_sha256='a'*64)),
                ('POSITIONS',lambda t:t[3]['rank'].pop()),
                ('TOKEN',lambda t:t[4]['rank'][-1].__setitem__(1,5)),
                ('ENTROPY',lambda t:t[1]['rank'][0].__setitem__(2,'nan')),
                ('ORDER',lambda t:t[0]['rank'].reverse()),
                ('COMMIT',lambda t:t[11]['commits'][0].__setitem__(1,999999)),
                ('ROUND',lambda t:t[9].update(t=4))]:
            with self.subTest(rule=rule):
                t=a.lines(D/'001/trace.jsonl')
                edit(t)
                mutation(lambda:t,rule,check)
        raw=a.read(D/'001/raw.json')
        toks=[s['token_ids'] for s in raw['slots']]
        toks[1][-1]=400
        mutation(lambda:toks,'TERMINAL',lambda z:a.diffusion(raw['slot_positions'],a.lines(D/'001/trace.jsonl'),z,{5}))

    def test_ar_reconstructed_prefix(self):
        p=ROOT/a.B/'pred/raw/AR.jsonl'
        self.assertEqual(a.digest(p),'6872025376517d7d3234b4048e9f1cf6e27a489b0036f911bf7f07b347bb2eb4')
        count=0
        for r in a.lines(p):
            tokens=[z['token_ids'] for z in r['slots']]
            c=dict(prefix=[17],headers=[[55+i] for i in range(len(tokens))])
            trace=[]
            x=list(c['prefix'])
            for j,y in enumerate(tokens):
                x.extend(c['headers'][j])
                for k,v in enumerate(y):
                    trace.append([j,k,prod.stamp(x),v,'0x0.0p+0','e'*64 if not k else None])
                    x.append(v)
            count+=a.ar_replay(c,trace,tokens,set())
        self.assertEqual(count,3735)
        trace[2][2]='a'*64
        mutation(lambda:trace,'AR_PREFIX',lambda t:a.ar_replay(c,t,tokens,set()))
        tokens[0][1]=151645
        mutation(lambda:tokens,'AR_END',lambda v:a.ar_replay(c,trace,v,set()))

class TinyTokenizer:
    eos_token_id=2
    all_special_ids=[2,5]
    def encode(self,s,**kwargs):
        return [n+7 for n in list(s.encode()[:350])+list(hashlib.sha256(s.encode()).digest())]
    def __call__(self,s,**kwargs):
        return dict(input_ids=self.encode(s))
    def apply_chat_template(self,items,tokenize=True,**kwargs):
        s=items[0]['content']+'!'
        return self.encode(s) if tokenize else s

class Panel(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.out=Path(self.temp.name)/'panel'
        prepare.main(ROOT,self.out)
        self.cases=a.panel(ROOT,self.out)
    def test_pairing(self):
        self.assertEqual(len(self.cases),87)
        self.assertEqual(sum(r[0]['n'] for r in self.cases.values()),123)
        self.assertEqual({r for r,(_,i,z) in self.cases.items() if (i,z) in {(4,'AB'),(4,'L0'),(49,'U'),(49,'F0')}},prod.PILOT)
        self.assertEqual(len({x[1] for x in self.cases.values()}),13)
        self.assertEqual(sum(x[1]==49 for x in self.cases.values()),3)

    def test_real_panel_mutations(self):
        for code,edit in [
            ('STIMULI',lambda r:r[0].update(content=r[0]['content'].replace('berry preferences','hates blackberries'))),
            ('VIEW',lambda r:r[2].update(content=r[0]['content'])),
            ('BOUNDARY',lambda r:r[0].update(G=['leak'])),
            ('N',lambda r:r[4].update(n=1)),
            ('COVERAGE',lambda r:r.pop()),
            ('COVERAGE',lambda r:r.__setitem__(1,r[0])),
            ('CUE_COUNT',lambda r:r[6].update(content=r[4]['content']))]:
            with self.subTest(code=code):
                p=self.out/'blind.jsonl'
                b=p.read_bytes()
                data=a.lines(p)
                edit(data)
                p.write_bytes(b''.join(prod.encode(r)+b'\n' for r in data))
                mutation(lambda:self.out,code,lambda d:a.panel(ROOT,d))
                p.write_bytes(b)
        key=self.out/'key.jsonl'
        key.write_bytes(key.read_bytes().replace(b'"L0"',b'"L1"',1))
        mutation(lambda:self.out,'MAPPING',lambda d:a.panel(ROOT,d))

    def test_canvas(self):
        tok=TinyTokenizer()
        pl=dict(arm='TRI',special=[2,5],eos=2,rows=[prod.canvas(tok,x[0],False) for x in self.cases.values()])
        inspect=lambda p:a.validate_plan(p,'TRI',self.cases,tok)
        inspect(pl)
        row=pl['rows'][1]
        row['prefix'][3]+=1
        mutation(lambda:pl,'RENDER',inspect)
        row['prefix'][3]-=1
        row['headers'][0][1]=5
        mutation(lambda:pl,'MASK_INPUT',inspect)
        row['headers'][0][1]=7
        mutation(lambda:pl,'HEADER',inspect)
        row['prefix']+=[9]*8192
        mutation(lambda:pl,'LENGTH',inspect)
    def test_bad_evidence(self):
        mutation(lambda:'{"id":0,"id":1}','DUP_KEY',a.parse)
        mutation(lambda:{},'RAW_FIELDS',lambda r:a.verify_one(r,'BASE',{},[]))
        with self.assertRaises(AssertionError):
            mutation(lambda:{},'RAW_FIELDS',lambda _:True)

    def test_held_row(self):
        f=self.out/'row'
        x=np.zeros(155136,dtype='<f4')
        x[5]=20
        x[2]=1
        x.tofile(f)
        ent=float(np.log(len(x)-2+np.e)-np.e/(len(x)-2+np.e)).hex()
        h=a.digest(f)
        a.row_test(f,h,2,ent,{5},len(x))
        mutation(lambda:0.0.hex(),'ROW_ENTROPY',lambda e:a.row_test(f,h,2,e,{5},len(x)))
        x[3]=4
        x.tofile(f)
        mutation(lambda:h,'ROW_SHA',lambda z:a.row_test(f,z,2,ent,{5},len(x)))
        mutation(lambda:a.digest(f),'ROW_ARGMAX',lambda z:a.row_test(f,z,2,ent,{5},len(x)))

if __name__=='__main__':
    unittest.main(verbosity=2)
