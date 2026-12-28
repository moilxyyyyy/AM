"""Offline checks. Uses real prior outputs, plus clearly separate synthetic fixtures."""
import copy, hashlib, json, tempfile, unittest, contextlib, io, os
from pathlib import Path
from types import SimpleNamespace as NS
import numpy as np
import verify as z
from verify import OLD,MOUNTS,read,lines,v
import worker,build,analysis_cpu,stage
from test_flow import fake_run
from unittest.mock import patch
from export import export

def save(p,x):
    p.write_text(json.dumps(x,ensure_ascii=False)+'\n')

class Codec:
    def encode(self,s,**kw):
        return [i+10 for i in s.encode()]
    def decode(self,x,**kw):
        return bytes(i-10 for i in x).decode()
    def __call__(self,s,**kw):
        return {'input_ids':self.encode(s)}
    def apply_chat_template(self,x,tokenize=True,**kw):
        s=x[0]['content']+'\n'
        return self.encode(s) if tokenize else s

def plan(phase,arm,records):
    old=read(OLD/'results'/arm/'plan.json')
    prev={c['id']:c for c in old['rows']}
    cs=[]
    for r in records:
        if phase=='free' and r['id'] in prev:
            c=prev[r['id']]
        else:
            c=worker.prepare(Codec(),r,arm=='AR',phase)
        cs.append(c)
    return dict(old,rows=cs)

def real(arm):
    rid=next(u['id'] for u in lines(OLD/'panel/key.jsonl') if u['case']=='L0' and u['seq']==42)
    p=read(OLD/'results'/arm/'plan.json')
    c=next(r for r in p['rows'] if r['id']==rid)
    return read(OLD/'results'/arm/(rid+'.json')),p,c

