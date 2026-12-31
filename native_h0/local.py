"""Descriptive audit. Historical capacities are not true native token lengths."""
from audit import *
import packing,panel,loss
def run():
    d=read(); rs=check(d)
    t,labels=panel.panel(d,rs['dev'])
    need(t==(HERE/'actions.tsv').read_text(),'VOTES')
    stats={}
    for part,rows in rs.items():
        stats[part]=dict(groups=len(rows),old=sum(len(r['x']['O']) for r in rows),
            retained=sum(len(r['y'])-len(r['add']) for r in rows),added=sum(len(r['add']) for r in rows),
            retired=sum(len(r['plan']['drop']) for r in rows),full=sum(len(r['y']) for r in rows),
            same_value_label=sum(any(canon(v)[:2]==canon(w)[:2] for w in t['x']['O']) for t in rows for v in t['add']),
            literal_null_label=sum(v[1].casefold()=='null' for t in rows for v in t['y']),
            duplicated_full=sum(len(set(map(canon,r['y'])))!=len(r['y']) for r in rows),
            row_digest=dig([[r['uid'],dig(r['x']),dig(r['y'])] for r in rows]))
    stats.update(v2=labels,synthetic_loss=loss.verify(),forwards=0,real_tokenizer=False)
    for off in (0,320,480):
        g=packing.geometry([r['cap']-off for r in rs['fit']])
        g.pop('per_source')
        stats['scenario_Lmax_minus_'+str(off)]=g
    return stats
if __name__=='__main__':print(json.dumps(run(),indent=2,sort_keys=True))
