"""Only the frozen round-48 states, tokenizer plan and blind text enter this worker."""
import os,sys,time,json
from pathlib import Path
from pulse import run,require,stamp
from run_local import publish,canvas,MODELS


def main(step,w,a):
    import torch
    from gmem.models.adapters import Backend
    from gmem.ab_b13.train import state_digest
    from peft import PeftModel
    from peft.utils import get_peft_model_state_dict
    w,a=Path(w).resolve(),Path(a).resolve()
    plan=json.loads((w/'plan.json').read_bytes())
    blind=list(map(json.loads,(w/'blind.jsonl').read_bytes().splitlines()))
    states=json.loads((w/'states.json').read_bytes())
    jobs=list(zip(plan['rows'],blind,states,strict=True))
    require(step in ('pilot','rest') and len(jobs)==48,'PHASE')
    jobs=jobs[:8] if step=='pilot' else jobs[8:]
    require(torch.cuda.device_count()==1 and not any((w/'runs'/(c['id']+'.json')).exists()
            or (w/'rows'/c['id']).exists() for c,_,_ in jobs),'DEVICE_OR_DUP')
    start=time.time()
    backend=Backend('illada',str(a/'models'/MODELS['TRI']),'cuda:0').load()
    adapter=a/'.local_runs/fixv3_mix_value_only_01/train/TRI/adapter'
    require((adapter/'adapter_config.json').is_file(),'CONFIG')
    model=PeftModel.from_pretrained(backend.model,str(adapter),is_trainable=False,local_files_only=True)
    backend.model=model
    model.eval()
    def mounted():
        layers=[m for m in model.modules() if hasattr(m,'lora_A') and 'default' in m.lora_A]
        require(len(layers)==224 and all(not m.disable_adapters and not m.merged and
                'default' in m.active_adapters for m in layers),'ACTIVE')
        return state_digest(get_peft_model_state_dict(model).items())
    mount=mounted()
    require(mount=='da4ac33c402382b8cfcf77fcbfc82e05a2857581657b5f69d968139827a03510','MOUNT')
    tok=backend.tokenizer
    require(not model.training and backend.mask_id==5 and backend.eos_id==2 and
            sorted(set(tok.all_special_ids))==plan['special'],'MODEL')
    ban=(set(plan['special'])|{5})-{2}
    from gmem.experiment.h_explore_eval_generate import _choose
    def forward(x):
        y=backend.raw_logits(torch.tensor(x,device=backend.device,dtype=torch.long))
        require(y.shape==(len(x),155136) and bool(torch.isfinite(y[-96:]).all()),'LOGITS')
        return y
    def decode(ids):
        return tok.decode(ids,skip_special_tokens=False,clean_up_tokenization_spaces=False)
    with torch.inference_mode():
        for c,b,state in jobs:
            i=c['id']
            require(c==canvas(tok,b,False) and i==state['id'],'PLAN')
            x=c['prefix']+c['headers'][0]+state['slot']
            t=time.monotonic()
            r=run(x,forward,lambda row:_choose(row,ban,2),decode,ban,w/'rows'/i)
            publish(w/'runs'/(i+'.json'),dict(id=i,mount=mount,state=stamp(x),wall=time.monotonic()-t,**r))
            print(i,flush=True)
    require(mounted()==mount,'EXIT_MOUNT')
    publish(w/(step+'.json'),dict(start=start,end=time.time(),device=os.environ['CUDA_VISIBLE_DEVICES'],
            peak=int(torch.cuda.max_memory_allocated()),mount=mount,ids=[c['id'] for c,_,_ in jobs]))


if __name__=='__main__':main(*sys.argv[1:])
