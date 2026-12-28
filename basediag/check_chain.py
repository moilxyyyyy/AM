"""Recompute public projections without weights. Never grants semantic or local-float approval."""
import sys
from pathlib import Path
from audit import inspect_results,read,need,MOUNTS,stamp

def verify(w,stage):
    root=Path(__file__).resolve().parents[1]
    phases=['plan','pilot','final']
    current=inspect_results(root,w,stage)
    prev={a:{} for a in MOUNTS}
    need(read(w/'proof/panel.json')==inspect_results(root,w,'panel'),'SOURCE')
    inv=read(w/'proof/assets.json')
    need(inv['stage']=='assets' and all(inv['verified_assets'][a][1]==MOUNTS[a] for a in ('TRI','AR')),'LOCAL_CLAIM')
    for ph in phases[:phases.index(stage)+1]:
        claim=read(w/'proof'/(ph+'.json'))
        need(claim['stage']==ph and claim['mode']=='LOCAL_CPU' and set(claim['arms'])==set(prev),'CLAIM')
        for arm,old in list(prev.items()):
            obj=claim['arms'][arm]
            files=obj['files']
            need(all(files.get(k)==v for k,v in old.items()),'MODIFIED_AFTER_'+ph)
            need((obj['requests'],obj['slots'])==dict(plan=(0,0),pilot=(4,5),final=(87,123))[ph],'COUNT')
            if ph=='plan':
                need(set(files)=={'plan.json'},'PLAN_FILES')
            if ph=='pilot':
                ids=read(w/'results'/arm/'pilot-session.json')['ids']
                need(set(files)=={'plan.json','pilot-session.json'}|{rid+'.json' for rid in ids},'PILOT_FILES')
            prev[arm]=files
    need(dict(current,mode='LOCAL_CPU')==claim,'PUBLIC_LOCAL_DRIFT')
    print(stage,'public_replay_sha256',stamp(current),'semantic NOT_ASSESSED')

if __name__=='__main__':
    verify(Path(sys.argv[1]),sys.argv[2])
