"""Joint decode on the new FILL canvas. Saves the first commit's full vocab row."""

from __future__ import annotations

import json
from pathlib import Path


def decode_one(backend, tok, record, arm, banned, row_dir: Path):
    import torch
    from gmem.ab.panel import digest
    from gmem.ab_b13.freeze import pseudo_source
    from gmem.experiment.h_explore_eval_generate import _choose
    from gmem.mixval.canvas import empty_fill

    ids, slots = empty_fill(tok, pseudo_source(record), record["plan"], arm)
    x = list(ids)
    pool = [q for slot in slots for q in slot]
    trace = []
    for t in range(1, 65):
        free = [q for q in pool if x[q] == 5]
        k = (len(free) + 64 - t) // (65 - t)
        tensor = torch.tensor(x, dtype=torch.long, device=backend.device)
        with torch.inference_mode():
            logits = backend.aligned_logits(tensor)
        if logits.shape[-1] != 155136 or not bool(torch.isfinite(logits[pool].float()).all()):
            raise RuntimeError("HOLD_NUMERIC")
        rank, current = [], {}
        for q in free:
            ent, best = _choose(logits[q], banned, 2)
            # independent legal argmax
            scores = logits[q].detach().float().clone()
            for v in banned:
                if v != 2 and 0 <= v < scores.numel():
                    scores[v] = float("-inf")
            legal = int(scores.argmax().item())
            if legal != int(best):
                raise RuntimeError("HOLD_REPLAY argmax")
            rank.append([q, int(best), float(ent).hex()])
            current[q] = int(best)
        rank.sort(key=lambda a: (float.fromhex(a[2]), a[0]))
        commits = [[q, current[q]] for q, _i, _h in rank[:k]]
        check_row = None
        if commits:
            q0 = commits[0][0]
            vec = logits[q0].detach().float().cpu().contiguous()
            row_dir.mkdir(parents=True, exist_ok=True)
            path = row_dir / f"t{t:02d}.f32"
            path.write_bytes(vec.numpy().astype("<f4").tobytes())
            check_row = {"q": q0, "sha256": __import__("hashlib").sha256(path.read_bytes()).hexdigest()}
        before = [next((i for i, q in enumerate(slot) if x[q] == 2), None) for slot in slots]
        y = list(x)
        for q, v in commits:
            if y[q] != 5:
                raise RuntimeError("HOLD_REPLAY overwrite")
            y[q] = v
        after = [next((i for i, q in enumerate(slot) if y[q] == 2), None) for slot in slots]
        trace.append({"t": t, "forward_index": t, "x_sha256": digest(x), "z_sha256": digest(y),
                      "free": len(free), "k": k, "rank": rank, "commits": commits,
                      "check_ids": [v for _q, v in commits], "nonfinite_count": 0,
                      "eos_before": before, "eos_after": after, "check_row": check_row})
        x = y
        del logits
    if any(x[q] == 5 for q in pool):
        raise RuntimeError("HOLD_REPLAY mask")
    return {"input_sha256": digest(ids), "length": len(ids), "slot_positions": [[s[0], s[-1]] for s in slots],
            "slots": [{"index": n, "token_ids": [x[q] for q in slot]} for n, slot in enumerate(slots)],
            "forwards": 64, "trace": trace}


def infer_arm(root: Path, arm: str, adapter: Path, seqs, out_root: Path, endpoint_digest: str, row_root: Path):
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
    if mounted != endpoint_digest or model.active_adapter != "default":
        raise RuntimeError("HOLD_ENV mount")
    done = []
    for seq in seqs:
        dest = out_root / f"{seq:03d}"
        if dest.exists():
            raise RuntimeError("HOLD_DRIFT published")
        rec = inputs[seq - 1]
        got = decode_one(backend, tok, rec, arm, banned, row_root / arm / f"{seq:03d}")
        dest.mkdir(parents=True)
        (dest / "trace.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in got["trace"]))
        raw = {k: got[k] for k in ("input_sha256", "length", "slot_positions", "slots", "forwards")}
        raw.update({"arm": arm, "seq": seq, "request_id": rec["request_id"], "plan": rec["plan"],
                    "adapter_digest": mounted, "trace_sha256": __import__("hashlib").sha256((dest / "trace.jsonl").read_bytes()).hexdigest()})
        (dest / "raw.json").write_text(json.dumps(raw, sort_keys=True) + "\n")
        receipt = {"arm": arm, "seq": seq, "request_id": rec["request_id"], "raw_sha256": __import__("hashlib").sha256((dest / "raw.json").read_bytes()).hexdigest(),
                   "trace_sha256": raw["trace_sha256"], "adapter_digest": mounted}
        (dest / "receipt.json").write_text(json.dumps(receipt, sort_keys=True) + "\n")
        done.append(seq)
    if state_digest(get_peft_model_state_dict(model).items()) != mounted:
        raise RuntimeError("HOLD_ENV exit")
    return done
