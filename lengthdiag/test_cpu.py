import unittest,tempfile,copy,shutil
from inspect_run import *
sys.path.insert(0,str(HERE))
import material,stage,produce,report_cpu,export
from engine import generate
from unittest.mock import patch

class Fake:
    def __init__(self,high):
        self.a=np.full(155136,-100,dtype='<f4')
        self.a[2]=20 if high else 0
        self.a[27]=0 if high else 20
    def float(self):return self
    def cpu(self):return self
    def numpy(self):return self.a

def save(p,obj):p.write_text(json.dumps(obj))

class Test(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.w=Path(d.name)

    def test_parent_and_replay(self):
        parent()
        r=report_cpu.historical()
        self.assertEqual(len(r),48)
        self.assertEqual(len(jobs("length","pilot",r)),8)
        self.assertEqual(sum(t["end"]<8 for t in jobs("length","pilot",r)),4)
        self.assertEqual([sum(q['end']<8 for q in r[j::2]) for j in range(2)],[6,9])
        self.assertTrue(all((q['left'][55]<=9)==(q['end']<8) for q in r))

    def test_real_mutate(self):
        plan=read(P/'free/TRI/plan.json')
        c=plan['rows'][0]
        r=read(P/'free/TRI'/(c['id']+'.json'))
        for key,error in [('commits','COMMIT'),('rank','TOKEN')]:
            obj=copy.deepcopy(r)
            obj['trace'][7][key][0][1]=5
            with self.assertRaisesRegex(v.Reject,error):
                v.verify_one(obj,'TRI',c,plan['special'])

    def test_panel(self):
        material.build(self.w,'evidence')
        d=self.w/'evidence'
        b=stimuli(d,'evidence')
        self.assertEqual([len(jobs('evidence',s,b)) for s in ['pilot','rest']],[40,264])
        b[17]['content']=b[16]['content']
        (d/'input.jsonl').write_text(''.join(material.compact(x)+'\n' for x in b))
        with self.assertRaisesRegex(v.Reject,'STIMULUS'):stimuli(d,'evidence')

    def test_block(self):
        self.assertEqual(Path(export.__file__).parent,HERE)
        self.assertEqual(Path(stage.__file__).parent,HERE)
        (self.w/'code').write_text('a'*40)
        (self.w/'evidence').mkdir()
        with self.assertRaisesRegex(v.Reject,'EARLY'):stage.guard_next(self.w,'length-plan','a'*40)
        with self.assertRaises(FileNotFoundError):stage.guard_next(self.w,'evidence-plan','a'*40)

    def test_policy_probe_and_float(self):
        c=dict(id='A',prefix=[31],headers=[[33]])
        high,low=Fake(True),Fake(False)
        class Model:
            def __init__(self,x):self.x=x
            def __getitem__(self,q):
                obj=copy.copy(high if q>=10 or self.x[10]==2 else low)
                obj.order=99-q
                return obj
        def choose(row):return (row.order*1e-9,int(row.a.argmax()))
        r=dict(id='A',canvas=stamp(c),mount=MOUNTS['TRI'],wall=1)
        for m in ['natural','floor']:
            r[m]=generate(c,m,Model,choose,str,{0,1,5,6},self.w/m)
        def run(o):return pair(o,c,[0,1,2,6],self.w)
        self.assertEqual(run(r),208)
        self.assertEqual(r['natural']['tokens'],[2]*96)
        self.assertEqual(r['floor']['tokens'],[27]*8+[2]*88)
        u=r['natural']['probe']
        self.assertEqual(len(u['pairs']),8)
        self.assertTrue(all(a[1]>a[3] and b[1]<b[3] for q,a,b in u['pairs']))
        for error in ('POLICY','PROBE','ORDER','AFTER','FINAL','ALTERNATIVE'):
            x=copy.deepcopy(r)
            z=x['floor']['rounds']
            if error=='POLICY':z[-1]['write'][0][1]=2
            if error=='PROBE':x['natural']['probe']['after']=u['before']
            if error=='ORDER':z[0]['rank'].reverse()
            if error=='AFTER':z[0]['after']='0'*64
            if error=='FINAL':x['floor']['tokens'][0]=2
            if error=='ALTERNATIVE':
                path=self.w/'floor/2.f32'
                row=np.fromfile(path,dtype='<f4')
                row[27]=-1
                row.tofile(path)
                z[-1]['write'][0][2][0]=digest(path)
            with self.assertRaisesRegex(v.Reject,error):run(x)

    def test_real_choice_float(self):
        for a in ['TRI','AR']:
            c=read(P/'choice'/a/'plan.json')['rows'][0]
            r=read(P/'choice'/a/(c['id']+'.json'))
            response(r,c,a,None)
            r['winner']=(r['winner']+1)%4
            with self.assertRaisesRegex(v.Reject,'DECISION'):response(r,c,a,None)
            y=np.zeros(155136 if a=='TRI' else 152064,dtype='<f4')
            j=c['letters'][2]
            y[j]=4
            d=self.w/a
            obj=produce.decision(c,y,a,MOUNTS[a],d)
            obj['wall']=1
            response(obj,c,a,d)
            y[j]=7
            y.tofile(d/'1.f32')
            obj['row']=digest(d/'1.f32')
            with self.assertRaisesRegex(v.Reject,'FLOATS'):response(obj,c,a,d)

    def test_flow(self):
        # The public fixture uses historical plans/trajectories where possible.
        # No local asset claims or actual logits are verified by this test.
        w=self.w
        (w/'code').write_text('a'*40)
        shutil.copy(P/'assets.json',w)
        for n,step in enumerate(STEPS):
            p,s=step.split('-')
            if s=='plan':material.build(w,p)
            for a in arms(p):
                d=w/p/a
                old=P/('free' if p=='length' else 'choice')/a
                if s=='plan':
                    d.mkdir()
                    pl=read(old/'plan.json')
                    if p=='evidence':
                        orig={c['id']:c for c in pl['rows']}
                        pl['rows']=[orig.get(x['id'],dict(pl['rows'][0],id=x['id'])) for x in lines(w/p/'input.jsonl')]
                    save(d/'plan.json',pl)
                    continue
                batch=jobs(p,s,read(d/'plan.json')['rows'])
                save(d/(s+'.json'),dict(ids=[c['id'] for c in batch],mount=MOUNTS[a],start=1,end=2,peak=1))
                for c in batch:
                    i=c['id']
                    r=dict(id=i,arm=a,mount=MOUNTS[a],canvas=stamp(c),wall=1)
                    if p=='length':
                        raw=read(old/(i+'.json'))
                        start=raw['spans'][0][0]
                        for m in ('natural','floor'):
                            x=c['prefix']+c['headers'][0]+[5]*96
                            rounds=[]
                            for t in range(1,65):
                                rank=[[q,27,'0x0p+0'] for q in range(start,start+96) if x[q]==5]
                                changes=[[q,j,['a'*64,0.,j,1.]] for q,j,_ in rank[:math.ceil(len(rank)/(65-t))]]
                                if t==57:probe=dict(before=stamp(x),after=stamp(x),pairs=[])
                                prior=stamp(x)
                                for q,j,_ in changes:x[q]=j
                                rounds.append(dict(t=t,before=prior,after=stamp(x),rank=rank,write=changes))
                            r[m]=dict(rounds=rounds,tokens=x[start:],text='fixture',probe=probe if m=='natural' else None)
                    else:r.update(scores=[1.,0.,0.,0.],winner=0,ties=1,top=c['letters'][0],row='a'*64)
                    save(d/(i+'.json'),r)
            save(w/(step+'.lock'),dict(stage=step,prev=digest(w/(STEPS[n-1]+'.lock')) if n else None,files=inventory(w,step)))
            validate(w,step)
        export.export(w,w/'public')
        self.assertEqual(len(report_cpu.analyze(w)['trials']),608)
        (w/'length/TRI/pilot.json').write_text((w/'length/TRI/pilot.json').read_text()+' ')
        with self.assertRaisesRegex(v.Reject,'CHAIN:length-pilot'):validate(w,'evidence-rest')

if __name__=='__main__':unittest.main(verbosity=2)
