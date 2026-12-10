#!/usr/bin/env bash
set -euo pipefail
source /root/miniconda3/etc/profile.d/conda.sh
conda activate /data/lxy/conda_envs/diffusion_memory
export PIP_CACHE_DIR=/data/lxy/agent_memory/.cache/pip
export TMPDIR=/data/lxy/agent_memory/.tmp
export HF_HOME=/data/lxy/agent_memory/.cache/huggingface
export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
export HUGGINGFACE_HUB_CACHE="$HF_HOME/hub"
LOG=/data/lxy/agent_memory/outputs/logs/setup_env.log
exec > >(tee -a "$LOG") 2>&1
echo "===== setup start $(date -Is) ====="
python -V

echo "===== torch ====="
pip install torch --index-url https://download.pytorch.org/whl/cu124
python -c "import torch; print('torch', torch.__version__, 'cuda', torch.cuda.is_available(), torch.cuda.device_count())"

echo "===== train deps ====="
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

echo "===== dllm source ====="
DEST=/data/lxy/agent_memory/third_party/dllm
SHA=ca176752fbceec49c6b4777a2c18ae88e4eb10ed
if [[ ! -f "$DEST/COMMIT" ]] || [[ "$(cat "$DEST/COMMIT")" != "$SHA" ]]; then
  rm -rf "$DEST" /tmp/dllm.tar.gz /tmp/dllm-extract
  URLS=(
    "https://codeload.github.com/ZHZisZZ/dllm/tar.gz/${SHA}"
    "https://github.com/ZHZisZZ/dllm/archive/${SHA}.tar.gz"
    "https://ghfast.top/https://github.com/ZHZisZZ/dllm/archive/${SHA}.tar.gz"
  )
  ok=0
  for u in "${URLS[@]}"; do
    echo "try $u"
    if curl -fL --retry 3 --retry-delay 2 --max-time 180 -o /tmp/dllm.tar.gz "$u"; then
      ok=1
      break
    fi
  done
  if [[ "$ok" != 1 ]]; then
    echo "FAILED to download dllm" >&2
    exit 1
  fi
  mkdir -p /tmp/dllm-extract
  tar -xzf /tmp/dllm.tar.gz -C /tmp/dllm-extract
  srcdir=$(find /tmp/dllm-extract -mindepth 1 -maxdepth 1 -type d | head -1)
  mv "$srcdir" "$DEST"
  echo "$SHA" > "$DEST/COMMIT"
fi
echo "dllm commit $(cat "$DEST/COMMIT")"
pip install -e "$DEST" --no-deps
python -c "import dllm,inspect; print('dllm', dllm.__file__)"

echo "===== models ====="
python - << 'PY'
import os
from huggingface_hub import snapshot_download
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
jobs = [
    ("BAAI/bge-m3", "/data/lxy/agent_memory/models/bge-m3", None),
    ("Dream-org/Dream-v0-Base-7B", "/data/lxy/agent_memory/models/Dream-v0-Base-7B", "6572adb5535263e4d1a337b56942ba48b6dee2a9"),
    ("Qwen/Qwen2.5-7B-Instruct", "/data/lxy/agent_memory/models/Qwen2.5-7B-Instruct", None),
    ("Dream-org/Dream-v0-Instruct-7B", "/data/lxy/agent_memory/models/Dream-v0-Instruct-7B", None),
]
for repo, dest, rev in jobs:
    print(f"DOWNLOAD {repo} rev={rev}", flush=True)
    snapshot_download(repo_id=repo, local_dir=dest, revision=rev)
    print(f"DONE {repo}", flush=True)
PY
echo "===== setup done $(date -Is) ====="
