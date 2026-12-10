#!/usr/bin/env bash
# Dream 7B 多任务 LoRA 冒烟训练。两张 GPU，有效 batch 32。
set -euo pipefail
source /root/miniconda3/etc/profile.d/conda.sh
conda activate /data/lxy/conda_envs/diffusion_memory
export PIP_CACHE_DIR=/data/lxy/agent_memory/.cache/pip
export TMPDIR=/data/lxy/agent_memory/.tmp
export HF_HOME=/data/lxy/agent_memory/.cache/huggingface
export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
export CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES:-0,1}"
export TOKENIZERS_PARALLELISM=false
export WANDB_MODE=disabled
ROOT=/data/lxy/agent_memory/agentic-dlm-memory
DLLM=/data/lxy/agent_memory/third_party/dllm
MODEL=/data/lxy/agent_memory/models/Dream-v0-Base-7B
DATA="$ROOT/data/memops_train/sft"
OUT="$ROOT/outputs/dream-memory-multitask/seed_42"
mkdir -p "$OUT" /data/lxy/agent_memory/outputs/logs

echo "waiting for dllm, data, and Dream-v0-Base-7B"
until [[ -f "$DLLM/examples/dream/sft.py" && -f "$DATA/train.jsonl" && -f "$MODEL/DOWNLOAD_COMPLETE" ]]; do
  sleep 20
done
until python -c "import dllm" >/dev/null 2>&1; do
  sleep 20
done
python "$ROOT/scripts/patch_dllm_json.py" "$DLLM"

cd "$DLLM"
accelerate launch \
  --config_file "$ROOT/configs/accelerate_ddp.yaml" \
  --num_processes 2 \
  examples/dream/sft.py \
  --model_name_or_path "$MODEL" \
  --dataset_args "$DATA" \
  --lora True \
  --r 16 \
  --lora_alpha 32 \
  --lora_dropout 0.05 \
  --max_length 2048 \
  --num_train_epochs 1 \
  --learning_rate 5e-5 \
  --warmup_ratio 0.03 \
  --lr_scheduler_type cosine \
  --per_device_train_batch_size 2 \
  --per_device_eval_batch_size 2 \
  --gradient_accumulation_steps 8 \
  --bf16 True \
  --report_to none \
  --logging_steps 5 \
  --eval_strategy epoch \
  --save_strategy epoch \
  --save_total_limit 2 \
  --seed 42 \
  --output_dir "$OUT"
