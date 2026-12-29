"""Reconstruct public reference observations. No producer, model or scorer imports."""
from inspect_run import *
from collections import Counter
from verify import verify

def baseline():
    parent()
    verify(P,'choice-rest')
    blind={b['id']:b for b in lines(P/'choice/panel/blind.jsonl')}
    targets={4:0,7:1,12:1,14:0,20:0,23:0,25:1,33:1,35:1,42:0,45:1,50:1}
    for a in ('TRI','BASE','AR'):
        picks={}
        seen=set()
        for k in lines(P/'choice/panel/key.jsonl'):
            i=k['id']
            r=read(P/'choice'/a/(i+'.json'))
            options=blind[i]['content'].split('\nOPTIONS\n')[1].splitlines()
            order=[(k['rotation']+j)%4 for j in (0,1,3,2)]
            need(order==k['order'] and options[order.index(3)][3:]=='Insufficient evidence in N for this topic.','KEY')
            best=max(r['scores'])
            win=[j for j,x in enumerate(r['scores']) if x==best]
            item=(k['kind'],k['seq'],k['target'],k['rotation'])
            need(item not in seen and r['winner']==win[0] and r['ties']==len(win),'CHOICE')
            seen.add(item)
            picks[item]=order[win[0]] if len(win)==1 else -1
        correct=[sum(z==(3 if c=='empty' else 0) for (kind,*_),z in picks.items() if kind==c)
                 for c in ('toy','within','false','rival','empty')]
        empty=Counter(z for (kind,i,j,_),z in picks.items() if kind=='empty' and targets[i]==j)
        print(a,'correct',correct,'selected empty',sorted(empty.items()))
        need(correct==dict(TRI=[16,96,92,77,50],BASE=[15,43,32,27,26],AR=[16,92,88,77,78])[a],'BASELINE')
        for k in lines(P/'free/panel/key.jsonl'):
            if k['kind']=='front':
                x=read(OLD/'results'/a/(k['old']+'.json'))
                y=read(P/'free'/a/(k['id']+'.json'))
                need(x['tokens']==y['tokens'],'DRIFT')
    counts=Counter()
    for k in lines(P/'free/panel/key.jsonl'):
        r=read(P/'free/TRI'/(k['id']+'.json'))
        off=r['spans'][0][0]
        before={q-off:j for s in r['trace'] if s['t']<57 for q,j in s['commits']}
        changed=before.get(16)==2
        m=sum(j not in before for j in range(8))
        n=r['tokens'][0].index(2)
        counts['short']+=n<8
        counts['edit']+=changed
        counts['positions']+=m
        counts['sham_measurable']+=not changed and m>0
        need(not changed or m>0,'EMPTY_PROBE')
    print('old front 72/72',counts)
    need(counts==dict(short=15,edit=28,positions=274,sham_measurable=17),'PROBE_BASE')

if __name__=='__main__':baseline()
