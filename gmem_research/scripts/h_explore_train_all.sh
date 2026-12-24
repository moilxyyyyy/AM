#!/usr/bin/env bash
# EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — NOT_FOR_FORMAL_CLAIMS
set -u
cd /data/lxy/agent_memory/gmem_research
unset LD_LIBRARY_PATH
export PYTHONPATH=src
PY=.venv/bin/python
CFG=configs/v3/h_exploratory.yaml
RUN=v3_h_exploratory_01
LOGDIR=runs/${RUN}/train
mkdir -p "${LOGDIR}"
echo "start $(date -Is)" | tee -a "${LOGDIR}/driver.log"

run_arm() {
  local model="$1"
  local schema="$2"
  local tag="$3"
  echo "ARM ${tag} start $(date -Is)" | tee -a "${LOGDIR}/driver.log"
  if "${PY}" -m gmem.cli train --model "${model}" --schema "${schema}" --seed 42 --config "${CFG}" --run "${RUN}" >> "${LOGDIR}/${tag}.log" 2>&1; then
    echo "ARM ${tag} PASS $(date -Is)" | tee -a "${LOGDIR}/driver.log"
  else
    echo "ARM ${tag} FAIL $(date -Is)" | tee -a "${LOGDIR}/driver.log"
  fi
}

run_arm ar value_only ar_v1
run_arm illada value_only illada_v1
run_arm ar value_label_time_scope ar_v3
run_arm illada value_label_time_scope illada_v3

"${PY}" -m gmem.cli report --through EXP --config "${CFG}" --run "${RUN}" >> "${LOGDIR}/driver.log" 2>&1 || true
echo "done $(date -Is)" | tee -a "${LOGDIR}/driver.log"
