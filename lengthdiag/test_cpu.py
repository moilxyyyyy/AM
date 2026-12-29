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

    def test_cli_plan(self):
        # Real stage.dispatch -> produce.py subprocess and worker.prepare with a byte tokenizer.
        import os
        d=self.w
        (d/'logs').mkdir()
        material.build(d,'evidence')
        (d/'transformers.py').write_text("""class AutoTokenizer:
    @classmethod
    def from_pretrained(cls,*args,**kwargs):return cls()
    eos_token_id=2
    all_special_ids=[0,1,2,6]
    def apply_chat_template(self,chat,**kwargs):return chat[0]['content']
    def encode(self,s,**kwargs):return [i+20 for i in s.encode()]
""")
        with patch.dict(os.environ,{'PYTHONPATH':str(d)}):
            stage.dispatch('evidence','plan',d,d,('',''))
        for a in ['AR','TRI']:
            rows=read(d/'evidence'/a/'plan.json')['rows']
            self.assertEqual(len(rows),256)
            for c,b in zip(rows,lines(d/'evidence/input.jsonl'),strict=True):
                self.assertEqual(c['id'],b['id'])
                self.assertEqual(c['x'],[x+20 for x in b['content'].encode()]+([5] if a=='TRI' else []))

    def test_repeat(self):
        (self.w/'code').write_text('a'*40)
        (self.w/'logs').mkdir()
        (self.w/'logs/length-plan.started').touch()
        with self.assertRaisesRegex(v.Reject,'REPEATED_STAGE'):stage.guard_next(self.w,'length-plan','a'*40)

    def test_summary(self):
        from score import summary,legal
        s=summary([(1,1)]*4+[(2,0)])
        self.assertEqual((s['mean'],s['loo'],s['sign']),(.5,[0.,1.],[1,1,0]))
        self.assertEqual(s['interval'],[0.,1.])
        self.assertFalse(legal('["a","b",null]',96))
        self.assertFalse(legal('["a"," ",null]',8))
        self.assertTrue(legal('["a","b",null]',8))

    def test_same_input(self):
        material.build(self.w,'evidence')
        p=self.w/'evidence'
        b=stimuli(p,'evidence')
        for i,old,new in [(20,'likes how','hates how'),(18,'spare shelf','blackberries')]:
            tmp=copy.deepcopy(b)
            tmp[i]['content']=tmp[i]['content'].replace(old,new)
            tmp[i]['id']=hashlib.sha256((tmp[i]['content']+'\n1').encode()).hexdigest()[:24]
            (p/'input.jsonl').write_text(''.join(material.compact(z)+'\n' for z in tmp))
            with self.assertRaisesRegex(v.Reject,'OPTIONS' if i==20 else 'CROSS'):stimuli(p,'evidence')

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
        self.assertEqual([len(jobs('evidence',s,b)) for s in ['pilot','rest']],[36,220])
        b[17]['content']=b[16]['content']
        (d/'input.jsonl').write_text(''.join(material.compact(x)+'\n' for x in b))
        with self.assertRaisesRegex(v.Reject,'CROSS'):stimuli(d,'evidence')

    def test_block(self):
        self.assertEqual(Path(export.__file__).parent,HERE)
        self.assertEqual(Path(stage.__file__).parent,HERE)
        (self.w/'code').write_text('a'*40)
        (self.w/'evidence').mkdir()
        with self.assertRaisesRegex(v.Reject,'EARLY'):stage.guard_next(self.w,'length-plan','a'*40)
        pin=stage.git('rev-parse','HEAD')
        (self.w/'code').write_text(pin+'\n')
        with self.assertRaises(FileNotFoundError):stage.guard_next(self.w,'evidence-plan',pin)

    def test_policy_probe_and_float(self):
        c=dict(id='A',prefix=[31],headers=[[33]])
        high,low=Fake(True),Fake(False)
        class Model:
            def __init__(self,x):self.x=x
            def __getitem__(self,q):
                obj=copy.copy(high if q>=10 or self.x[18]==2 else low)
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
            with self.assertRaisesRegex(v.Reject,error) as ctx:run(x)
            print('local',error,str(ctx.exception))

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
        pin=stage.git('rev-parse','HEAD')
        (w/'code').write_text(pin+'\n')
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
                        pl['rows']=[orig.get(x['id'],dict(pl['rows'][0],id=x['id'],x=[3000+i]+[42]*(i%5)+[5])) for i,x in enumerate(lines(w/p/'input.jsonl'))]
                    save(d/'plan.json',pl)
                    continue
                batch=jobs(p,s,read(d/'plan.json')['rows'])
                save(d/(s+'.json'),dict(ids=[c['id'] for c in batch],mount=MOUNTS[a],start=1+n,end=2+n,peak=1,device='0'))
                for c in batch:
                    i=c['id']
                    r=dict(id=i,arm=a,mount=MOUNTS[a],canvas=stamp(c),wall=1)
                    if p=='length':
                        raw=read(old/(i+'.json'))
                        start=raw['spans'][0][0]
                        # True parent ranks, commits, first-row hashes and natural text.
                        # Alternatives and floor after divergence are synthetic.
                        del r['arm']
                        for m in ('natural','floor'):
                            x=c['prefix']+c['headers'][0]+[5]*96
                            rounds=[]
                            probe=None
                            for step0 in raw['trace']:
                                rank=step0['rank']
                                t=step0['t']
                                def info(q,j):
                                    h=step0['row'] if rank[0][0]==q else 'a'*64
                                    return [h,1.,27,0.] if j==2 else [h,0.,j,1.]
                                if t==57 and m=='natural':
                                    other=x.copy()
                                    if other[start+16]==2:other[start+16]=5
                                    probe=dict(before=stamp(x),after=stamp(other),
                                        pairs=sorted([q,info(q,j),info(q,j)] for q,j,_ in rank if q<start+8))
                                prior=stamp(x)
                                changes=[]
                                for q,j in step0['commits']:
                                    x[q]=27 if m=='floor' and q<start+8 and j==2 else j
                                    changes.append([q,x[q],info(q,j)])
                                rounds.append(dict(t=t,before=prior,after=stamp(x),rank=rank,write=changes))
                            r[m]=dict(rounds=rounds,tokens=x[start:],text=raw['texts'][0] if x[start:]==raw['tokens'][0] else 'fixture',probe=probe)
                    elif i in orig:r=read(old/(i+'.json'))
                    else:r.update(scores=[1.,0.,0.,0.],winner=0,ties=1,top=c['letters'][0],row='a'*64)
                    save(d/(i+'.json'),r)
            save(w/(step+'.lock'),dict(stage=step,prev=digest(w/(STEPS[n-1]+'.lock')) if n else None,files=inventory(w,step)))
            validate(w,step)
        export.export(w,w/'public')
        d=w/'public'
        self.assertEqual(sum(x.is_file() for x in d.rglob('*')),580)
        result=report_cpu.analyze(d,pin)
        self.assertEqual(len(result['evidence']['TRI']['rows']),352)
        self.assertEqual(result['probe']['mean'],0)
        self.assertEqual(sum(y['changed'] for y in result['rows']),28)
        import score
        labels=[dict(binding=r[m]['binding'],fact='no',reason='fixture',**dict.fromkeys(score.FLAGS,False)) for r in result['rows'] for m in score.MODES]
        self.assertEqual(score.adjudicate(result['rows'],labels)['decision'],'STOP_LENGTH')
        for r,z in zip(result['rows'],labels[1::2]):
            if r['edits']:z['fact']='yes'
        fact=score.adjudicate(result['rows'],labels)
        self.assertEqual(len(fact['rescued']),15)
        self.assertEqual(fact['decision'],'REPLICATE_ONLY')
        import crosscheck
        result['facts']=fact
        crosscheck.check(d,result,labels)
        # Validate that JSON serialized numeric keys work in the independent CLI path.
        crosscheck.check(d,json.loads(json.dumps(result,allow_nan=False)),labels)
        fact['decision']='STOP_LENGTH'
        with self.assertRaisesRegex(v.Reject,'ROUTE'):crosscheck.check(d,result,labels)
        fact['decision']='REPLICATE_ONLY'
        with self.assertRaisesRegex(v.Reject,'RESCORE'):
            y=copy.deepcopy(result)
            y['evidence']['TRI']['rows'][20]['pick']=99
            crosscheck.check(d,y,labels)
        with self.assertRaisesRegex(v.Reject,'EFFECT'):
            y=copy.deepcopy(result)
            y['evidence']['AR']['old']['mean']+=0.05
            crosscheck.check(d,y,labels)
        with self.assertRaisesRegex(v.Reject,'EVIDENCE_ROUTE'):
            y=copy.deepcopy(result)
            y['evidence']['AR']['route']='FAKE_PASS'
            crosscheck.check(d,y,labels)
        print('independent rejects ROUTE RESCORE EFFECT EVIDENCE_ROUTE')
        labels[1]['fact']='yes'
        with self.assertRaisesRegex(v.Reject,'IDENTICAL_TEXT'):score.adjudicate(result['rows'],labels)
        labels[1]['fact']='no'
        labels[1]['binding']='bad'
        with self.assertRaisesRegex(v.Reject,'LABEL'):score.adjudicate(result['rows'],labels)
        with self.assertRaisesRegex(v.Reject,'CODE_REF'):public(d,'0'*40)
        def reseal():
            for n,step in enumerate(STEPS):
                save(d/(step+'.lock'),dict(stage=step,prev=digest(d/(STEPS[n-1]+'.lock')) if n else None,files=inventory(d,step)))
            (d/'MANIFEST.sha256').write_text(''.join(digest(d/f)+'  '+f+'\n' for f in sorted([*inventory(d,STEPS[-1]),*[x+'.lock' for x in STEPS]])))
        def challenge(path,fn,rule):
            old=path.read_bytes()
            x=read(path)
            fn(x)
            save(path,x)
            reseal()
            with self.assertRaisesRegex(v.Reject,rule) as ctx:public(d,pin)
            print('regenerated locks+manifest',rule,str(ctx.exception))
            path.write_bytes(old)
        lp=d/'length/TRI'
        i=lines(d/'length/input.jsonl')[0]['id']
        f=lp/(i+'.json')
        challenge(f,lambda x:x.update(mount='BASE'),'BIND')
        challenge(f,lambda x:x['natural'].update(text='invented'),'UNCHANGED|NATURAL')
        challenge(f,lambda x:x['floor']['rounds'][0]['write'][0].__setitem__(1,0),'POLICY')
        challenge(f,lambda x:x['natural']['probe'].update(after='wrong'),'PROBE')
        challenge(lp/'pilot.json',lambda x:x['ids'].pop(),'SESSION')
        ep=d/'evidence/TRI'
        challenge(ep/'plan.json',lambda x:x['rows'][30]['letters'].reverse(),'CUE')
        challenge(ep/'plan.json',lambda x:x['rows'][30].update(x=x['rows'][31]['x']),'PLAN_UNIQUE')
        j=lines(d/'evidence/input.jsonl')[30]['id']
        challenge(ep/(j+'.json'),lambda x:x.update(winner=2),'DECISION')
        challenge(ep/(j+'.json'),lambda x:x.update(arm='AR'),'BIND')
        challenge(ep/(j+'.json'),lambda x:x.update(ties=2),'DECISION')
        challenge(f,lambda x:x['natural']['rounds'][0]['write'][0][2].__setitem__(0,'b'*64),'PREFIX')
        reseal()
        public(d,pin)
        (d/'extra').touch()
        with self.assertRaisesRegex(v.Reject,'PUBLIC_SCOPE'):public(d,pin)
        (w/'length/TRI/pilot.json').write_text((w/'length/TRI/pilot.json').read_text()+' ')
        with self.assertRaisesRegex(v.Reject,'CHAIN:length-pilot'):validate(w,'evidence-rest')

if __name__=='__main__':unittest.main(verbosity=2)
