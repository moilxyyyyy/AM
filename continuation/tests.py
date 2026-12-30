"""No model calls. Real historical inputs, constructed continuation scores."""
from pathlib import Path
import sys,copy,tempfile,json,subprocess,os,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from source import load,need,stamp,encode,sha,digest,STAGES,HERE,visible,MOUNT,ROOT
import site_run as site
import verify as v
import score as sc
from engine import produce

REF='a'*40
DOC='b'*40


def simulate(rows,merge=False):
    memo={tuple(visible(r['N'][0])):r['N'][1] for r in rows}
    def decode(ids):
        return memo.get(tuple(ids),' '.join(map(str,ids)))
    def fake(r,tag,x):
        order=[q for q,b in enumerate(x) if b==5]
        if merge:order.reverse()
        rank=[]
        for n,q in enumerate(order):
            w=2 if merge or q==8 else (300 if tag.startswith('E') else 301)
            rank.append([q,w,float(n/5).hex(),'d'*64,1. if w==2 else 0.,300 if w==2 else w,0. if w==2 else 2.])
        return dict(id=r['id'],tag=tag,state=stamp(r['prefix']+x),rank=rank)
    return [produce(r,fake,decode) for r in rows],decode


def fixture(d,items,mutate=lambda b:None,ref=REF,doc=DOC):
    d.mkdir()
    blocks=[dict(stage=s,device=0,gpu='a'*64,name='NVIDIA A100-SXM4-80GB',layers=224,
                 mount=MOUNT,exit_mount=MOUNT,peak=100,records=copy.deepcopy(z))
            for s,z in zip(STAGES,[items[:4],items[4:]])]
    mutate(blocks)
    group=[]
    for k,b in enumerate(blocks):
        b.setdefault('forwards',sum(len(r['fresh']) for r in b['records']))
        group.extend(b['records'])
        (d/(STAGES[k]+'.json')).write_bytes(encode(b)+b'\n')
        (d/(STAGES[k]+'.lock')).write_bytes(encode(v.lock(d,k,ref,doc,group))+b'\n')
    (d/'MANIFEST.sha256').write_bytes(v.manifest(d))


