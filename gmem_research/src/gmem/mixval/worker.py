"""GPU worker. Reads only this arm's plan, projection, and endpoint."""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticket", required=True)
    args = ap.parse_args(argv)
    ticket = json.loads(Path(args.ticket).read_text())
    root = Path(ticket["root"])
    sys.path.insert(0, str(root / "gmem_research/src"))
    attempt = Path(ticket["out_dir"]).parent
    code = 20
    denied = []
    allowed = [
        Path(args.ticket).resolve(),
        (root / "models/iLLaDA-8B-Instruct").resolve(),
        (root / "gmem_research/prompts").resolve(),
        (root / "gmem_research/src/gmem").resolve(),
        (root / "gmem_research/src/gmem.egg-info").resolve(),
        (root / ".local_runs/fixv3_mix_value_only_01").resolve(),
        attempt.resolve(),
    ]
    if ticket["phase"].startswith("train"):
        allowed.append(Path(ticket["plan"]).resolve())
        allowed.append((root / "experiment_artifacts/ab_maskfix_b13/freeze/train.jsonl").resolve())
    if ticket["phase"].startswith("infer"):
        allowed.append((root / "experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl").resolve())
    real_open = open

    def guarded(file, mode="r", *a, **k):
        if isinstance(file, (str, Path)):
            path = Path(file).resolve()
            text = str(path)
            if text.startswith(str(root)) and not any(text == str(p) or text.startswith(str(p) + "/") for p in allowed):
                if "gold.jsonl" in text or "/pred/" in text or "/eval/" in text:
                    denied.append(text)
                    raise PermissionError(text)
        return real_open(file, mode, *a, **k)

    import builtins
    builtins.open = guarded
    try:
        if ticket["phase"].startswith("train"):
            from gmem.mixval.train import train_arm
            plan = [json.loads(line) for line in Path(ticket["plan"]).read_text().splitlines() if line]
            got = train_arm(root, ticket["arm"], plan, ticket["start_step"], ticket["end_step"], Path(ticket["out_dir"]), Path(ticket["ckpt"]))
        elif ticket["phase"] == "reload":
            from peft import PeftModel
            from peft.utils import get_peft_model_state_dict
            from gmem.ab_b13.train import state_digest
            from gmem.models.adapters import Backend
            backend = Backend("illada", str(root / "models/iLLaDA-8B-Instruct"), "cuda:0")
            backend.load()
            model = PeftModel.from_pretrained(backend.model, ticket["adapter"], is_trainable=False)
            model.eval()
            digest = state_digest(get_peft_model_state_dict(model).items())
            if digest != ticket["endpoint_digest"] or model.active_adapter != "default":
                raise RuntimeError("HOLD_ENV reload")
            got = {"peft_digest": digest, "tensors": len(get_peft_model_state_dict(model))}
        else:
            from gmem.mixval.infer import infer_arm
            got = infer_arm(root, ticket["arm"], Path(ticket["adapter"]), ticket["seqs"], Path(ticket["out_dir"]), ticket["endpoint_digest"], Path(ticket["rows"]))
        if denied:
            raise RuntimeError("HOLD_GUARD")
        (attempt / "result.json").write_text(json.dumps({"status": "OK", "arm": ticket["arm"], "phase": ticket["phase"], "result": got, "denied": denied}, sort_keys=True) + "\n")
        code = 0
    except Exception:
        (attempt / "error.txt").write_text(traceback.format_exc())
        code = 20
    return code


if __name__ == "__main__":
    sys.exit(main())
