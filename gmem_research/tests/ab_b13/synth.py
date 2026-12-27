"""Synthetic world for stage B tests: temporary roots, a character tokenizer and fake models.

Nothing here reads real data, real predictions or model weights.
"""

from __future__ import annotations

import copy
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import torch
from torch import nn

from gmem.ab_b13 import config
from gmem.ab_b13.util import write_json, write_jsonl

PACKAGE = Path(__file__).resolve().parents[2]
VOCAB = 512
EOS = 2
MASK = 5


class CharTokenizer:
    """One id per character, shared by every instance. Implements only what the pipeline uses."""

    table: dict = {}
    chars: dict = {}
    eos_token_id = EOS
    all_special_ids = [1, EOS, 3]
    all_special_tokens = ["<s>", "</s>", "<e>"]
    truncation = False

    def encode(self, text, add_special_tokens=False):
        out = []
        for ch in text:
            if ch not in self.table:
                index = 10 + len(self.table)
                assert index < VOCAB
                self.table[ch] = index
                self.chars[index] = ch
            out.append(self.table[ch])
        return out

    def decode(self, ids, skip_special_tokens=False):
        parts = []
        for i in ids:
            if i == MASK:
                parts.append("<[MASK]>")
            elif i in self.chars:
                parts.append(self.chars[i])
            elif not skip_special_tokens:
                parts.append(self.all_special_tokens[(1, EOS, 3).index(i)])
        return "".join(parts)

    def apply_chat_template(self, messages, tokenize=True, add_generation_prompt=True):
        return [1] + self.encode(messages[0]["content"]) + [3]

    def convert_tokens_to_ids(self, token):
        return MASK if token == "<[MASK]>" else None

    def __len__(self):
        return VOCAB


TOKENIZERS = {"ar": CharTokenizer(), "illada": CharTokenizer()}


class TinyModel(nn.Module):
    """Frozen bfloat16 base plus one float32 'lora_' matrix, on CPU."""

    def __init__(self):
        super().__init__()
        generator = torch.Generator().manual_seed(7)
        self.embed = nn.Embedding(VOCAB, 4)
        self.head = nn.Linear(4, VOCAB, bias=False)
        with torch.no_grad():
            self.embed.weight.copy_(torch.randn(VOCAB, 4, generator=generator))
            self.head.weight.copy_(torch.randn(VOCAB, 4, generator=generator))
        self.to(torch.bfloat16)
        self.lora_A = nn.Parameter(torch.zeros(4, 4, dtype=torch.float32))
        self.config = SimpleNamespace(use_cache=True)

    def get_output_embeddings(self):
        return self.head

    def forward(self, input_ids, output_hidden_states=True, use_cache=False):
        base = self.embed(input_ids).float()
        hidden = (base + base @ self.lora_A).to(torch.bfloat16)
        return SimpleNamespace(hidden_states=(hidden,), logits=self.head(hidden))

    def save_pretrained(self, folder):
        from safetensors.torch import save_file

        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        save_file({"lora_A": self.lora_A.detach().clone()}, str(folder / "adapter_model.safetensors"))


class FakeBackend:
    def __init__(self, role, path, device):
        self.role, self.path, self.device = role, path, torch.device(device)
        self.tokenizer = TOKENIZERS["illada" if role == "illada" else "ar"]
        self.eos_id = EOS
        self.mask_id = MASK if role == "illada" else None
        self.model = None

    def load(self):
        torch.manual_seed(42)
        self.model = TinyModel()
        return self


def fake_wrap_lora(model):
    for name, parameter in model.named_parameters():
        parameter.requires_grad = "lora_" in name
    return model


class FakePeft:
    @staticmethod
    def from_pretrained(model, folder):
        from safetensors.torch import load_file

        with torch.no_grad():
            model.lora_A.copy_(load_file(str(Path(folder) / "adapter_model.safetensors"))["lora_A"])
        model.active_adapter = "default"
        return model


def fake_state_dict(model):
    return {"lora_A": model.lora_A.detach()}


def patch_peft(monkeypatch):
    import peft
    import peft.utils

    monkeypatch.setattr(peft, "PeftModel", FakePeft)
    monkeypatch.setattr(peft.utils, "get_peft_model_state_dict", fake_state_dict)


def git(root, *args):
    subprocess.run(["git", "-C", str(root), "-c", "user.email=t@t", "-c", "user.name=t", *args], check=True, capture_output=True)


def make_ctx(tmp_path: Path) -> config.Context:
    root = tmp_path / "repo"
    package = root / "gmem_research"
    (package / "prompts").mkdir(parents=True)
    shutil.copytree(PACKAGE / "prompts" / "ab", package / "prompts" / "ab")
    (root / "README").write_text("synthetic\n", encoding="utf-8")
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")
    cfg = copy.deepcopy(config.REGISTERED)
    cfg["device"] = "cpu"
    cfg["base_commit"] = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    cfg["bootstrap"] = {"seed": 2701, "replicates": 200}
    paths = {"qwen": str(root / "models" / "qwen"), "illada": str(root / "models" / "illada"), "vendor": str(root / "vendor"), "split_lock": "runs/split.json"}
    ctx = config.Context(cfg=cfg, root=root, package=package, out=package / "runs" / cfg["run"], data=root / "experiment_artifacts" / cfg["run"],
                         aout=package / "runs" / cfg["parent_run"], adata=root / "experiment_artifacts" / cfg["parent_run"], paths=paths, cfg_path=package / "cfg.yaml")
    ctx.cfg_path.write_text("synthetic\n", encoding="utf-8")
    ctx.out.mkdir(parents=True)
    ctx.data.mkdir(parents=True)
    write_json(ctx.out / "run.json", {"run_id": "b13-test", "protocol": "B13_FRESH_ONLY", "execution_profile": "SHARED_GPU_AUTO_V1"})
    for name in ("parent", "source", "methods", "review", "code"):
        write_json(ctx.lock(name), {"synthetic": name})
    return ctx


def turn(role, text, index):
    return {"ref": f"N:{index:06d}", "role": role, "text": text, "source_turn_id": None, "begin": 0, "end": len(text)}


# -- inference world (57 requests, registered slot-count distribution) -------------
SLOT_COUNTS = [1] + [2] * 51 + [3] * 4 + [4]


def eval_records() -> tuple[list, list, list]:
    inputs, gold, double = [], [], []
    for index, n in enumerate(SLOT_COUNTS):
        rid = f"{index:032x}"
        new = [[f"likes item {index} {k}", "hobby", None] for k in range(n)]
        old = [[f"old fact {index}", "home", None]]
        said = "; ".join(x[0] for x in new)
        record = {"request_id": rid, "O": old, "H": [], "N": [["user", said]], "plan": {"drop": [], "n": n}}
        inputs.append(record)
        gold.append({**record, "group_key": f"grp-{index:03d}", "G": new, "gold_items": old + new, "drop": []})
    double = [g["group_key"] for g in gold if len(g["G"]) == 2][:14] + [g["group_key"] for g in gold if len(g["G"]) == 3][:2]
    return inputs, gold, double


def write_eval(ctx):
    inputs, gold, double = eval_records()
    write_jsonl(ctx.data / "infer" / "inputs.jsonl", inputs)
    write_jsonl(ctx.data / "score" / "gold.jsonl", gold)
    write_json(ctx.data / "maps" / "double_review.json", {"group_keys": double})
    return inputs, gold, double
