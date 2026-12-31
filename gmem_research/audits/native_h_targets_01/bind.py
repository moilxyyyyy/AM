"""Zero-forward audit. No imported project scoring or model code. Run with Python 3.11+."""
from pathlib import Path
from hashlib import sha256
import csv,json,re
D=Path(__file__).resolve().parent
R=D.parents[2]
A=R/'gmem_research/audits/native_h1/advisor'
def h(x):return sha256(x).hexdigest()
def digest(x):return h(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
def require(ok,k):
    if not ok:raise ValueError(k)
def load(p,pin):
    b=p.read_bytes()
    require(h(b)==pin,p.name)
    return b.decode()
def lines(k):
    p,s=idx[k]
    return [json.loads(x) for x in load(R/p,s).splitlines()]
idx=json.loads(load(R/'native_h0/inputs.json','df14a35362db0ad72261ff08adac2ce4e5f164111b7d160da9c99c622967593b'))
def digits(t):
    a=[int(c,16)for c in t]
    require(a==sorted(set(a)),'index')
    return set(a)
def decisions():
    src=lines('fit')
    train=[t for t in lines('train') if t['mode']=='FULL']
    elig={x['uid']:x for x in lines('q')if x['placement']=='fit' and x['I_common']==x['F_common']==1}
    t={x['uid']:x for x in train}
    v=(D/'train.txt').read_text().splitlines()
    require(len(set(x['group_key']for x in src))==len(src)==len(t)==len(train)==len(v)==len(elig)==309 and set(t)==set(elig)=={x['uid']for x in src},'pool')
    for i,(f,line) in enumerate(zip(src,v),1):
        uid=f['uid'];y=t[uid];o=f['old_items'];target=y['target']
        require(f['group_key']==y['group_key'] and y['view_id']=='H' and y['task']=='T2' and y['view_hash']==elig[uid]['view_hash'],'join')
        a,c,g,*mods,note=line.split()
        require(int(a)==i and c[0] in 'DCRSTNU' and re.fullmatch(r'-|p?\d',g) and note,i)
        k=set(range(len(o)));r=digits(c[1:]);m={x[0]:digits(x[1:]) for x in mods}
        require(len(m)==len(mods) and m.keys()<=set('uex'),i)
        u=m.get('u',set());e=m.get('e',set());x=m.get('x',set())
        k-=r|u
        require((r|u|k)==set(range(len(o))) and not r&u and (bool(r)==(c[0] in 'DCRS'))and (bool(r) or g=='-'),i)
        drop=set(y['plan']['drop'])
        keep=[a for j,a in enumerate(o)if j not in drop]
        adds=target[len(keep):]
        require(keep==target[:len(keep)] and y['plan']['n']==len(adds) and drop<=k|u|r and e<=k&drop and x<=r&drop,i)
        require(g=='-' or int(g[-1])<len(adds),i)
        # Direct value repeats after dropping must be explicitly adjudicated.
        for j in drop:
            if any(o[j][0].strip().casefold()==z[0].strip().casefold()for z in adds):require(j in e|x|u,i)
        tail=[z for z in f['new_dialogue'] if z['role']=='user'][-2:]
        yield dict(i=i,uid=uid,source=digest(f),target=digest(target),refs=','.join(z['ref'] for z in tail),
                  typ=c[0],r=r,k=k,u=u,e=e,x=x,drop=drop,g=g,note=note,items=len(o),added=len(adds))
def development():
    panel=list(csv.DictReader(load(R/'native_h0b/panel.csv','8cf95b506d107f6020e5bf69b320ecb23badec1fbc456d9b10226d1fe4b044bb').splitlines()))
    dev=lines('dev')
    v=(D/'dev.txt').read_text().splitlines()
    require(len(v)==len(dev)==57 and len(panel)==266,'development')
    for i,(f,a) in enumerate(zip(dev,v),1):
        num,typ,note=a.split()
        tags={int(x['action'].split(':')[1]):x['semantic'] for x in panel if int(x['seq'])==i and not x['action'].startswith('ADD')}
        r,k,u=({j for j in tags if tags[j]==kind}for kind in ('REMOVE','KEEP','UNCERTAIN'))
        require(int(num)==i and typ in 'DCRSN' and bool(r)==(typ!='N') and r|k|u==set(range(len(f['O']))),i)
        yield dict(i=i,source=digest(f),typ=typ,note=note,r=r,k=k,u=u,drop=set(f['plan']['drop']))
def tab(rows):
    for row in rows:
        yield {k:(''.join(format(j,'X')for j in sorted(v)) or '-') if isinstance(v,set) else v for k,v in row.items()}
def write(name,rows):
    rows=list(tab(rows))
    with (D/name).open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader();w.writerows(rows)
if __name__=='__main__':
    write('fit.csv',decisions());write('dev.csv',development())
    print('Bound 309 + 57')
