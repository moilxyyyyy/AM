"""Real peft/transformers code paths on a tiny random Llama (no weights are downloaded or read)."""

from __future__ import annotations

import pytest
import torch
from transformers import LlamaConfig, LlamaForCausalLM

import synth
import test_training as training
from gmem.ab_b13 import train
from gmem.ab_b13.util import read_json


class TinyLlamaBackend(synth.FakeBackend):
    def load(self):
        torch.manual_seed(42)
        config = LlamaConfig(vocab_size=synth.VOCAB, hidden_size=16, intermediate_size=32, num_hidden_layers=1, num_attention_heads=2, num_key_value_heads=2, max_position_embeddings=8192)
        self.model = LlamaForCausalLM(config).to(torch.bfloat16)
        self.model.eval()
        return self


@pytest.mark.parametrize("role", ["illada", "ar"])
def test_save_reload_checkpoint_with_real_peft(tmp_path, role):
    from peft import PeftModel
    from peft.utils import get_peft_model_state_dict

    ctx = synth.make_ctx(tmp_path)
    rows = training.build_world(ctx)
    _rows, sources = train.load_train_inputs(ctx)
    train.seed_all(42)
    backend, model, info = train.build_model(TinyLlamaBackend, role, "unused", "cpu")
    assert info["lora_tensors"] == 14 and info["checkpointing"]["enabled"]
    optimizer = train.optimizer_for(model, ctx.cfg["training"])
    frozen = train.frozen_digest(model)
    exposures = train.Exposures("FIX" if role == "illada" else "AR", rows, sources, backend.tokenizer, synth.MASK if role == "illada" else None, ctx.cfg["noise"], train.expected_masks(ctx))
    holder: dict = {}
    model.register_forward_pre_hook(train.capture_hook(holder), with_kwargs=True)
    plan = train.step_schedule(len(rows))[:1]
    seen: list = []
    train.run_steps(model, optimizer, exposures, plan, holder, ctx.cfg["training"], lambda r: None, seen.append)
    assert seen[0]["nonzero_grad"] and train.frozen_digest(model) == frozen

    blob = {"adapter": train.lora_state(model), "optimizer": optimizer.state_dict(), "rng": train.rng_state(), "code_lock_sha256": "c", "config_sha256": "d", "global_step": 1}
    train.save_checkpoint(tmp_path / "ckpt", blob, epoch_end=False)
    backend2, model2, _ = train.build_model(TinyLlamaBackend, role, "unused", "cpu")
    optimizer2 = train.optimizer_for(model2, ctx.cfg["training"])
    train.restore(model2, optimizer2, train.load_checkpoint(tmp_path / "ckpt"), {"code_lock_sha256": "c", "config_sha256": "d"})
    assert train.state_digest(train.lora_state(model2).items()) == train.state_digest(blob["adapter"].items())

    uid, ids, positions, truth = train.final_probe_canvas(ctx, role, backend.tokenizer, rows, sources)
    model.eval()
    adapter = tmp_path / "adapter"
    model.save_pretrained(adapter)
    assert (adapter / "adapter_model.safetensors").is_file() and read_json(adapter / "adapter_config.json")["r"] == 16
    saved = {k: v.detach().cpu().clone() for k, v in get_peft_model_state_dict(model).items()}
    with torch.no_grad():
        full, selected = train.logits_at(model, ids, positions, role)
    assert train.compare_logits(full, selected, truth)["allclose"]
    fresh = TinyLlamaBackend(role, "unused", "cpu").load()
    reloaded = PeftModel.from_pretrained(fresh.model, adapter)
    reloaded.eval()
    loaded = get_peft_model_state_dict(reloaded)
    assert train.state_digest(loaded.items()) == train.state_digest(saved.items())
    assert reloaded.active_adapter == "default"
    with torch.no_grad():
        again, _ = train.logits_at(reloaded, ids, positions, role)
    assert train.compare_logits(full, again, truth)["allclose"]
