"""Blind TRI generation. No keys, previous trajectories, old states or scoring."""
import sys,os,time,json,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'basediag'))
from run_local import canvas,run_one,publish,MODELS,require

def check_input(d,blind_sha,plan_sha):
    # Read only the blind material. Do not open any prior outputs or pair keys.
    for k,expected in [('blind.jsonl',blind_sha),('plan.json',plan_sha)]:
        require(hashlib.sha256((d/k).read_bytes()).hexdigest()==expected,'FROZEN_INPUT')

def jobs(stage,d,w):
    require(stage in ('pilot','rest'),'STAGE')
    blind=list(map(json.loads,(d/'blind.jsonl').read_bytes().splitlines()))
    plan=json.loads((d/'plan.json').read_bytes())
    items=list(zip(plan['rows'],blind,strict=True))
    require(len(items)==242 and all(c['id']==b['id'] and b['n']==1 for c,b in items),'INPUT')
    todo=items[:26] if stage=='pilot' else items[26:]
    require(all(not (d/'runs'/(c['id']+'.json')).exists() and not (w/'rows'/c['id']).exists()
                for c,b in todo),'EXISTS')
    return todo

def main(stage,folder,assets):
    w=Path(folder)
    d=w/'public'
    gpu=os.environ['CUDA_VISIBLE_DEVICES']
    require(w==Path('/data/lxy/agent_memory/.local_runs/memory_evidence_localization_01') and
            assets=='/data/lxy/agent_memory' and gpu.startswith('GPU-') and
            os.environ['HF_HUB_OFFLINE']=='1' and not sys.flags.optimize,'ENV')
    before='plan' if stage=='pilot' else 'pilot'
    parent=hashlib.sha256((d/(before+'.lock')).read_bytes()).hexdigest()
    require(parent==os.environ['PRIOR_LOCK'] and not (d/(stage+'.lock')).exists(),'PRIOR')
    check_input(d,os.environ['BLIND_SHA'],os.environ['PLAN_SHA'])
    todo=jobs(stage,d,w)
    with (w/'logs'/(stage+'.worker')).open('x') as f:f.write(parent+'\n')
    import torch
    from gmem.models.adapters import Backend
    from gmem.ab_b13.train import state_digest
    from peft import PeftModel
    from peft.utils import get_peft_model_state_dict
    require(torch.cuda.device_count()==1,'DEVICE')
    name=torch.cuda.get_device_name(0)
    require('A100' in name and torch.cuda.get_device_capability(0)==(8,0),'A100')
    a=Path(assets)
    start=time.time()
    backend=Backend('illada',str(a/'models'/MODELS['TRI']),'cuda:0').load()
    adapter=a/'.local_runs/fixv3_mix_value_only_01/train/TRI/adapter'
    require((adapter/'adapter_config.json').is_file(),'ADAPTER')
    model=PeftModel.from_pretrained(backend.model,str(adapter),is_trainable=False,local_files_only=True)
    backend.model=model
    def mounted():
        layers=[m for m in model.modules() if hasattr(m,'lora_A') and 'default' in m.lora_A]
        require(len(layers)==224 and all(not m.disable_adapters and not m.merged and
                'default' in m.active_adapters for m in layers),'ACTIVE')
        return state_digest(get_peft_model_state_dict(model).items())
    mount=mounted()
    require(mount=='da4ac33c402382b8cfcf77fcbfc82e05a2857581657b5f69d968139827a03510','MOUNT')
    model.eval()
    require(not model.training and backend.eos_id==2 and backend.mask_id==5 and
            sorted(set(backend.tokenizer.all_special_ids))==[0,1,2,6],'CONFIG')
    with torch.inference_mode():
        for c,b in todo:
            require(canvas(backend.tokenizer,b,False)==c,'CANVAS')
            t=time.monotonic()
            r=run_one(backend,c,'TRI',mount,w/'rows'/c['id'])
            r['wall']=time.monotonic()-t
            publish(d/'runs'/(c['id']+'.json'),r)
            print(c['id'],flush=True)
    end_mount=mounted()
    require(end_mount==mount,'EXIT_MOUNT')
    publish(d/(stage+'.json'),dict(stage=stage,ids=[c['id'] for c,b in todo],mount=mount,
        exit_mount=end_mount,layers=224,device=int(os.environ['G0']),name=name,
        gpu_hash=hashlib.sha256(gpu.encode()).hexdigest(),start=start,end=time.time(),
        peak=int(torch.cuda.max_memory_allocated()),forwards=len(todo)*64))

if __name__=='__main__':main(*sys.argv[1:])
