"""History-backed fixtures. No model loading. Fabricated rows cannot certify real logits."""
import unittest,json,tempfile,copy
from pathlib import Path
import numpy as np
import pulse,dispatch as d,audit_boundary as a,evaluate as e,check_report as independent
from history import stamp,read,PLAN,D,digest,scan

PIN='a'*40
H='a'*64


def put(p,x):
    p.write_text(json.dumps(x))


def make(c,slot):
    i=c['id']
    base=c['prefix']+c['headers'][0]
    old=read(D/'length/TRI'/(i+'.json'))['natural']
    natural=dict(tokens=old['tokens'],text=old['text'],steps=[])
    def fake(j):return [H,1.,27,0.] if j==2 else [H,0.,j,1.]
    for s in old['rounds'][48:]:
        rank=[[q-len(base),j,h,fake(j)] for q,j,h in s['rank']]
        rank[0][3]=s['write'][0][2]
        if s['t']==49:root=rank
        natural['steps'].append(dict(t=s['t'],before=s['before'],after=s['after'],rank=None if s['t']==49 else rank,write=rank[0][:2]))
    early=None
    opts=[r for r in root if r[0]<8 and r[1]!=2]
    if root[0][:2]==[16,2] and opts:
        y=list(slot)
        steps=[]
        for t in range(49,65):
            rank=[[q,27,0.0.hex(),fake(27)] for q,j in enumerate(y) if j==5]
            q,j=(opts[0] if t==49 else rank[0])[:2]
            before=stamp(base+y)
            y[q]=j
            steps.append(dict(t=t,before=before,after=stamp(base+y),write=[q,j],rank=None if t==49 else rank))
        early=dict(tokens=y,text='fixture',steps=steps)
    return dict(id=i,mount=a.MOUNT,state=stamp(base+slot),wall=1.,natural=natural,early=early,root=root)


class Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        w=Path(cls.tmp.name)
        cls.w=w
        cls.dest=w/'public'
        d.build(w)
        for n in ('logs','rows','runs'):(w/n).mkdir()
        (w/'code').write_text(PIN+'\n')
        put(w/'precision.json',[dict(arm=x['arm'],id=x['id'],row=x['row'],scores=x['scores'],
            gap=x['gap'],ties=x['scores'].count(max(x['scores'])),aligned=0) for x in d.selections()])
        ids=[]
        fixtures={}
        for c,u in zip(read(PLAN)['rows'],read(w/'states.json'),strict=True):
            ids.append(c['id'])
            obj=make(c,u['slot'])
            path='runs/'+c['id']+'.json'
            if obj['early']:cls.f=path
            fixtures[path]=obj
        for n in range(3):
            for path,obj in list(fixtures.items())[:[0,8,48][n]]:put(w/path,obj)
            if n:put(w/(a.STEPS[n]+'.json'),dict(start=n,end=n+.5,mount=a.MOUNT,device='0',peak=9,ids=ids[:8] if n==1 else ids[8:]))
            put(w/(a.STEPS[n]+'.lock'),a.lock(w,n))
            print('fixture',a.verify(w,a.STEPS[n],PIN))
        d.export(w,cls.dest,PIN)

    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()

    def reseal(self):
        w=self.dest
        for n,s in enumerate(a.STEPS):put(w/(s+'.lock'),a.lock(w,n))
        names=sorted([x.relative_to(w).as_posix() for x in w.rglob('*') if x.is_file() and x.name!='MANIFEST.sha256'])
        (w/'MANIFEST.sha256').write_text(''.join(digest(w/q)+'  '+q+'\n' for q in names))

    def attack(self,path,change,rule):
        p=self.dest/path
        b=p.read_bytes()
        x=read(p)
        change(x)
        put(p,x)
        self.reseal()
        try:
            with self.assertRaisesRegex(ValueError,'^'+rule+'$'):a.public(self.dest,PIN)
            print('resealed rejected',rule)
        finally:
            p.write_bytes(b)
            self.reseal()

    def test_reseal(self):
        self.attack(self.f,lambda x:x.update(early=None),'BRANCH')
        self.attack(self.f,lambda x:x.update(mount=H),'BIND')
        self.attack(self.f,lambda x:x['early']['steps'][0].update(write=[16,2]),'POLICY')
        self.attack(self.f,lambda x:x['early']['steps'][1]['rank'].pop(),'FREE')
        self.attack(self.f,lambda x:x['early']['steps'][1]['rank'].reverse(),'ORDER')
        self.attack(self.f,lambda x:x['early']['steps'][1].update(after=H),'AFTER')
        self.attack(self.f,lambda x:x['natural']['steps'][1]['rank'][0][3].__setitem__(0,H),'REFERENCE')
        self.attack(self.f,lambda x:x['natural'].update(text='lie'),'NATURAL')
        self.attack('precision.json',lambda x:x[1].update(ties=42),'PRECISION')
        self.attack('states.json',lambda x:x[0]['slot'].append(5),'STATE')
        self.attack('pilot.json',lambda x:x['ids'].reverse(),'SESSION')
        self.assertEqual(a.public(self.dest,PIN),[48,26,9648,1158])

    def test_history(self):
        rows=scan()
        self.assertEqual(stamp(rows),'3e3230f5662216c273ca6e73b090cf7d9abec568834f7f6351596551e166bbeb')
        self.assertEqual(sum(r['eligible'] and r['end']<8 for r in rows),15)

    def test_repeat(self):
        with self.assertRaisesRegex(ValueError,'REPEAT'):d.guard(self.w,'pilot',PIN)

    def test_results(self):
        rows=list(e.table(self.dest))
        for n,decision in [(0,'STOP_PULSE'),(1,'HOLD'),(26,'REPLICATE_ONLY')]:
            labels=[]
            for r in rows:
                for m in e.MODES:
                    gain=m=='early' and r['trigger'] and n>0
                    n-=int(gain)
                    labels.append(dict(binding=r[m]['binding'],reason='fixture',fact='yes' if gain else 'no',
                                       **dict.fromkeys(e.FLAGS,False)))
            report=json.loads(json.dumps(e.report(self.dest,labels)))
            self.assertEqual(independent.check(self.dest,labels,report),decision)
            print('synthetic',decision)
        for x,key in [(report['metrics']['yes'],'mean'),(report['metrics'],'decision'),
                      (report['metrics']['trigger_contrast'],'interval'),(report['rows'][0]['natural'],'legal')]:
            old=x[key]
            x[key]=False if old is True else True
            with self.assertRaises(ValueError):independent.check(self.dest,labels,report)
            x[key]=old
        report['metrics']['yes']['mean']+=.01
        with self.assertRaisesRegex(ValueError,'NUMBER'):independent.check(self.dest,labels,report)
        labels[0]['fact']='yes'
        labels[0]['invented']=True
        with self.assertRaisesRegex(ValueError,'INCONSISTENT'):e.report(self.dest,labels)

    def test_archive(self):
        file=self.w/"archive.f32"
        x=np.zeros(155136,dtype="<f4")
        x[160:164]=[5,5,4.875,0.1]
        x.tofile(file)
        rec=dict(row=digest(file),top=160)
        plan=dict(letters=list(range(160,164)))
        args=(file,rec,plan,len(x),x[160:164].tolist())
        a.archived(*args,155135)
        with self.assertRaisesRegex(ValueError,"ALIGNMENT"):a.archived(*args,155136)
        x[161]=6
        x.tofile(file)
        with self.assertRaisesRegex(ValueError,"ARCHIVE_SHA"):a.archived(*args,155135)
        rec["row"]=digest(file)
        with self.assertRaisesRegex(ValueError,"ARCHIVE_FLOAT"):a.archived(*args,155135)

    def test_forward(self):
        class Row:
            def __init__(self,j):
                self.x=np.full(155136,-100,dtype='<f4')
                self.x[j]=20
                self.x[28]=0
            def float(self):return self
            def cpu(self):return self
            def numpy(self):return self.x
        c=dict(id='mock',prefix=[1],headers=[[3]])
        slot=[5]*15+[27,5]+[2]*79
        x=[1,3]+slot
        z=[Row(27)]*98
        z[18]=Row(2)
        calls=[]
        def forward(seq):
            calls.append(seq.copy())
            return z
        def choose(row):
            j=int(row.x.argmax())
            return (0. if j==2 else 1e-9),j
        folder=self.w/'mock'
        b=pulse.run(x,forward,choose,str,{5},folder)
        self.assertEqual(len(calls),31)
        self.assertEqual([calls[1][18],calls[16][18],calls[16][2]],[2,5,27])
        b.update(state=stamp(x),mount=a.MOUNT,id='mock',wall=1.)
        old=copy.deepcopy(b['natural'])
        old['rounds']=[None]*48
        for s in old['steps']:
            rank=s['rank'] or b['root']
            old['rounds'].append(dict(rank=[[q+2,j,h] for q,j,h,m in rank],write=[[rank[0][0]+2,rank[0][1],rank[0][3]]]))
        self.assertEqual(a.replay(c,slot,old,b,[5,2],folder),(1,256))
        p=folder/'root-49-16.f32'
        y=np.fromfile(p,dtype='<f4')
        y[29]=1
        y.tofile(p)
        b['root'][0][3][0]=digest(p)
        with self.assertRaisesRegex(ValueError,'BEST_OTHER'):a.replay(c,slot,old,b,[5,2],folder)
        calls.clear()
        z[18]=Row(27)
        self.assertIsNone(pulse.run(x,forward,choose,str,{5},self.w/'no')['early'])
        self.assertEqual(len(calls),16)
        z[:]=[Row(2)]*98
        self.assertIsNone(pulse.run(x,forward,choose,str,{5},self.w/"eos_only")["early"])


if __name__=='__main__':unittest.main(verbosity=2)
