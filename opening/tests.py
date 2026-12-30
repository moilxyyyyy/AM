"""Historical ranks, constructed counterfactual metadata, independent CPU spot checks."""
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import copy
import json
import math
import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
import panel as p
import check as c
import runtime as run
import review

REF='a'*40
DOC='b'*40


def fake(spec):
    r,t,y,n=spec
    off=len(r['prefix'])
    old=r['trace'][(n or 40)-1]
    rank=[]
    if n:
        for q,w,h in old['rank']:
            score=[1.,7,0.] if w==2 else [0.,w,1.]
            rank.append([q-off,w,h,old['row'] if not rank else 'd'*64,*score])
    else:
        for q,w in enumerate(y):
            if w==5:
                rank.append([q,17,(1.+q/100).hex(),'e'*64,0.,17,2.])
    return dict(id=r['id'],tag=t,state=p.stamp(r['prefix']+y),rank=rank)


def fixture(folder,records,mutate=lambda x:None):
    folder.mkdir()
    blocks=[]
    lo=0
    for tag,hi in zip(p.STAGES,c.LIMIT,strict=True):
        blocks.append(dict(stage=tag,gpu='f'*64,device=1,name='NVIDIA A100-SXM4-80GB',
                           mount=p.MOUNT,exit_mount=p.MOUNT,layers=224,peak=10,forwards=hi-lo,
                           records=copy.deepcopy(records[lo:hi])))
        lo=hi
    mutate(blocks)
    for k,s in enumerate(p.STAGES):
        run.publish(folder/(s+'.json'),p.encode(blocks[k])+b'\n')
        run.publish(folder/(s+'.lock'),p.encode(c.lock(folder,k,REF,DOC))+b'\n')
    run.publish(folder/'MANIFEST.sha256',c.manifest(folder,[v.name for v in folder.iterdir()]))


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=p.inputs()[0]
        cls.specs=c.reference(cls.rows)
        cls.records=list(map(fake,cls.specs))

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def test_rebuild_and_budget(self):
        jobs=[j for batch in p.jobs(self.rows) for j in batch]
        self.assertEqual(len(jobs),210)
        self.assertEqual(sum(s.count(5) for _,_,s in jobs),4224)
        for i,((r,t,y),spec) in enumerate(zip(jobs,self.specs,strict=True),1):
            x=r['prefix']+y
            self.assertEqual(run.once(self.root,i,r['id'],t,x,spec,lambda a:a),spec[0]['prefix']+spec[2])
        r,t,y=jobs[-1]
        self.assertRaises(FileExistsError,run.once,self.root,210,r['id'],t,x,spec,lambda a:a)
        self.assertRaisesRegex(ValueError,'BEFORE',run.once,self.root,211,r['id'],t,x,spec,lambda a:a)
        self.assertRaisesRegex(ValueError,'BEFORE',run.once,self.root,210,r['id'],t,x[:-1]+[5],spec,lambda a:a)

    def test_eligibility_and_guards(self):
        r=copy.deepcopy(self.rows[0])
        r['trace'][37]['rank'][-1][2]='0x1.0p+1'
        next(z for z in r['trace'][37]['rank'] if z[0]==len(r['prefix']))[1]=7257
        self.assertEqual(list(p.build(r)),['X'])
        self.assertRaisesRegex(ValueError,'STABILITY',c.reference,[r]+self.rows[1:])
        r=copy.deepcopy(self.rows[0])
        r['prefix'][140]+=1
        self.assertRaisesRegex(ValueError,'X',p.build,r)
        r=copy.deepcopy(self.rows[0])
        r['trace'][48]['commits'][0][0]+=1
        self.assertRaisesRegex(ValueError,'ADVANCE',p.build,r)
        self.assertRaisesRegex(ValueError,'BIND',c.reference,self.rows[::-1])

    def test_public_cold_cli_and_review(self):
        d=self.root/'mock'
        fixture(d,self.records)
        env=dict(os.environ,PYTHONPATH=str(self.root),CUDA_VISIBLE_DEVICES='')
        (self.root/'panel.py').write_text('raise RuntimeError("SHADOW")')
        def call(f):
            return subprocess.check_output([sys.executable,'-IB',str(HERE/f),str(d),REF,DOC],
                                            cwd=self.root,env=env,text=True)
        self.assertIn('4224',call('check.py'))
        report=json.loads(call('review.py'))
        self.assertFalse(report['phase2_authorized'])
        self.assertEqual(len(report['triggered']),27)
        # Direct per-position arithmetic with no production grouping code.
        vals={}
        for k in range(48,210,6):
            a,b=self.records[k],self.records[k+2]
            src=self.specs[k][0]['seq']
            diff=sum(sign*(z[4]-z[6]) for rec,sign in [(b,1),(a,-1)] for z in rec['rank'] if 1<=z[0]<=7)
            vals.setdefault(src,[]).append(diff/7)
        self.assertAlmostEqual(report['summary']['primary_g']['mean'],sum(sum(v)/len(v) for v in vals.values())/10)
        self.assertRaisesRegex(ValueError,'LOCK',c.verify,d,DOC,DOC,self.specs)
        (d/'extra').write_text('unexpected')
        self.assertRaisesRegex(ValueError,'SCOPE',c.verify,d,REF,DOC,self.specs)

    def test_mutations_with_fresh_locks(self):
        cases=[
          ('PAIR',lambda z:z[0]['records'].reverse()),
          ('STATE',lambda z:z[1]['records'][2].update(state=z[1]['records'][1]['state'])),
          ('STATE',lambda z:z[1]['records'][5].update(state=z[1]['records'][4]['state'])),
          ('HISTORY',lambda z:z[0]['records'][0]['rank'][0].__setitem__(3,'a'*64)),
          ('FREE',lambda z:z[2]['records'][1]['rank'].pop()),
          ('ORDER',lambda z:z[0]['records'][2]['rank'].reverse()),
          ('WINNER',lambda z:z[1]['records'][1]['rank'][0].__setitem__(1,2)),
          ('ROW',lambda z:z[1]['records'][2]['rank'][1].__setitem__(5,5)),
          ('SCORE',lambda z:z[2]['records'][2]['rank'][1].__setitem__(4,1e99)),
          ('MOUNT',lambda z:z[1].update(exit_mount='1'*64)),
          ('DEVICE',lambda z:z[2].update(device=0)),
          ('COUNT',lambda z:z[2].update(forwards=139)),
          ('COUNT',lambda z:z[2]['records'].pop()),
          ('FORMAT',lambda z:z[0].update(unapproved='log')),
          ('PAIR',lambda z:z[2]['records'][1].update(tag='FD'))]
        for j,(reason,mut) in enumerate(cases):
            with self.subTest(j=j,reason=reason):
                d=self.root/str(j)
                fixture(d,self.records,mut)
                with self.assertRaisesRegex(ValueError,'^'+reason+'$'):
                    c.verify(d,REF,DOC,self.specs)
                print('REJECT',j+1,reason)

    def test_private_full_width_and_real_measure(self):
        a=np.full(p.WIDTH,-1000.,np.float32)
        a[[0,1,5,6]]=100.
        a[[2,8]]=0.
        h=math.log(2.)
        item,raw=run.snapshot(a,0,h,2)
        c.private_row(raw,item)
        self.assertEqual(item[5],8)
        for n,v,reason in [(1,8,'ARGMAX'),(2,(h+0.1).hex(),'ENTROPY'),(4,1.,'EOS_SCORE'),
                           (5,9,'BEST_OTHER'),(6,8.,'BEST_OTHER')]:
            b=item.copy()
            b[n]=v
            self.assertRaisesRegex(ValueError,reason,c.private_row,raw,b)
        self.assertRaisesRegex(ValueError,'PRIVATE_SHA',c.private_row,raw[:-4],item)
        class Mock:
            shape=(96,p.WIDTH)
            def __getitem__(self,q):return self
            def detach(self):return self
            def float(self):return self
            def cpu(self):return self
            def numpy(self):return a
        r={'prefix':[],'id':'fixture'}
        slot=[5]*4+[2]*92
        rec=run.measure(r,'far',slot,Mock(),lambda *args:(h,2),self.root)
        c.record(rec,(r,'far',slot,None),self.root)
        a[77]=np.nan
        self.assertRaisesRegex(ValueError,'LOGITS',run.snapshot,a,0,h,2)

    def test_hardware_scope(self):
        def query(cmd,text):
            i=cmd[2]
            return 'GPU-'+'0'*36+', NVIDIA A100, '+{'1':'1','3':'2','4':'0'}[i]
        self.assertEqual(run.select('1,3,4',query)[:2],(2,3))
        self.assertEqual(run.select('1',query)[0],1)
        self.assertRaisesRegex(ValueError,'NO_ASSIGNED',run.select,'4',query)
        self.assertRaisesRegex(ValueError,'ASSIGNMENT',run.select,'0,-1',query)
        self.assertRaisesRegex(ValueError,'ABSOLUTE',run.local_files,Path('relative'))
        with patch.dict(os.environ,dict(A=str(self.root),W=str(self.root/'wrong'),R=str(p.ROOT),
               TASK_SHA='f'*64,DOC=DOC,REF=REF,CUDA_VISIBLE_DEVICES='',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')):
            with patch.object(sys,'version_info',(3,11)):
                self.assertRaisesRegex(ValueError,'PATH',run.main)

    def test_gate(self):
        def score(a,n=1):
            return review.gate({'primary_g':review.summary(enumerate(a)),'primary_n':{'mean':n}})
        self.assertEqual(score([-.625]*8+[0]*2),'REVIEW_FOR_DISCUSSION_ONLY')
        self.assertEqual(score([-.62]*8+[0]*2),'HOLD')
        self.assertEqual(score([-1]*7+[0]*3),'HOLD')
        self.assertEqual(score([-1]*10,0),'HOLD')
        self.assertEqual(score([-10]+[-.1]*7+[1,1]),'HOLD')
        self.assertEqual(review.summary([(1,0),(1,0),(2,1)])['mean'],.5)


if __name__=='__main__':
    unittest.main(verbosity=2)
