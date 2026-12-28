#!/bin/bash
# From a clean, separate Git worktree. No repository writes.
set -euo pipefail
set -C
P=${1:?phase}
W=${2:?absolute run directory}
A=${3:?absolute directory with assets}
ROOT=$(pwd -P)
[[ "$W" == /* && "$A" == /* && -d "$A" && -f basediag/audit.py ]]
case "$P" in ready|pilot|rest) ;; *) exit 2;; esac
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$ROOT/gmem_research/src"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
export CUDA_VISIBLE_DEVICES="" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2
export WANDB_DISABLED=true SWANLAB_MODE=disabled
git diff --quiet HEAD --
git diff --cached --quiet
if [[ "$P" == ready ]]; then
  mkdir "$W"
  mkdir "$W/proof"
  git rev-parse HEAD > "$W/proof/code"
  python -VV > "$W/proof/python.txt"
  python - <<'PY' > "$W/proof/packages.txt"
from importlib.metadata import version
for p in ('torch','peft','transformers','tokenizers','numpy','safetensors'):
    print(p,version(p))
PY
  bash basediag/tests.sh > "$W/proof/tests.log" 2>&1
  python basediag/prepare.py "$ROOT" "$W/panel" > "$W/proof/build.log"
  python basediag/audit.py panel "$ROOT" "$W" > "$W/proof/panel.json"
  python basediag/audit.py assets "$ROOT" "$W" --assets "$A" > "$W/proof/assets.json"
  for arm in TRI BASE AR; do
    python basediag/run_local.py plan "$arm" "$W" "$A" > "$W/proof/plan-$arm.log" 2>&1
  done
  python basediag/audit.py plan "$ROOT" "$W" --assets "$A" > "$W/proof/plan.json"
  python basediag/check_chain.py "$W" plan
  exit
fi
[[ "$(git rev-parse HEAD)" == "$(cat "$W/proof/code")" ]]
if [[ "$P" == pilot ]];then
  python basediag/check_chain.py "$W" plan
  goal=pilot
else
  python basediag/check_chain.py "$W" pilot
  goal=final
fi
dev1=${4:?one device}
dev2=${5:-$dev1}
[[ "$dev1" =~ ^[0-9]+$ && "$dev2" =~ ^[0-9]+$ ]]
date -u +%FT%TZ > "$W/proof/$P-start.txt"
launch() {
  CUDA_VISIBLE_DEVICES="$2" python -u basediag/run_local.py "$P" "$1" "$W" "$A" > "$W/proof/$P-$1.log" 2>&1
}
if [[ "$dev1" == "$dev2" ]]; then
  launch TRI "$dev1"
  launch BASE "$dev1"
else
  launch TRI "$dev1" & one=$!
  launch BASE "$dev2" & two=$!
  rc=0
  wait "$one" || rc=1
  wait "$two" || rc=1
  if ((rc)); then exit 20; fi
fi
launch AR "$dev1"
date -u +%FT%TZ > "$W/proof/$P-end.txt"
python basediag/audit.py "$goal" "$ROOT" "$W" --assets "$A" > "$W/proof/$goal.json"
python basediag/check_chain.py "$W" "$goal"
