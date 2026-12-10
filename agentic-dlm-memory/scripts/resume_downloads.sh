#!/usr/bin/env bash
# 继续下载模型。镜像偶发 429 时退避重试。
set -euo pipefail
source /root/miniconda3/etc/profile.d/conda.sh
conda activate /data/lxy/conda_envs/diffusion_memory
export PIP_CACHE_DIR=/data/lxy/agent_memory/.cache/pip
export TMPDIR=/data/lxy/agent_memory/.tmp
export HF_HOME=/data/lxy/agent_memory/.cache/huggingface
export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
export HUGGINGFACE_HUB_CACHE="$HF_HOME/hub"
export TOKENIZERS_PARALLELISM=false
ROOT=/data/lxy/agent_memory/agentic-dlm-memory
LOG=/data/lxy/agent_memory/outputs/logs/setup_env.log
exec > >(tee -a "$LOG") 2>&1
echo "===== resume $(date -Is) ====="
python -c "import dllm; from dllm.pipelines import dream; print('dllm-import-ok', dream.DreamTrainer)"

python - << 'PY'
import os, time
from pathlib import Path
from huggingface_hub import snapshot_download
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

def download(repo, dest, revision=None):
    dest = Path(dest)
    marker = dest / "DOWNLOAD_COMPLETE"
    if marker.exists():
        print(f"SKIP {repo}", flush=True)
        return
    delay = 20
    for attempt in range(1, 9):
        try:
            print(f"DOWNLOAD {repo} attempt={attempt} rev={revision}", flush=True)
            snapshot_download(repo_id=repo, local_dir=str(dest), revision=revision)
            marker.write_text(repo + "\n", encoding="utf-8")
            print(f"DONE {repo}", flush=True)
            return
        except Exception as exc:
            print(f"RETRY {repo} after error: {type(exc).__name__}: {exc}", flush=True)
            time.sleep(delay)
            delay = min(delay * 2, 300)
    raise SystemExit(f"failed to download {repo}")

download("BAAI/bge-m3", "/data/lxy/agent_memory/models/bge-m3")
PY

if [[ -f "$ROOT/data/memops_train/samples.jsonl" ]]; then
  echo "===== hybrid retrieval eval ====="
  python "$ROOT/scripts/run_stages.py" --split dev --out "$ROOT/outputs/memops_dev_bge"
  python "$ROOT/scripts/run_stages.py" --split test --out "$ROOT/outputs/memops_test_bge"
  python "$ROOT/scripts/analyze_results.py" "$ROOT/outputs/memops_dev_bge/metrics.json"
fi

python - << 'PY'
import os, time
from pathlib import Path
from huggingface_hub import snapshot_download
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

def download(repo, dest, revision=None):
    dest = Path(dest)
    marker = dest / "DOWNLOAD_COMPLETE"
    if marker.exists():
        print(f"SKIP {repo}", flush=True)
        return
    delay = 20
    for attempt in range(1, 9):
        try:
            print(f"DOWNLOAD {repo} attempt={attempt} rev={revision}", flush=True)
            snapshot_download(repo_id=repo, local_dir=str(dest), revision=revision)
            marker.write_text(repo + "\n", encoding="utf-8")
            print(f"DONE {repo}", flush=True)
            return
        except Exception as exc:
            print(f"RETRY {repo} after error: {type(exc).__name__}: {exc}", flush=True)
            time.sleep(delay)
            delay = min(delay * 2, 300)
    raise SystemExit(f"failed to download {repo}")

download(
    "Dream-org/Dream-v0-Base-7B",
    "/data/lxy/agent_memory/models/Dream-v0-Base-7B",
    "6572adb5535263e4d1a337b56942ba48b6dee2a9",
)
download("Qwen/Qwen2.5-7B-Instruct", "/data/lxy/agent_memory/models/Qwen2.5-7B-Instruct")
download("Dream-org/Dream-v0-Instruct-7B", "/data/lxy/agent_memory/models/Dream-v0-Instruct-7B")
PY
echo "===== resume done $(date -Is) ====="
