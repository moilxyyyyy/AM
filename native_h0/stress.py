"""A synthetic partition of the historical cap, never a claim about actual tokens."""
from audit import *
import packing
def simulate():
    rs=check(read())['fit']
    # Stress fixture: 320 response positions incl EOS. No tokenizer/model or original IDs.
    pairs=[(r['cap']-640,319) for r in rs]
    ids=[[7]*a+[8]*b+[2] for a,b in pairs]
    s=packing.probes(pairs,ids)
    c=s['stats']
    need(c['eos']==3708 and c['answer']==319*3708 and c['prompt']==12*sum(a for a,b in pairs),'TOKEN_COUNT')
    need(c['intact_answer_masked']<=c['answer_masked_with_prompt']<=c['answer_masked'],'MASK_COUNTS')
    s.pop('per_source')
    return dict(kind='SYNTHETIC_LMAX_MINUS_320',forwards=0,**s)
if __name__=='__main__':print(json.dumps(simulate(),indent=2,sort_keys=True))
