"""Model wrappers. Imports of torch and dLLM happen only when a writer is constructed."""

from __future__ import annotations

import json
from typing import Any


def extract_json(text: str) -> dict[str, Any]:
    stripped = text.strip()
    fence = "```"
    if fence in stripped:
        start = stripped.find(fence)
        rest = stripped[start + len(fence) :]
        if rest.startswith("json"):
            rest = rest[4:]
        end = rest.find(fence)
        stripped = rest[:end] if end >= 0 else rest
    left = stripped.find("{")
    right = stripped.rfind("}")
    if left < 0 or right < left:
        raise ValueError("no JSON object in model output")
    return json.loads(stripped[left : right + 1])


class QwenWriter:
    def __init__(self, model_path: str, adapter_path: str | None = None):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.tokenizer = AutoTokenizer.from_pretrained(model_path)
        if self.tokenizer.pad_token_id is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token
        self.tokenizer.padding_side = "left"
        self.model = AutoModelForCausalLM.from_pretrained(
            model_path,
            torch_dtype=torch.bfloat16,
            device_map="auto",
        )
        self.adapter_path = None
        if adapter_path:
            from peft import PeftModel

            self.model = PeftModel.from_pretrained(self.model, adapter_path)
            self.adapter_path = adapter_path
        self.model.eval()
        self.last_generated_token_counts: list[int] = []

    def generate(self, prompts: list[str], max_new_tokens: int = 512) -> list[str]:
        import torch

        if not prompts:
            self.last_generated_token_counts = []
            return []
        messages = [[{"role": "user", "content": prompt}] for prompt in prompts]
        encoded = self.tokenizer.apply_chat_template(
            messages,
            add_generation_prompt=True,
            tokenize=True,
            padding=True,
            return_tensors="pt",
            return_dict=True,
        )
        encoded = {
            key: value.to(self.model.device)
            for key, value in encoded.items()
            if hasattr(value, "to")
        }
        width = encoded["input_ids"].shape[-1]
        with torch.no_grad():
            output = self.model.generate(
                **encoded,
                max_new_tokens=max_new_tokens,
                do_sample=False,
            )
        self.last_generated_token_counts = [int(row.shape[-1] - width) for row in output]
        return [
            self.tokenizer.decode(row[width:], skip_special_tokens=True)
            for row in output
        ]


class DreamWriter:
    def __init__(self, model_path: str, adapter_path: str | None = None):
        import dllm
        from dllm.pipelines import dream
        from dllm.utils.configs import ModelArguments
        from peft import PeftModel

        args = ModelArguments(model_name_or_path=model_path, dtype="bfloat16", lora=False)
        model = dllm.utils.get_model(model_args=args)
        if adapter_path:
            model = PeftModel.from_pretrained(model, adapter_path)
        self.model = model.eval()
        self.tokenizer = dllm.utils.get_tokenizer(model_args=args)
        self.sampler = dream.DreamSampler(model=self.model, tokenizer=self.tokenizer)
        self._dllm = dllm
        self.adapter_path = adapter_path
        self.last_generated_token_counts: list[int] = []

    def generate(
        self,
        prompts: list[str],
        max_new_tokens: int = 512,
        steps: int = 128,
        temperature: float = 0.0,
        alg: str = "entropy",
    ) -> list[str]:
        from dllm.pipelines import dream

        if not prompts:
            self.last_generated_token_counts = []
            return []
        config = dream.DreamSamplerConfig(
            steps=steps,
            max_new_tokens=max_new_tokens,
            temperature=temperature,
            top_p=1.0 if temperature == 0 else 0.95,
            alg=alg,
            alg_temp=0.0,
        )
        messages = [[{"role": "user", "content": prompt}] for prompt in prompts]
        inputs = self.tokenizer.apply_chat_template(
            messages,
            add_generation_prompt=True,
            tokenize=True,
        )
        outputs = self.sampler.sample(inputs, config, return_dict=True)
        sequences = self._dllm.utils.sample_trim(
            self.tokenizer, outputs.sequences.tolist(), inputs
        )
        texts = [text.strip() for text in sequences]
        self.last_generated_token_counts = [
            len(self.tokenizer.encode(text, add_special_tokens=False)) for text in texts
        ]
        return texts


def generate_qwen(
    model_path: str,
    prompts: list[str],
    max_new_tokens: int = 512,
) -> list[str]:
    return QwenWriter(model_path).generate(prompts, max_new_tokens=max_new_tokens)


def generate_dream(
    model_path: str,
    prompts: list[str],
    max_new_tokens: int = 256,
    steps: int = 128,
    temperature: float = 0.0,
    alg: str = "entropy",
    adapter_path: str | None = None,
) -> list[str]:
    writer = DreamWriter(model_path, adapter_path=adapter_path)
    return writer.generate(
        prompts,
        max_new_tokens=max_new_tokens,
        steps=steps,
        temperature=temperature,
        alg=alg,
    )
