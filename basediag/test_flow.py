"""CPU integration of the producer and reader with simulated forward calls only."""
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace as NS
from pathlib import Path
from test_cpu import ROOT, TinyTokenizer
import prepare
import check_chain
import run_local as prod
import audit as a

class Row:
    def __getitem__(self,k):
        return self
    def clone(self):
        return self
    def detach(self):
        return self
    def float(self):
        return self
    def cpu(self):
        return self
    def contiguous(self):
        return self
    def numpy(self):
        return self
    def astype(self,_):
        return self
    def tobytes(self):
        return b'fixture'
    def all(self):
        return True
    shape=(1,155136)

class Tokenizer(TinyTokenizer):
    def decode(self,part,**kw):
        return 'x'*len(part)

def fake_run(c,arm,folder):
    eos=151645 if arm=='AR' else 2
    tok=Tokenizer()
    tok.all_special_ids=[eos]
    backend=NS(tokenizer=tok,eos_id=eos,mask_id=5,device='cpu',raw_logits=lambda _:Row())
    modules={'torch':NS(tensor=lambda *_,**kw:None,long=None,isfinite=lambda x:x),
             'gmem.experiment.h_explore_eval_generate':NS(_choose=lambda row,ban,stop:(1.0,stop))}
    with patch.dict('sys.modules',modules):
        return prod.run_one(backend,c,arm,a.MOUNTS[arm],folder)

class Flow(unittest.TestCase):
    def test_full(self):
        with tempfile.TemporaryDirectory() as temp:
            run=Path(temp)
            prepare.main(ROOT,run/'panel')
            records=a.lines(run/'panel/blind.jsonl')
            for arm in a.MOUNTS:
                ar=arm=='AR'
                d=run/'results'/arm
                d.mkdir(parents=True)
                pl=dict(arm=arm,rows=[prod.canvas(Tokenizer(),r,ar) for r in records],
                        eos=151645 if ar else 2,special=[151645] if ar else [2,5])
                prod.publish(d/'plan.json',pl)
            proof=run/'proof'
            proof.mkdir()
            prod.publish(proof/'panel.json',a.inspect_results(ROOT,run,'panel'))
            prod.publish(proof/'assets.json',dict(stage='assets',verified_assets={k:[None,v] for k,v in a.MOUNTS.items()}))
            def fake_claim(stage,stats):
                prod.publish(proof/(stage+'.json'),dict(stats,mode='LOCAL_CPU'))
                check_chain.verify(run,stage)
            fake_claim('plan',a.inspect_results(ROOT,run,'plan'))
            for phase in ['pilot','rest']:
                for arm in a.MOUNTS:
                    d=run/'results'/arm
                    cases=a.read(d/'plan.json')['rows']
                    jobs=[c for c in cases if (c['id'] in prod.PILOT)==(phase=='pilot')]
                    for c in jobs:
                        obj=fake_run(c,arm,run/'rows'/arm/c['id'])
                        obj['wall']=1
                        prod.publish(d/(c['id']+'.json'),obj)
                    prod.publish(d/(phase+'-session.json'),dict(ids=[c['id'] for c in jobs],
                        start=1,end=2,mount=a.MOUNTS[arm],peak_bytes=1,device='0'))
                stage='pilot' if phase=='pilot' else 'final'
                stats=a.inspect_results(ROOT,run,stage)
                fake_claim(stage,stats)
                for values in stats['arms'].values():
                    self.assertEqual((values['requests'],values['slots']),
                                     (4,5) if phase=='pilot' else (87,123))
                if phase=='pilot':
                    first=cases[0]
                    obj=a.read(d/(first['id']+'.json'))
                    with self.assertRaisesRegex(a.Reject,'ROW_SHAPE'):
                        a.verify_one(obj,arm,first,[151645],Tokenizer(),run/'rows'/arm/first['id'])
                    obj['texts'][0]='fake'
                    with self.assertRaisesRegex(a.Reject,'DECODE'):
                        a.verify_one(obj,arm,first,[151645],Tokenizer())
                    z=run/'results/TRI'/(first['id']+'.json')
                    for key,rule in [('canvas','BIND'),('mount','MOUNT'),('trace','AFTER')]:
                        obj=a.read(z)
                        if key=='trace':
                            obj[key][1]['z_sha256']='1'*64
                        else:
                            obj[key]='fake'
                        with self.assertRaisesRegex(a.Reject,rule):
                            a.verify_one(obj,'TRI',first,[2,5])
                    new=d/'foreign.json'
                    prod.publish(new,{})
                    with self.assertRaisesRegex(a.Reject,'EXTRA_OR_MISSING'):
                        a.inspect_results(ROOT,run,'pilot')
                    new.unlink()
            self.assertEqual(stats['arms']['TRI']['forwards'],5568)
            self.assertEqual(stats['arms']['BASE']['forwards'],5568)
            orig=a.read(proof/'pilot.json')
            orig['arms']['BASE']['files']['plan.json']='0'*64
            (proof/'pilot.json').write_bytes(prod.encode(orig))
            with self.assertRaisesRegex(a.Reject,'MODIFIED_AFTER'):
                check_chain.verify(run,'final')

if __name__=='__main__':
    unittest.main(verbosity=2)
