"""Post-seal diagnostics. The head window is fixed and never selected by the final output."""
STEPS=(1,33,49,56,60,64)

def detail(raw):
    y,=raw['tokens']
    start=raw['spans'][0][0]
    end=(y+[2]).index(2)
    wrote={}
    locked={}
    rounds={}
    for t in raw['trace']:
        n=t['t']
        if n in STEPS:
            picks={p-start:i for p,i,h in t['rank']}
            state={**locked,**picks}
            rounds[str(n)]=dict(head8_eos=sum(state[p]==2 for p in range(8)),
                head8_locked=sum(p<8 for p in locked),
                end_candidate=picks.get(end))
        for p,i in t['commits']:
            locked[p-start]=i
            wrote[p-start]=n
    return dict(end=end,write_end=wrote.get(end),hidden=sum(i!=2 for i in y[end+1:]),rounds=rounds)

def crosscheck(raw,item):
    # Independent per-position extraction up to the commit round.
    y=raw['tokens'][0]
    end=next((i for i,t in enumerate(y) if t==2),96)
    start=raw['spans'][0][0]
    history=[[] for _ in y]
    for step in raw['trace']:
        for pos,v,h in step['rank']:history[pos-start].append(v)
    if (item['end']!=end or item['write_end']!=(len(history[end]) if end<96 else None)
        or item['hidden']!=96-end-y.count(2)):raise ValueError('FINAL_EOS')
    for n in STEPS:
        ix=n-1
        active=[h for h in history[:8] if len(h)>=n]
        selected=history[end] if end<96 else []
        row=dict(head8_eos=sum(h[min(ix,len(h)-1)]==2 for h in history[:8]),
                 head8_locked=8-len(active),end_candidate=selected[ix] if ix<len(selected) else None)
        if item['rounds'][str(n)]!=row:raise ValueError('ROUND_CANDIDATES')

def collect(raw):
    out={}
    for i,r in raw.items():
        out[i]=detail(r)
        crosscheck(r,out[i])
    return out
