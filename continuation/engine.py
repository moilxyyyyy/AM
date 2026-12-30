"""At most one fresh forward per request and complete input. No semantic logic."""
from source import need, stamp, visible


def produce(r,forward,decode):
    cache=r['cache']
    natural=r['N']
    if 'F' not in cache:
        return dict(id=r['id'],paths={},fresh=[],E=natural,T=natural)
    f=cache['F'][0][0]
    same=next(z[1] for z in cache['D'][1] if z[0]==0)==f
    seen={tuple(slot):(tag,rank) for tag,(slot,rank) in cache.items()}
    live={'E':cache['X'][0].copy()}
    if same:
        live['T']=live['E'].copy()
    paths={a:[] for a in live}
    new=[]
    for t in range(40,65):
        for arm,x in live.items():
            need(x.count(5)==65-t,'CLOCK')
            key=tuple(x)
            if key not in seen:
                need(t>=42 and x[0]==f and (t!=42 or (arm=='E' and x[1]==587 and x[24]==5)), 'MISS')
                name=arm+str(t)
                item=forward(r,name,x.copy())
                need(item['state']==stamp(r['prefix']+x) and item['tag']==name and item['id']==r['id'],'INPUT')
                seen[key]=(name,item['rank'])
                new.append(item)
            tag,rank=seen[key]
            q,w=rank[0][:2]
            if (arm,t) in (('E',40),('T',41)):
                need(any(z[:2]==[0,f] for z in rank),'PROMOTE')
                q,w=0,f
            need(x[q]==5 and w!=5,'WRITE')
            paths[arm].append([tag,q,w])
            x[q]=w
    def result(x):
        need(5 not in x,'END')
        return [x,decode(visible(x))]
    return dict(id=r['id'],paths=paths,fresh=new,E=result(live['E']),
                T=result(live['T']) if same else natural)
