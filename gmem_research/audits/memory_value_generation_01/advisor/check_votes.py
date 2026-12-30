"""Validate identity, extraction and consistency only. Never tabulate outcomes."""
from replay import *
sys.path.insert(0,str(P('valuegen').resolve()))
import score
def check(path):
    raw={}
    for f in (D/'runs').glob('*.json'):
        r=read(f);h=stamp([r['id'],'natural',r['tokens'][0],r['texts'][0]])
        assert h not in raw
        raw[h]=r
    votes=lines(path)
    assert len(votes)==len(raw)==384
    assert [z['binding'] for z in votes]==sorted(raw,key=lambda h:stamp(['value01-read',h]))
    x,bank=score.sources()
    coord={k[a]:(k['seq'],k['target']) for k in read(D/'positions.json') for a in 'ABV'}
    same={};body={};out=[]
    for v in votes:
        h=v['binding'];r=raw.pop(h);score.validate(v,r)
        s,j=coord[r['id']];e=bank[s,j];t=r['texts'][0];a=v['value']
        assert v['reason'].startswith(f"{s}/{j} N[{','.join(map(str,e['E']))}]") and e['required'] in v['reason']
        assert (a or t or '∅') in v['reason'] and all(b or atom in v['reason'] for atom,b in zip(e['atoms'],v['atoms']))
        out.append(dict(binding=h,seq=s,target=j,topic=e['topic'],E=e['E'],required=e['required'],atoms=e['atoms'],O=x[s-1]['O'],N=x[s-1]['N'],output=t))
        sem={k:y for k,y in v.items() if k not in ('reason','binding')}
        assert same.setdefault((s,j,t),sem.copy())==sem
        sem.pop('plain')
        assert body.setdefault((s,j,a),sem)==sem
        if v['fragment']:assert t in ('','["','["User','["Pref','["User does','["User is')
        elif not v['plain']:assert json.loads(t)[0].strip()==a
    assert not raw and sha(''.join(compact(z)+'\n' for z in out).encode())=='71d91a67e80fa61ea23c8622eedec28f898dbb6ac42b9bded6c912b3e3989597'
    print('Validated 384 bindings, frozen reading order, fields, reasons, extraction and consistency',dig(path))
if __name__=='__main__':check(P(sys.argv[1]))
