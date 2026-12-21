"""Zero-shot A-Fill, D-Joint, and D-Serial for the MultiWOZ probe.

D-Joint and D-Serial share one Dream weight. The transfer count and the
entropy rule come from the pinned dllm sources. D-Serial adds an eligible
mask the stock infill call does not provide. Non-writable positions are
checked after every commit.
"""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import torch

from gmem.experiment.e1 import IntegrityError, ProbeError, build_messages, canvas_spans, decode_slot, split_steps

_VENDOR_READY = False


def load_vendor_kernels(vendor_root: Path):
    """Import the pinned sampler pieces without executing dllm's eval imports."""
    global _VENDOR_READY
    root = Path(vendor_root) / "dllm" / "dllm"
    if not (root / "core").is_dir():
        root = Path(vendor_root) / "dllm"
    if not (root / "core").is_dir():
        raise ProbeError(f"pinned dllm tree is missing: {root}")

    def preload(name: str, path: Path) -> None:
        if name in sys.modules:
            return
        module = types.ModuleType(name)
        module.__path__ = [str(path)]
        module.__package__ = name
        sys.modules[name] = module

    preload("dllm", root)
    preload("dllm.core", root / "core")
    preload("dllm.core.samplers", root / "core" / "samplers")
    preload("dllm.core.schedulers", root / "core" / "schedulers")
    preload("dllm.pipelines", root / "pipelines")
    preload("dllm.pipelines.dream", root / "pipelines" / "dream")
    preload("dllm.pipelines.dream.models", root / "pipelines" / "dream" / "models")

    def load(name: str, path: Path):
        if name in sys.modules and not isinstance(sys.modules[name], types.ModuleType):
            raise ProbeError(f"module name is occupied: {name}")
        if name in sys.modules and hasattr(sys.modules[name], "__file__"):
            return sys.modules[name]
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise ProbeError(f"cannot load {path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module

    alpha = load("dllm.core.schedulers.alpha", root / "core" / "schedulers" / "alpha.py")
    package = sys.modules["dllm.core.schedulers"]
    package.BaseAlphaScheduler = alpha.BaseAlphaScheduler
    package.LinearAlphaScheduler = alpha.LinearAlphaScheduler
    load(
        "dllm.pipelines.dream.models.generation_utils",
        root / "pipelines" / "dream" / "models" / "generation_utils.py",
    )
    utils = load("dllm.core.samplers.utils", root / "core" / "samplers" / "utils.py")
    sampler = load("dllm.pipelines.dream.sampler", root / "pipelines" / "dream" / "sampler.py")
    _VENDOR_READY = True
    return alpha.LinearAlphaScheduler, utils.get_num_transfer_tokens, sampler.sample_tokens


def _ban(logits: torch.Tensor, banned: list[int]) -> torch.Tensor:
    if not banned:
        return logits
    banned_ids = [token for token in banned if token is not None and token >= 0]
    if not banned_ids:
        return logits
    blocked = logits.clone()
    blocked[..., banned_ids] = torch.finfo(blocked.dtype).min
    return blocked


def _logits_of(output):
    if hasattr(output, "logits"):
        return output.logits
    return output[0]


def shift_logits(logits: torch.Tensor) -> torch.Tensor:
    return torch.cat([logits[:, :1], logits[:, :-1]], dim=1)


def special_ids(tokenizer) -> dict:
    eos = tokenizer.eos_token_id
    mask = getattr(tokenizer, "mask_token_id", None)
    if eos is None:
        raise ProbeError("tokenizer has no eos_token_id")
    banned = []
    for token_id in tokenizer.all_special_ids:
        if token_id is None or token_id == eos:
            continue
        banned.append(int(token_id))
    if mask is not None and int(mask) not in banned and int(mask) != eos:
        banned.append(int(mask))
    return {"eos": int(eos), "mask": None if mask is None else int(mask), "banned": sorted(set(banned))}


def prompt_ids(tokenizer, example: dict) -> list[int]:
    messages = build_messages(example)
    encoded = tokenizer.apply_chat_template(messages, add_generation_prompt=True, tokenize=True)
    if hasattr(encoded, "tolist"):
        encoded = encoded.tolist()
    if encoded and isinstance(encoded[0], list):
        encoded = encoded[0]
    return [int(token) for token in encoded]


def _assert_unchanged(before: torch.Tensor, after: torch.Tensor, allowed: set[int]) -> None:
    if before.shape != after.shape:
        raise IntegrityError("canvas length changed")
    changed = (before != after).nonzero(as_tuple=False)
    for position in changed[:, -1].tolist():
        if int(position) not in allowed:
            raise IntegrityError(f"fixed position {int(position)} changed")


@torch.inference_mode()
def denoise_spans(
    model,
    token_ids: list[int],
    writable: list[int],
    steps: int,
    mask_id: int,
    banned: list[int],
    scheduler,
    get_num_transfer_tokens,
    sample_tokens,
    device: torch.device,
) -> tuple[list[int], list[dict], int]:
    """Fill ``writable`` mask positions. Every other position must stay put."""
    if steps < 1:
        raise ProbeError("denoise steps must be positive")
    x = torch.tensor([token_ids], dtype=torch.long, device=device)
    active = torch.zeros_like(x, dtype=torch.bool)
    if writable:
        active[0, writable] = True
    initial_masks = active & (x == mask_id)
    if int(initial_masks.sum().item()) == 0:
        return token_ids, [], 0
    schedule = get_num_transfer_tokens(initial_masks, steps, scheduler, stochastic=False)
    commits = []
    forwards = 0
    for step in range(int(schedule.size(1))):
        frozen = x.clone()
        mask_index = active & (x == mask_id)
        remaining = int(mask_index.sum().item())
        if remaining == 0:
            break
        # No padding in this canvas, and Dream's SDPA rejects an integer mask.
        output = model(input_ids=x, attention_mask=None, use_cache=False)
        forwards += 1
        logits = _ban(shift_logits(_logits_of(output)), banned)
        confidence, sampled = sample_tokens(
            logits[mask_index],
            temperature=0,
            top_p=None,
            top_k=None,
            neg_entropy=True,
        )
        full = torch.full((x.shape[1],), -torch.inf, device=device, dtype=logits.dtype)
        full[mask_index[0]] = confidence
        n_transfer = min(int(schedule[0, step].item()), remaining)
        allowed: set[int] = set()
        if n_transfer > 0:
            _scores, chosen = torch.topk(full, n_transfer)
            chosen_positions = [int(item) for item in chosen.tolist()]
            eligible = {int(item) for item in mask_index[0].nonzero(as_tuple=False).flatten().tolist()}
            if not set(chosen_positions) <= eligible:
                raise IntegrityError("commit left the eligible mask")
            sampled_full = torch.full_like(x, mask_id)
            sampled_full[mask_index] = sampled.to(sampled_full.dtype)
            x[0, chosen] = sampled_full[0, chosen]
            allowed = set(chosen_positions)
            commits.append({"step": step, "positions": chosen_positions, "tokens": [int(x[0, pos].item()) for pos in chosen_positions]})
        _assert_unchanged(frozen, x, allowed)
    residue = active & (x == mask_id)
    if int(residue.sum().item()) != 0:
        raise IntegrityError("mask residue remained in an eligible slot")
    return [int(item) for item in x[0].tolist()], commits, forwards


def _read_slots(token_ids: list[int], spans: list[dict], eos_id: int, mask_id: int, decode) -> list[dict]:
    slots = []
    for span in spans:
        start, end = span["value"]
        header_start, header_end = span["header"]
        edge_start, edge_end = span["delimiter"]
        value_ids = token_ids[start:end]
        if mask_id in value_ids:
            raise IntegrityError("mask residue remained inside a slot")
        if token_ids[header_start:header_end] != span["header_ids"]:
            raise IntegrityError("slot header moved")
        if token_ids[edge_start:edge_end] != span["delimiter_ids"]:
            raise IntegrityError("slot delimiter moved")
        slots.append(decode_slot(value_ids, eos_id, decode))
    return slots


def _attach_fixed(spans: list[dict], canvas: list[int]) -> list[dict]:
    attached = []
    for span in spans:
        item = dict(span)
        item["header_ids"] = canvas[span["header"][0] : span["header"][1]]
        item["delimiter_ids"] = canvas[span["delimiter"][0] : span["delimiter"][1]]
        attached.append(item)
    return attached


@torch.inference_mode()
def dream_fill(
    model,
    tokenizer,
    example: dict,
    width: int,
    steps_per_slot: list[int] | None,
    total_steps: int,
    vendor_root: Path,
    serial: bool,
) -> dict:
    keys = list(example.get("keys") or [])
    if not keys:
        return {"values": [], "slots": [], "gpu_seconds": 0.0, "requested_steps": 0, "forward_steps": 0, "commits": 0, "trace": []}
    ids = special_ids(tokenizer)
    if ids["mask"] is None:
        raise ProbeError("Dream tokenizer has no mask_token_id")
    scheduler_cls, transfer, sample = load_vendor_kernels(vendor_root)
    encode = lambda text: tokenizer.encode(text, add_special_tokens=False)
    canvas, spans = canvas_spans(keys, width, encode, ids["mask"])
    spans = _attach_fixed(spans, canvas)
    full = prompt_ids(tokenizer, example) + canvas
    offset = len(full) - len(canvas)
    device = next(model.parameters()).device
    starter, ender = torch.cuda.Event(True), torch.cuda.Event(True)
    torch.cuda.synchronize(device)
    starter.record()
    forwards = 0
    traces = []
    if not serial:
        writable = []
        for span in spans:
            writable.extend(range(offset + span["value"][0], offset + span["value"][1]))
        full, commits, forwards = denoise_spans(
            model, full, writable, total_steps, ids["mask"], ids["banned"], scheduler_cls(), transfer, sample, device
        )
        traces.append({"slot": "all", "commits": commits})
    else:
        if steps_per_slot is None or len(steps_per_slot) != len(spans):
            raise ProbeError("serial step list does not match the slots")
        for index, span in enumerate(spans):
            writable = list(range(offset + span["value"][0], offset + span["value"][1]))
            full, commits, used = denoise_spans(
                model,
                full,
                writable,
                steps_per_slot[index],
                ids["mask"],
                ids["banned"],
                scheduler_cls(),
                transfer,
                sample,
                device,
            )
            forwards += used
            traces.append({"slot": index, "commits": commits})
    ender.record()
    torch.cuda.synchronize(device)
    decode = lambda tokens: tokenizer.decode(tokens, skip_special_tokens=True)
    slots = _read_slots(full[offset:], spans, ids["eos"], ids["mask"], decode)
    return {
        "values": [slot["value"] for slot in slots],
        "slots": slots,
        "gpu_seconds": starter.elapsed_time(ender) / 1000.0,
        "requested_steps": total_steps if not serial else sum(steps_per_slot or []),
        "forward_steps": forwards,
        "commits": sum(len(item["commits"]) for item in traces),
        "trace": traces,
        "token_ids": full[offset:],
    }


def _absorb(model, token_ids: torch.Tensor, attention: torch.Tensor, past):
    output = model(input_ids=token_ids, attention_mask=attention, past_key_values=past, use_cache=True)
    return output.past_key_values, attention, _logits_of(output)[:, -1, :]


def _extend_mask(attention: torch.Tensor, n_new: int) -> torch.Tensor:
    extra = torch.ones((1, n_new), dtype=attention.dtype, device=attention.device)
    return torch.cat([attention, extra], dim=1)


@torch.inference_mode()
def afill(
    model,
    tokenizer,
    example: dict,
    width: int,
) -> dict:
    """Greedy causal fill. The program, not the model, appends the next slot header."""
    keys = list(example.get("keys") or [])
    if not keys:
        return {
            "values": [],
            "slots": [],
            "gpu_seconds": 0.0,
            "requested_steps": 0,
            "forward_steps": 0,
            "commits": 0,
            "recomputed_prefix": False,
        }
    ids = special_ids(tokenizer)
    encode = lambda text: tokenizer.encode(text, add_special_tokens=False)
    device = next(model.parameters()).device
    sequence = prompt_ids(tokenizer, example)
    forwards = 0
    slots = []
    starter, ender = torch.cuda.Event(True), torch.cuda.Event(True)
    torch.cuda.synchronize(device)
    starter.record()
    past = None
    attention = None
    pending_logits = None
    use_cache = True
    prefix = torch.tensor([sequence], dtype=torch.long, device=device)
    attention = torch.ones_like(prefix)
    try:
        past, attention, pending_logits = _absorb(model, prefix, attention, None)
        forwards += 1
    except Exception:
        use_cache = False
        past = None
        attention = None
    for index, key in enumerate(keys):
        header = encode(f"[{index}] {key}: ")
        delimiter = encode("\n")
        if not use_cache:
            sequence.extend(header)
            running = torch.tensor([sequence], dtype=torch.long, device=device)
            attention = torch.ones_like(running)
            output = model(input_ids=running, attention_mask=attention, use_cache=False)
            forwards += 1
            pending_logits = _logits_of(output)[:, -1, :]
        else:
            piece = torch.tensor([header], dtype=torch.long, device=device)
            attention = _extend_mask(attention, piece.shape[1])
            past, attention, pending_logits = _absorb(model, piece, attention, past)
            forwards += 1
        generated: list[int] = []
        has_eos = False
        for _ in range(width):
            next_id = int(torch.argmax(_ban(pending_logits, ids["banned"]), dim=-1).item())
            generated.append(next_id)
            if not use_cache:
                sequence.append(next_id)
            if next_id == ids["eos"]:
                has_eos = True
                if use_cache:
                    step = torch.tensor([[next_id]], dtype=torch.long, device=device)
                    attention = _extend_mask(attention, 1)
                    past, attention, pending_logits = _absorb(model, step, attention, past)
                    forwards += 1
                break
            if use_cache:
                step = torch.tensor([[next_id]], dtype=torch.long, device=device)
                attention = _extend_mask(attention, 1)
                past, attention, pending_logits = _absorb(model, step, attention, past)
                forwards += 1
            else:
                running = torch.tensor([sequence], dtype=torch.long, device=device)
                attention = torch.ones_like(running)
                output = model(input_ids=running, attention_mask=attention, use_cache=False)
                forwards += 1
                pending_logits = _logits_of(output)[:, -1, :]
        if not use_cache:
            sequence.extend(delimiter)
        else:
            edge = torch.tensor([delimiter], dtype=torch.long, device=device)
            attention = _extend_mask(attention, edge.shape[1])
            past, attention, pending_logits = _absorb(model, edge, attention, past)
            forwards += 1
        content = generated[:-1] if has_eos else generated
        decode = lambda tokens: tokenizer.decode(tokens, skip_special_tokens=True)
        slots.append(decode_slot(content + ([ids["eos"]] if has_eos else []), ids["eos"], decode))
    ender.record()
    torch.cuda.synchronize(device)
    return {
        "values": [slot["value"] for slot in slots],
        "slots": slots,
        "gpu_seconds": starter.elapsed_time(ender) / 1000.0,
        "requested_steps": width * len(keys),
        "forward_steps": forwards,
        "commits": sum(slot["n_tokens"] for slot in slots),
        "recomputed_prefix": not use_cache,
    }


def serial_budgets(total: int, n_slots: int, natural: bool) -> list[int]:
    if natural:
        if total < 1:
            raise ProbeError("natural step budget must be positive")
        return [total for _ in range(n_slots)]
    return split_steps(total, n_slots)
