#!/usr/bin/env bash
# 安装 diffusion_memory：PyTorch、dLLM（固定 commit）和实验模型。
set -euo pipefail
source /root/miniconda3/etc/profile.d/conda.sh
conda activate /data/lxy/conda_envs/diffusion_memory
export PIP_CACHE_DIR=/data/lxy/agent_memory/.cache/pip
export TMPDIR=/data/lxy/agent_memory/.tmp
export HF_HOME=/data/lxy/agent_memory/.cache/huggingface
export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
export HUGGINGFACE_HUB_CACHE="$HF_HOME/hub"
ROOT=/data/lxy/agent_memory/agentic-dlm-memory
LOG=/data/lxy/agent_memory/outputs/logs/setup_env.log
mkdir -p /data/lxy/agent_memory/outputs/logs /data/lxy/agent_memory/models /data/lxy/agent_memory/third_party
exec > >(tee -a "$LOG") 2>&1
echo "===== setup start $(date -Is) ====="
python -V

pip install numpy pyyaml rank-bm25 pytest jsonschema tqdm faiss-cpu
pip install torch --index-url https://download.pytorch.org/whl/cu124
python -c "import torch; print('torch', torch.__version__, 'cuda', torch.cuda.is_available(), torch.cuda.device_count())"

pip install \
  "transformers==4.57.0" \
  "accelerate==1.11.0" \
  "peft==0.17.1" \
  "datasets==4.2.0" \
  "sentencepiece==0.2.0" \
  "huggingface_hub" \
  "torchmetrics" \
  "tyro" \
  "omegaconf" \
  "matplotlib" \
  "rich" \
  "wandb" \
  "einops"

SHA=ca176752fbceec49c6b4777a2c18ae88e4eb10ed
DEST=/data/lxy/agent_memory/third_party/dllm
if [[ ! -f "$DEST/COMMIT" ]] || [[ "$(cat "$DEST/COMMIT")" != "$SHA" ]]; then
  rm -rf "$DEST" /tmp/dllm.tar.gz /tmp/dllm-extract
  ok=0
  for u in \
    "https://codeload.github.com/ZHZisZZ/dllm/tar.gz/${SHA}" \
    "https://github.com/ZHZisZZ/dllm/archive/${SHA}.tar.gz" \
    "https://ghfast.top/https://github.com/ZHZisZZ/dllm/archive/${SHA}.tar.gz"
  do
    echo "try $u"
    if curl -fL --retry 3 --retry-delay 2 --max-time 180 -o /tmp/dllm.tar.gz "$u"; then
      ok=1
      break
    fi
  done
  [[ "$ok" == 1 ]]
  mkdir -p /tmp/dllm-extract
  tar -xzf /tmp/dllm.tar.gz -C /tmp/dllm-extract
  srcdir=$(find /tmp/dllm-extract -mindepth 1 -maxdepth 1 -type d | head -1)
  mv "$srcdir" "$DEST"
  echo "$SHA" > "$DEST/COMMIT"
fi
python "$ROOT/scripts/patch_dllm_json.py" "$DEST"
pip install -e "$DEST" --no-deps
python -c "import dllm; print('dllm', dllm.__file__)"

python - << 'PY'
import os
from pathlib import Path
from huggingface_hub import snapshot_download
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
dest = Path("/data/lxy/agent_memory/models/bge-m3")
print("DOWNLOAD BAAI/bge-m3", flush=True)
snapshot_download(repo_id="BAAI/bge-m3", local_dir=str(dest))
(dest / "DOWNLOAD_COMPLETE").write_text("BAAI/bge-m3\n", encoding="utf-8")
print("DONE BAAI/bge-m3", flush=True)
PY

if [[ -f "$ROOT/data/memops_train/samples.jsonl" ]]; then
  echo "===== hybrid retrieval eval ====="
  python "$ROOT/scripts/run_stages.py" --split dev --out "$ROOT/outputs/memops_dev_bge"
  python "$ROOT/scripts/run_stages.py" --split test --out "$ROOT/outputs/memops_test_bge"
  python "$ROOT/scripts/analyze_results.py" "$ROOT/outputs/memops_dev_bge/metrics.json"
fi

python - << 'PY'
import os
from pathlib import Path
from huggingface_hub import snapshot_download
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
jobs = [
    ("Dream-org/Dream-v0-Base-7B", "/data/lxy/agent_memory/models/Dream-v0-Base-7B", "6572adb5535263e4d1a337b56942ba48b6dee2a9"),
    ("Qwen/Qwen2.5-7B-Instruct", "/data/lxy/agent_memory/models/Qwen2.5-7B-Instruct", None),
    ("Dream-org/Dream-v0-Instruct-7B", "/data/lxy/agent_memory/models/Dream-v0-Instruct-7B", None),
]
for repo, dest, rev in jobs:
    print(f"DOWNLOAD {repo} rev={rev}", flush=True)
    snapshot_download(repo_id=repo, local_dir=dest, revision=rev)
    Path(dest, "DOWNLOAD_COMPLETE").write_text(repo + "\n", encoding="utf-8")
    print(f"DONE {repo}", flush=True)
PY
echo "===== setup done $(date -Is) ====="
