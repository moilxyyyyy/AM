"""The only allowed generation loop (§4.1): joint reveal, second forward, per-slot projection."""

from __future__ import annotations

import time

MASK, EOS = 5, 2


def first_eos(tokens) -> int | None:
    return tokens.index(EOS) if EOS in tokens else None


def decode_request(backend, record, store, ops) -> dict:
    """``ops`` bundles the reused operators so tests can drive the loop with synthetic logits."""
    import torch

    tok = backend.tokenizer
    n = record["plan"]["n"]
    ids, slots = ops.fill_ids(backend, ops.pseudo_source(record), record["plan"], n)
    require_len = len(ids) <= 8192
    if not require_len:
        raise RuntimeError("input overflow")
    banned = set(tok.all_special_ids or []) | {MASK}
    vocab = None
    x = list(ids)
    rounds, forwards, input_positions = [], 0, 0
    ops.reset(store)
    try:
        for t in range(1, 65):
            left = 65 - t
            free = [p for s in slots for p in s if x[p] == MASK]
            if not free:
                raise RuntimeError(f"no free position before round {t}")
            x_before = list(x)
            L1 = ops.aligned(backend, x)
            forwards += 1
            input_positions += len(x)
            vocab = L1.shape[1]
            ops.check_finite(L1, slots)
            rank = []
            for p in free:
                entropy, token = ops.choose(L1[p], banned, EOS)
                rank.append((float(entropy), int(token), p))
            del L1
            rank.sort(key=lambda row: (row[0], row[2]))
            k = (len(free) + left - 1) // left
            y = list(x)
            for _e, token, p in rank[:k]:
                if y[p] != MASK or token == MASK or (token != EOS and token in banned):
                    raise RuntimeError("illegal reveal")
                y[p] = token
            L2 = ops.aligned(backend, y)
            forwards += 1
            input_positions += len(y)
            ops.check_finite(L2, slots)
            z = list(y)
            ends = []
            for pos in slots:
                m = torch.tensor([y[p] == MASK for p in pos], dtype=torch.bool, device=L2.device)
                path, end = ops.decode_block(store, L2[pos], m, store.initial_state, remaining_tokens=0, require_complete=True, greedy=False, defer_validation=True)
                a = path.detach().cpu().tolist()
                ends.append(int(end))
                if len(a) != 96:
                    raise RuntimeError("projection length")
                for p, v in zip(pos, a):
                    z[p] = int(v)
            del L2
            pool = {p for s in slots for p in s}
            if any(z[i] != ids[i] for i in range(len(ids)) if i not in pool):
                raise RuntimeError("fixed region changed")
            if [p for p in pool if y[p] == MASK] != [p for p in pool if z[p] == MASK]:
                raise RuntimeError("projection changed the mask set")
            if any(not 0 <= v < vocab for p in pool for v in (y[p], z[p])):
                raise RuntimeError("token outside vocabulary")
            if any(e not in store.final_states for e in ends):
                raise RuntimeError("projection end state not accepting")
            edits = [[p, y[p], z[p]] for p in sorted(pool) if y[p] != z[p]]
            rounds.append({
                "t": t, "active": list(range(n)), "left": left, "free_before": len(free), "k": k,
                "x_sha256": ops.digest(x_before), "y_sha256": ops.digest(y), "z_sha256": ops.digest(z),
                "rank": [[p, token, e.hex()] for e, token, p in rank], "commits": [[p, token] for _e, token, p in rank[:k]],
                "edits": edits, "end_states": ends,
                "eos_x": [first_eos([x_before[p] for p in s]) for s in slots],
                "eos_y": [first_eos([y[p] for p in s]) for s in slots],
                "eos_z": [first_eos([z[p] for p in s]) for s in slots],
                "finite_1": True, "finite_2": True, "forward_indices": [2 * t - 1, 2 * t],
            })
            x = z
        ops.validate(store, backend.device)
    except Exception:
        try:
            ops.validate(store, backend.device)
        except Exception:
            pass
        ops.reset(store)
        raise
    finally:
        ops.reset(store)
    pool = [p for s in slots for p in s]
    if any(x[p] == MASK for p in pool):
        raise RuntimeError("residual MASK")
    slots_out = []
    for j, s in enumerate(slots):
        tokens = [x[p] for p in s]
        cut = first_eos(tokens)
        text = tok.decode(tokens if cut is None else tokens[:cut], skip_special_tokens=True)
        slots_out.append({"index": j, "status": "GENERATED", "token_ids": tokens, "text": text})
    return {"ids": ids, "slots": slots, "final": x, "rounds": rounds, "slot_rows": slots_out, "forwards": forwards, "input_positions": input_positions}


class RealOps:
    """Production operators: the B13 canvas, the BASE _choose and the vendor projection."""

    def __init__(self):
        import torch
        from models.constrained_decode import decode_block, reset_decode_validation, validate_decode_block

        from gmem.ab.panel import digest
        from gmem.ab_b13.freeze import pseudo_source
        from gmem.experiment.h_explore_eval_generate import _choose, _dlm_fill_ids

        self.torch = torch
        self.digest, self.pseudo_source, self.choose = digest, pseudo_source, _choose
        self._fill, self._decode, self._reset, self._validate = _dlm_fill_ids, decode_block, reset_decode_validation, validate_decode_block

    def fill_ids(self, backend, source, plan, n):
        return self._fill(backend, source, plan, n)

    def aligned(self, backend, ids):
        torch = self.torch
        logits = backend.aligned_logits(torch.tensor(ids, dtype=torch.long, device=backend.device))
        if tuple(logits.shape[:1]) != (len(ids),) or logits.dim() != 2:
            raise RuntimeError(f"logits shape {tuple(logits.shape)}")
        return logits

    def check_finite(self, logits, slots):
        torch = self.torch
        index = [p for s in slots for p in s]
        if not bool(torch.isfinite(logits[index].float()).all()):
            raise RuntimeError("non-finite logits")

    def decode_block(self, *a, **kw):
        return self._decode(*a, **kw)

    def reset(self, store):
        self._reset(store)

    def validate(self, store, device):
        self._validate(store, device)


def timed(fn):
    started = time.perf_counter()
    out = fn()
    return out, time.perf_counter() - started
