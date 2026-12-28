"""Model-side entry. Reads a blind panel only, no scoring or answer keys."""
import os, sys, time, json
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'basediag'))
from run_local import canvas,run_one,MODELS,publish,stamp,sha,require

def prepare(tok,b,ar,phase):
    if phase=='free':
        return canvas(tok,b,ar)
    text=tok.apply_chat_template([{'role':'user','content':b['content']}],add_generation_prompt=True,
                                 tokenize=False,enable_thinking=False)
    encode=lambda s:list(tok.encode(s,add_special_tokens=False))
    x=encode(text)
    labels=[encode(v) for v in 'ABCD']
    require(all(len(v)==1 for v in labels) and len(set(t[0] for t in labels))==4,'LETTERS')
    require(all(encode(text+v)==x+a for v,a in zip('ABCD',labels)),'BOUNDARY')
    if not ar:
        require(5 not in x,'MASK')
        x.append(5)
    require(len(x)+int(ar)<=8192,'LENGTH')
    return dict(id=b['id'],x=x,letters=[v[0] for v in labels])

def decision(c,row,arm,mount,folder):
    z=np.asarray(row,dtype='<f4')
    require(z.shape==((152064 if arm=='AR' else 155136),) and np.isfinite(z).all(),'ROW')
    folder.mkdir(parents=True)
    binary=z.tobytes()
    (folder/'1.f32').write_bytes(binary)
    scores=z[c['letters']].tolist()
    return dict(id=c['id'],arm=arm,mount=mount,canvas=stamp(c),row=sha(binary),scores=scores,
                top=int(z.argmax()),winner=int(np.argmax(scores)),ties=scores.count(max(scores)))

def main(phase,step,arm,w,a):
    w,a=Path(w).resolve(),Path(a).resolve()
    out=w/phase/arm
    blind=[json.loads(x) for x in (w/phase/'panel/blind.jsonl').read_bytes().splitlines()]
    ar=arm=='AR'
    model_dir=a/'models'/MODELS[arm]
    if step=='plan':
        from transformers import AutoTokenizer
        tok=AutoTokenizer.from_pretrained(str(model_dir),trust_remote_code=not ar,local_files_only=True)
        out.mkdir()
        publish(out/'plan.json',dict(arm=arm,rows=[prepare(tok,b,ar,phase) for b in blind],
                eos=tok.eos_token_id,special=sorted(set(tok.all_special_ids))))
        return
    import torch
    from gmem.models.adapters import Backend
    from gmem.ab_b13.train import state_digest
    from peft import PeftModel
    from peft.utils import get_peft_model_state_dict
    require(torch.cuda.device_count()==1,'DEVICE')
    plan=json.loads((out/'plan.json').read_bytes())
    jobs=[(c,b) for i,(c,b) in enumerate(zip(plan['rows'],blind,strict=True))
          if ((i<4 if phase=='free' else i<32 or i>=384)==(step=='pilot'))]
    require(len(jobs)=={'free':{'pilot':4,'rest':44},'choice':{'pilot':48,'rest':352}}[phase][step],'COUNT')
    require(not any((out/(c['id']+'.json')).exists() for c,b in jobs),'EXISTS')
    start=time.time()
    backend=Backend('ar' if ar else 'illada',str(model_dir),'cuda:0').load()
    model=backend.model
    mount='BASE'
    if arm!='BASE':
        folder=a/('experiment_artifacts/ab_maskfix_b13/train/AR/adapter' if ar else
                  '.local_runs/fixv3_mix_value_only_01/train/TRI/adapter')
        expected=('427eec567d979fcb3a891d95b44a71932e304fc2e34acabcfa7fa7143a199b6d' if ar else
                  'da4ac33c402382b8cfcf77fcbfc82e05a2857581657b5f69d968139827a03510')
        require((folder/'adapter_config.json').is_file(),'ADAPTER')
        model=PeftModel.from_pretrained(model,str(folder),is_trainable=False,local_files_only=True)
        backend.model=model
        def mounted():
            layers=[m for m in model.modules() if hasattr(m,'lora_A') and 'default' in m.lora_A]
            require(len(layers)==(196 if ar else 224) and all(not m.disable_adapters and not m.merged and
                    'default' in m.active_adapters for m in layers),'ACTIVE')
            return state_digest(get_peft_model_state_dict(model).items())
        mount=mounted()
        require(mount==expected,'TENSOR_DIGEST')
    model.eval()
    require(not model.training and backend.eos_id==plan['eos'] and
            sorted(set(backend.tokenizer.all_special_ids))==plan['special'],'CONFIG')
    with torch.inference_mode():
        for c,b in jobs:
            require(c==prepare(backend.tokenizer,b,ar,phase),'PLAN')
            target=w/'rows'/phase/arm/c['id']
            t=time.monotonic()
            if phase=='free':
                r=run_one(backend,c,arm,mount,target)
            else:
                # Actual unshifted final position: AR predicts next, iLLaDA fills this mask.
                row=backend.raw_logits(torch.tensor(c['x'],device=backend.device,dtype=torch.long))[-1]
                r=decision(c,row.float().cpu().numpy(),arm,mount,target)
                del row
            r['wall']=time.monotonic()-t
            publish(out/(c['id']+'.json'),r)
            print(c['id'],flush=True)
    require(arm=='BASE' or mounted()==mount,'EXIT_MOUNT')
    publish(out/(step+'.json'),dict(ids=[c['id'] for c,b in jobs],mount=mount,start=start,end=time.time(),
             device=os.environ['CUDA_VISIBLE_DEVICES'],peak=int(torch.cuda.max_memory_allocated())))

if __name__=='__main__':
    main(*sys.argv[1:])
