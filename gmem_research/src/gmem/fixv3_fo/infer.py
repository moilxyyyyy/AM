"""Native joint decode with rank logs. Does not read gold or the other arm."""

from __future__ import annotations

import json
import math
from pathlib import Path
from types import SimpleNamespace

from gmem.fixv3_fo.io_safe import require, sha_file, write_json, write_jsonl


def decode_one(backend, tok, record, banned):
    import torch
    from gmem.ab.panel import digest
    from gmem.ab_b13.freeze import pseudo_source
    from gmem.experiment.h_explore_eval_generate import _choose, _dlm_fill_ids

    ids, slots = _dlm_fill_ids(SimpleNamespace(tokenizer=tok, mask_id=5), pseudo_source(record), record["plan"], record["plan"]["n"])
    require(len(ids) <= 8192, "HOLD_DATA", "length")
    x = list(ids)
    pool = [q for slot in slots for q in slot]
    trace = []
    forwards = 0
    for t in range(1, 65):
        free = [q for q in pool if x[q] == 5]
        left = 65 - t
        k = (len(free) + left - 1) // left if free else 0
        tensor = torch.tensor(x, dtype=torch.long, device=backend.device)
        with torch.inference_mode():
            logits = backend.aligned_logits(tensor)
        forwards += 1
        require(logits.shape[-1] == 155136, "HOLD_ENV", "vocab")
        nonfinite = int((~torch.isfinite(logits[pool].float())).sum().item())
        require(nonfinite == 0, "HOLD_NUMERIC", "nonfinite")
        rank = []
        current = {}
        for q in free:
            ent, best = _choose(logits[q], banned, 2)
            rank.append([q, int(best), float(ent).hex()])
            current[q] = int(best)
        rank.sort(key=lambda a: (float.fromhex(a[2]), a[0]))
        chosen = rank[:k]
        commits = [[q, current[q]] for q, _id, _h in chosen]
        before = [next((i for i, q in enumerate(slot) if x[q] == 2), None) for slot in slots]
        y = list(x)
        for q, v in commits:
            require(y[q] == 5, "HOLD_REPLAY", "overwrite")
            y[q] = v
        after = [next((i for i, q in enumerate(slot) if y[q] == 2), None) for slot in slots]
        trace.append({"t": t, "x_sha256": digest(x), "z_sha256": digest(y), "free": len(free), "k": k,
                      "rank": rank, "commits": commits, "check_ids": [v for _q, v in commits],
                      "nonfinite_count": nonfinite, "forward_index": forwards, "eos_before": before, "eos_after": after})
        x = y
        del logits
    require(all(x[q] != 5 for q in pool), "HOLD_REPLAY", "mask remains")
    require(forwards == 64, "HOLD_REPLAY", "forwards")
    return {"input_sha256": digest(ids), "slot_positions": [[s[0], s[-1]] for s in slots],
            "slots": [{"index": n, "status": "GENERATED", "token_ids": [x[q] for q in slot]} for n, slot in enumerate(slots)],
            "forwards": forwards, "input_positions": forwards * len(ids), "trace": trace, "length": len(ids)}


def infer_arm(root: Path, arm: str, adapter: Path, seqs, out_root: Path, endpoint_digest: str):
    import torch
    from peft import PeftModel
    from peft.utils import get_peft_model_state_dict
    from transformers import AutoTokenizer
    from gmem.ab_b13.train import state_digest
    from gmem.models.adapters import Backend

    tok = AutoTokenizer.from_pretrained(str(root / "models/iLLaDA-8B-Instruct"), trust_remote_code=True, local_files_only=True)
    banned = (set(tok.all_special_ids) | {5}) - {2}
    inputs = [json.loads(line) for line in (root / "experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl").read_text().splitlines() if line]
    backend = Backend("illada", str(root / "models/iLLaDA-8B-Instruct"), "cuda:0")
    backend.load()
    model = PeftModel.from_pretrained(backend.model, str(adapter), is_trainable=False)
    model.eval()
    backend.model = model
    mounted = state_digest(get_peft_model_state_dict(model).items())
    require(mounted == endpoint_digest and model.active_adapter == "default", "HOLD_ENV", "mount")
    done = []
    for seq in seqs:
        dest = out_root / f"{seq:03d}"
        if dest.exists():
            continue
        rec = inputs[seq - 1]
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()
        got = decode_one(backend, tok, rec, banned)
        dest.mkdir(parents=True)
        write_jsonl(dest / "trace.jsonl", got["trace"])
        raw = {k: got[k] for k in ("input_sha256", "slot_positions", "slots", "forwards", "input_positions", "length")}
        raw.update({"arm": arm, "seq": seq, "request_id": rec["request_id"], "plan": rec["plan"], "mode": "joint", "steps": 64,
                    "trace_sha256": sha_file(dest / "trace.jsonl"), "adapter_digest": mounted})
        write_json(dest / "raw.json", raw)
        done.append(seq)
    require(state_digest(get_peft_model_state_dict(model).items()) == mounted, "HOLD_ENV", "exit mount")
    return done