class Tests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp=Path(temp.name)

    def mutate(self,obj,edit,validate,rule):
        x=copy.deepcopy(obj)
        edit(x)
        self.assertNotEqual(x,obj)
        with self.assertRaises(v.Reject) as e:
            validate(x)
        self.assertEqual(str(e.exception),rule)

    def panels(self,phase):
        p=self.tmp/phase/'panel'
        with contextlib.redirect_stdout(io.StringIO()):
            build.write(phase,p)
        return z.panel(p,phase)

    def test_01_real_parent_and_no_candidates(self):
        original=Path.open
        def forbidden(p,*a,**kw):
            if p.name=='items.tsv':
                raise AssertionError('opened items')
            return original(p,*a,**kw)
        with patch.object(Path,'open',forbidden):
            b,k=self.panels('free')
        self.assertEqual(len(b),48)
        for x in range(0,48,2):
            self.assertEqual(sorted(b[x]['content'].splitlines()),sorted(b[x+1]['content'].splitlines()))
            self.assertNotIn('OPTIONS\n',b[x+1]['content'])

    def test_02_prompt_leak(self):
        b,k=self.panels('free')
        d=self.tmp/'free/panel'
        b[1]['content']+='\nUser dislikes blackberries.'
        (d/'blind.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in b))
        with self.assertRaisesRegex(v.Reject,'MOVE_ONLY'):
            z.panel(d,'free')

    def test_03_counterbalance(self):
        b,k=self.panels('choice')
        for j in range(0,400,4):
            self.assertEqual(sorted(x['answer'] for x in k[j:j+4]),list(range(4)))
            for slot in range(4):
                self.assertEqual(sorted(x['order'][slot] for x in k[j:j+4]),list(range(4)))
        for n in range(0,384,16):
            for t in range(n,n+4):
                x,y=[b[t+j]['content'].splitlines() for j in (4,8)]
                self.assertEqual(sum(p!=q for p,q in zip(x,y,strict=True)),1)

    def test_04_key_tampering(self):
        b,k=self.panels('choice')
        k[3]['answer']=(k[3]['answer']+1)%4
        d=self.tmp/'choice/panel'
        (d/'key.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in k))
        with self.assertRaisesRegex(v.Reject,'ANSWER'):
            z.panel(d,'choice')

    def test_05_template_and_position(self):
        b,k=self.panels('choice')
        for arm in MOUNTS:
            p=plan('choice',arm,b)
            check=lambda obj:z.choices(obj,arm,b,Codec())
            check(p)
            self.mutate(p,lambda obj:obj['rows'][0]['x'].__setitem__(-1,13),check,
                        'RENDER_CHOICE' if arm=='AR' else 'ANSWER_POS')
            self.mutate(p,lambda obj:obj['rows'][10]['letters'].reverse(),check,'LETTER')

    def test_06_float_boundary(self):
        for arm in MOUNTS:
            cap=152064 if arm=='AR' else 155136
            c={'id':'probe','letters':[31,32,33,34],'x':[10]}
            a=np.zeros(cap,dtype='<f4')
            a[32:35]=[8,3,-1]
            d=self.tmp/arm
            r=worker.decision(c,a,arm,MOUNTS[arm],d);r['wall']=1
            check=lambda x:z.response(x,c,arm,d)
            check(r)
            self.mutate(r,lambda x:x.update(winner=0),check,'DECISION')
            self.mutate(r,lambda x:x.update(ties=2),check,'DECISION')
            self.mutate(r,lambda x:x['scores'].__setitem__(0,0.75),check,'FLOATS')
            self.mutate(r,lambda x:x.update(row='0'*64),check,'ROW_DIGEST')
            a[129]=np.nan
            a.tofile(d/'1.f32')
            self.mutate(r,lambda x:x.update(row=v.digest(d/'1.f32')),check,'FLOATS')
            with self.assertRaisesRegex(RuntimeError,'ROW'):
                worker.decision(c,a,arm,MOUNTS[arm],self.tmp/'bad')

    def test_07_real_step_mutations(self):
        for arm in MOUNTS:
            r,p,c=real(arm)
            check=lambda obj:v.verify_one(obj,arm,c,p['special'])
            check(r)
            self.mutate(r,lambda x:x.update(mount='wrong'),check,'MOUNT')
            self.mutate(r,lambda x:x.update(canvas='x'),check,'BIND')
            if arm=='AR':
                self.mutate(r,lambda x:x['trace'][1].__setitem__(2,'changed'),check,'AR_PREFIX')
                self.mutate(r,lambda x:x['tokens'][0].__setitem__(-1,123),check,'AR_END')
            else:
                self.mutate(r,lambda x:x['trace'][2]['rank'][0].__setitem__(0,0),check,'POSITIONS')
                self.mutate(r,lambda x:x['trace'][3]['commits'][0].__setitem__(1,5),check,'COMMIT')
                self.mutate(r,lambda x:x['trace'][4].update(z_sha256='0'*64),check,'AFTER')
                self.mutate(r,lambda x:x['tokens'][0].__setitem__(95,5),check,'TERMINAL')

    def test_08_local_text_boundary(self):
        for arm in MOUNTS:
            r,p,c=real(arm)
            tok=NS(decode=lambda ids,**kwargs:r['texts'][0])
            self.mutate(r,lambda x:x.update(texts=['changed']),
                        lambda obj:v.verify_one(obj,arm,c,p['special'],tok),'DECODE')

    def test_09_real_all_local_inputs(self):
        b,k=self.panels('free')
        for arm in MOUNTS:
            obj=plan('free',arm,b)
            for c in obj['rows'][::2]:
                raw=read(OLD/'results'/arm/(c['id']+'.json'))
                self.assertGreater(v.verify_one(raw,arm,c,obj['special']),0)

    def test_10_block_early_or_repeated(self):
        w=self.tmp
        (w/'logs').mkdir()
        (w/'code').write_text('f'*40)
        with self.assertRaisesRegex(v.Reject,'PIN'):
            stage.guard_next(w,'choice-plan','a'*40)
        (w/'choice').mkdir()
        with self.assertRaisesRegex(v.Reject,'EARLY_CHOICE'):
            stage.guard_next(w,'free-plan','f'*40)
        (w/'choice').rmdir()
        (w/'logs/free-plan.started').touch()
        with self.assertRaisesRegex(v.Reject,'REPEATED_STAGE'):
            stage.guard_next(w,'free-plan','f'*40)

    def test_11_full_public_flow(self):
        # Fixtures deliberately do not call the local asset/row gate or issue a real seal.
        w=self.tmp
        (w/'code').write_text('b'*40)
        save(w/'assets.json',read(OLD/'proof/assets.json')['verified_assets'])
        for n,step in enumerate(z.STEPS):
            phase,state=step.split('-')
            if state=='plan':
                b,k=self.panels(phase)
            for arm,m in MOUNTS.items():
                d=w/phase/arm
                if state=='plan':
                    d.mkdir()
                    save(d/'plan.json',plan(phase,arm,b))
                    continue
                obj=read(d/'plan.json')
                ids=[]
                for c,u in zip(obj['rows'],k,strict=True):
                    if (u['seq'] in [0,4])!=(state=='rest'):
                        ids.append(c['id'])
                        if phase=='choice':
                            score=[0.0]*4
                            if u['kind']!='empty':
                                score[u['answer']]=1.5
                            r=dict(id=c['id'],arm=arm,mount=m,canvas=v.stamp(c),row='0'*64,scores=score,
                                   top=c['letters'][score.index(max(score))],winner=score.index(max(score)),
                                   ties=score.count(max(score)),wall=1)
                        elif u['kind']=='front':
                            r=read(OLD/'results'/arm/(c['id']+'.json'))
                        else:
                            r=fake_run(c,arm,w/'fixture'/arm/c['id'])
                            r['wall']=1
                        save(d/(c['id']+'.json'),r)
                t=1 if state=='pilot' else 10
                save(d/(state+'.json'),dict(ids=ids,mount=m,start=t,end=t+1,peak=1,device='0'))
            if step=='free-rest':
                with self.assertRaises(FileNotFoundError) as err:
                    stage.guard_next(w,'choice-plan','b'*40)
                self.assertEqual(Path(err.exception.filename),w/'free-rest.lock')
                self.assertFalse((w/'choice').exists())
            save(w/(step+'.lock'),dict(step=step,previous=v.digest(w/(z.STEPS[n-1]+'.lock')) if n else None,
                                        files=z.inventory(w,step)))
            z.verify(w,step)
            if step=='free-rest':
                stage.guard_next(w,'choice-plan','b'*40)
        for arm in MOUNTS:
            res=analysis_cpu.score(w,arm)
            self.assertEqual(res['summary']['empty']['hits'],0)
            self.assertEqual(res['summary']['empty']['ties'],96)
            self.assertEqual(res['summary']['rival']['hits'],96)
            self.assertEqual(res['paired']['within-minus-rival']['mean'],0)
        export(w,w/'public')
        self.assertFalse((w/'public/fixture').exists())
        (w/'free/TRI/rogue').touch()
        with self.assertRaisesRegex(v.Reject,'FILES:TRI'):
            z.check_phase(w,'free','rest')
        (w/'free/TRI/rogue').unlink()
        p=w/'free/TRI/pilot.json'
        save(p,dict(read(p),device='9'))
        with self.assertRaisesRegex(v.Reject,'BROKEN_CHAIN:free-pilot'):
            z.verify(w,'choice-rest')

    def test_12_rehashed_float(self):
        # The outer file digest and winning letter are both consistent.
        # Only the winning score's magnitude and its raw row disagree.
        for arm in MOUNTS:
            c={'id':'probe','letters':[88,89,90,91],'x':[9]}
            folder=self.tmp/arm
            row=np.zeros(152064 if arm=='AR' else 155136,dtype='<f4')
            row[90]=5.0
            result=worker.decision(c,row,arm,MOUNTS[arm],folder)
            result['wall']=1
            z.response(result,c,arm,folder)
            row[90]=6.0
            row.tofile(folder/'1.f32')
            changed=dict(result,row=v.digest(folder/'1.f32'))
            self.assertNotEqual(result,changed)
            z.response(changed,c,arm,None)
            with self.assertRaisesRegex(v.Reject,'FLOATS'):
                z.response(changed,c,arm,folder)

    def test_13_synthetic_local_row_math(self):
        for arm in MOUNTS:
            ar=arm=='AR'
            p=self.tmp/(arm+'.f32')
            a=np.full(152064 if ar else 155136,-100,dtype='<f4')
            a[100:102]=[0,0]
            a.tofile(p)
            h=v.digest(p)
            v.row_test(p,h,100,float(np.log(2)).hex(),set(),len(a))
            with self.assertRaisesRegex(v.Reject,'ROW_ARGMAX'):
                v.row_test(p,h,101,float(np.log(2)).hex(),set(),len(a))
            with self.assertRaisesRegex(v.Reject,'ROW_ENTROPY'):
                v.row_test(p,h,100,0.0.hex(),set(),len(a))

if __name__=='__main__':
    unittest.main(verbosity=2)