def vote(card):
    return dict(binding=card['binding'],fact='no',focus='none',atoms=[False]*3,value='',reason='fixture',
                **{k:k in ('omission','fragment') for k in sc.FLAGS})


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=load()[0]
        cls.items,decode=simulate(cls.rows)
        cls.decode=staticmethod(decode)

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d=Path(tmp.name)

    def test_two_extremes(self):
        for merge,budget,lines in [(False,664,7682),(True,598,6923)]:
            items,decode=simulate(self.rows,merge)
            d=self.d/str(merge)
            fixture(d,items)
            v.verify(d,REF,DOC,self.rows,decode=decode)
            names=[y['tag'][0] for x in items for y in x['fresh']]
            n=sum(len(y['rank']) for x in items for y in x['fresh'])
            print('CPU fixture merge',merge,'E/T/rows',names.count('E'),names.count('T'),n)
            self.assertEqual((len(names),names.count('E'),n),(budget,598,lines))
            self.assertEqual(sum('T' in x['paths'] for x in items),25)
            self.assertEqual(sum(x['paths'].get('E',[])==[] for x in items),21)
            self.assertEqual(sum(x['paths']['T'][2][0]=='FD' and x['paths']['E'][2][0]=='FD'
                                 for x in items if 'T' in x['paths']),22)
            self.assertEqual(sum(x['paths']['E'][2][0]=='E42' for x in items if x['paths']),4)
            self.assertEqual(sum(x['paths']['T'][3][0]=='E43' for x in items if 'T' in x['paths']),25 if merge else 22)

    def test_cold_and_seal(self):
        d=self.d/'mock'
        fixture(d,self.items)
        (self.d/'verify.py').write_text('raise ValueError("shadow")')
        def call(script,*args):
            return subprocess.run([sys.executable,'-IB',str(HERE/script),*args],cwd=self.d,
               capture_output=True,text=True,env=dict(os.environ,PYTHONPATH=str(self.d),CUDA_VISIBLE_DEVICES=''))
        args=[str(d),REF,DOC]
        self.assertIn('664',call('verify.py',*args).stdout)
        a=call('score.py','reading',*args,'cards')
        self.assertEqual(a.returncode,0,a.stderr)
        cards=list(map(json.loads,(self.d/'cards').read_bytes().splitlines()))
        self.assertTrue(all(not set(z)&{'arm','placement','f','merge42','id'} for z in cards))
        h=self.d/'labels'
        h.write_bytes(b''.join(encode(vote(z))+b'\n' for z in cards))
        self.assertIn('SEAL',call('score.py','score',*args,'bad',str(h),'1'*64).stderr)
        a=call('score.py','score',*args,'out',str(h),digest(h))
        self.assertEqual(a.returncode,0,a.stderr)
        out=json.loads((self.d/'out').read_bytes())
        self.assertEqual(out['decision'],'STOP_EXPANSION')
        self.assertEqual(len(out['rows']),48)
        self.assertEqual(out['primary']['strict']['totals'],[0,0])
        self.assertEqual(len(out['primary']['units']['sources']),12)

    def test_resealed(self):
        def change(a):return lambda b:a(b[0]['records'][0])
        def duplicate(x):x['fresh'].append(x['fresh'][0])
        cases=[
          ('PAIR',lambda b:b[1]['records'].reverse()),
          ('COUNT',lambda b:b[1].update(forwards=0)),
          ('MOUNT',lambda b:b[0].update(exit_mount='9'*64)),
          ('DEVICE',lambda b:b[1].update(device=1)),
          ('ARMS',change(lambda x:x['paths'].pop('T'))),
          ('STEP',change(lambda x:x['paths']['E'][0].__setitem__(1,24))),
          ('STEP',change(lambda x:x['paths']['T'][1].__setitem__(2,7257))),
          ('STEP',change(lambda x:x['paths']['E'][2].__setitem__(0,'F'))),
          ('STEP',change(lambda x:x['paths']['T'][3].__setitem__(0,'T43'))),
          ('STATE',change(lambda x:x['fresh'][0].update(state='b'*64))),
          ('MISSING',change(lambda x:x['fresh'].pop())),
          ('DUPLICATE',change(duplicate)),
          ('FREE',change(lambda x:x['fresh'][0]['rank'].pop())),
          ('ORDER',change(lambda x:x['fresh'][0]['rank'].reverse())),
          ('WINNER',change(lambda x:x['fresh'][0]['rank'][0].__setitem__(1,2))),
          ('TERMINAL',change(lambda x:x['E'][0].__setitem__(95,7))),
          ('ALIAS',lambda b:b[0]['records'][2]['T'].__setitem__(1,'changed')),
          ('DECODE',change(lambda x:x['E'].__setitem__(1,'changed')))]
        for j,(code,mut) in enumerate(cases):
            with self.subTest(j=j,code=code):
                d=self.d/str(j)
                fixture(d,self.items,mut)
                with self.assertRaisesRegex(ValueError,'^'+code+'$'):
                    v.verify(d,REF,DOC,self.rows,decode=self.decode)
                print('REJECT',j+1,code)

    def test_before_forward(self):
        b=site.Budget(self.d,self.d,lambda x:self.fail('called'),None)
        r=self.rows[0]
        self.assertRaisesRegex(ValueError,'LIVE',b,r,'T43',r['cache']['F'][0])
        b.seen=set(range(111))
        self.assertRaisesRegex(ValueError,'BUDGET',b,r,'E43',r['cache']['F'][0])
        b.stage=1
        b.seen=set(range(664))
        self.assertRaisesRegex(ValueError,'BUDGET',b,r,'E43',r['cache']['F'][0])
        self.assertRaisesRegex(ValueError,'ABSOLUTE',site.local_files,Path('x'))
        self.assertRaisesRegex(ValueError,'ASSIGNMENT',site.select,'-1')

    def test_ledger_and_entry(self):
        with tempfile.TemporaryDirectory(dir=self.d) as tmp:
            log=Path(tmp)
            for j,m in enumerate([m for r in self.items[:4] for m in r['fresh']],1):
                (log/('%03d'%j)).write_bytes(encode([m['id'],m['tag'],m['state']]))
            site.ledger(log,self.items[:4])
            (log/'001').write_bytes((log/'002').read_bytes())
            self.assertRaisesRegex(ValueError,'LEDGER',site.ledger,log,self.items[:4])
        # Exercise the real isolated entry in a deliberately invalid offline environment.
        (self.d/'runtime.py').write_text('raise ValueError("shadow")')
        proc=subprocess.run([sys.executable,'-IB',str(HERE/'site_run.py')],cwd=self.d,
            capture_output=True,text=True,env=dict(os.environ,PYTHONPATH=str(self.d),CUDA_VISIBLE_DEVICES='',
            HF_HUB_OFFLINE='0',A=str(self.d),W=str(self.d/'never'),REF=REF,DOC=DOC,TASK_SHA='0'*64))
        self.assertIn('ValueError: ENV',proc.stderr)
        self.assertFalse((self.d/'never').exists())

    def test_votes(self):
        cards=sc.sheet(self.rows,self.items)
        z=vote(cards[0])
        self.assertRaisesRegex(ValueError,'WRONG',sc.validate,dict(z,fact='yes'),cards[0]['output'])
        self.assertRaisesRegex(ValueError,'VOTES',sc.score,self.rows,self.items,[vote(x) for x in cards[:-1]])
        y=dict(z,fact='yes',value='ok',atoms=[True]*3,focus='target',omission=False,fragment=False)
        sc.validate(y,'ok')
        self.assertRaisesRegex(ValueError,'YES',sc.validate,dict(y,stale=True),'ok')
        self.assertRaisesRegex(ValueError,'VALUE',sc.validate,dict(y,value='ok!'),'ok')

    def test_T_cannot_drive_decision(self):
        cards=sc.sheet(self.rows,self.items)
        labels=[vote(z) for z in cards]
        baseline=sc.score(self.rows,self.items,labels)
        i=1
        x=self.items[i]
        self.assertNotEqual(x['E'][1],x['T'][1])
        selected=sc.case(x['id'],x['T'][1])
        # A diagnostic-only strict answer must not change the E-N table.
        for z in labels:
            if z['binding']==selected:
                z.update(fact='yes',focus='target',plain=True,value=x['T'][1],
                         omission=False,fragment=False,atoms=[True]*3)
        alt=sc.score(self.rows,self.items,labels)
        self.assertEqual(alt['primary'],baseline['primary'])
        self.assertEqual(alt['decision'],baseline['decision'])
        self.assertEqual(alt['auxiliary_T_minus_N']['strict']['net'],1)

    def test_decision_and_weights(self):
        def stat(v):return sc.stat([(j//4,0,x) for j,x in enumerate(v+[0]*(48-len(v)))])
        pos=stat([1,1,0,0,1,1,0,0,1,0,0,0,1])
        passing=dict(useful=pos,units=pos,strict=pos,**{k:stat([]) for k in sc.HARM})
        self.assertEqual(sc.route(passing),'REPLICATE_ONLY')
        self.assertEqual(sc.route(dict(passing,invented=stat([1]))),'HOLD_ERROR')
        self.assertEqual(sc.route(dict(passing,strict=stat([1]*4))),'HOLD_FACT')
        self.assertEqual(sc.route(dict(passing,useful=stat([1]*6))),'STOP_EXPANSION')
        self.assertEqual(sc.route(dict(passing,units=stat([1]))),'STOP_EXPANSION')
        self.assertEqual(sc.stat([(1,0,1),(1,0,1),(2,0,0)])['mean'],.5)


if __name__=='__main__':
    unittest.main(verbosity=2)
