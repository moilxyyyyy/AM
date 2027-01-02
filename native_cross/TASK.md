# NATIVE_CROSS_00 现场任务书 · 仅 CPU 静态复用核查

用户转交后方执行。只验历史 B13 FIX 与原 INTACT 文件、官方脚本身份和两种提示构造。**模型前向、训练、推理、GPU、模型实例化、模型挂载均为零。** 禁止运行训练或生成入口，禁止调用官方脚本、微型模型或测试生成。不得改历史文件、科学代码、样本、版本门和摘要，不查效果，不派发其他任务。[后续设计](PLAN.md)不授予任何执行权限。

## 1　身份和恢复

准备分支 research/native-cross-00-ready，REF、TASK_SHA 以用户转交为准。REF 单父 5cff0234fd9097a3e1e3f469575f18852d0d63fb。结果仅 research/native-cross-00。先检查远端结果、已有进程及私有报告。若已交付，按第 4 节抓回验原件，不重复核查或推送。有运行或状态不清先核对本任务日志和文件，不并发开第二份。

专用 detached worktree。只读原现场。下方为 bash 示例，按真实绝对路径和已核仓库远端调整变量，保留 REF=DOC。允许在外部适配路径、激活现成环境或恢复 Git 传输。若确需改受锁内容，停报首错，不自行解锁。禁止安装包、上传权重、完整日志、原对话、私有浮点和临时目录。只读 safetensors，禁用 pickle，禁用自定义模型代码和联网分词器。单进程，现场静态检查建议限 30 分钟，超时停止并报最后一步，勿反复触发大文件读取。

```bash
set -euo pipefail
umask 077
export REF TASK_SHA
export ROOT=/data/lxy/agent_memory REMOTE=github
export PY="$ROOT/gmem_research/.venv/bin/python"
export MODEL="$ROOT/models/iLLaDA-8B-Instruct"
export FIX="$ROOT/experiment_artifacts/ab_maskfix_b13/train/FIX/adapter"
export INTACT="$ROOT/.local_runs/native_h_intact_01/step-228.safetensors"
export R=/data/lxy/agent_memory_cross00
export W="$ROOT/.local_runs/native_cross_00"
export REPORT="$W/report.json" CROSS_CHECK=USER_HANDOFF
export CUDA_VISIBLE_DEVICES='' HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
cd "$ROOT"
git remote get-url "$REMOTE"   # 确认 moilxyyyyy/AM
git ls-remote --heads "$REMOTE" refs/heads/research/native-cross-00
git fetch --no-tags "$REMOTE" refs/heads/research/native-cross-00-ready
[[ $(git rev-parse FETCH_HEAD) == "$REF" ]]
# 仅新开时执行以下三行
git worktree add --detach "$R" "$REF"
mkdir "$W"
mkdir "$W/tmp"
export TMPDIR="$W/tmp"
cd "$R"
printf '%s  native_cross/TASK.md\n' "$TASK_SHA" | sha256sum -c -
(cd native_cross && sha256sum -c CODE.sha256)
```

## 2　定位和检查

FIX 需要配套 adapter_config.json 和 adapter_model.safetensors。INTACT 是原始末步快照，不能换成 PAIRED、BASE、初始状态或其他步。若默认位置缺失，只在本项目历史工作树、已有备份和本项目 .local_runs 按准确文件名查找，辨别原产物，报告采用路径。不能从其他项目取文件。官方 generate.py 优先用原任务留存文件，按下列摘要验明。确实缺失时只允许获取下方同一固定版本的纯源码文件至新私有临时文件，禁止执行或导入。

```bash
if [[ -z ${OFFICIAL:-} ]]; then
  OFFICIAL=$(mktemp "$TMPDIR/generate.XXXXXXXX")
  curl -fsSL --retry 2 https://raw.githubusercontent.com/ML-GSAI/LLaDA/9182493720ed723ef8031210d85959364e51cbe0/generate.py -o "$OFFICIAL"
fi
export OFFICIAL
printf '%s  %s\n' d4d2d3c015511e63fe9237cd3197346148fb0c795b6c89e0b5ef4846be25252e "$OFFICIAL" | sha256sum -c -
timeout 1800 bash native_cross/field.sh check 2>&1 | tee "$W/check.log"
```

Python 3.11.18，torch 2.6.0+cu124、transformers 4.57.0、peft 0.17.1、tokenizers 0.22.2，需 NumPy。torch 和 peft 只读安装元数据。必要时另找同版本现成解释器。脚本在 CPU 校验 141 个输入、独立复算、基座文件及分片头、两份 LoRA 名称与原字节、真实分词器的 57 对前缀、原生模板和 EOS。官方和自定义解码只验源码指纹及接口，绝不采样。基座权重只作流式散列和文件头检查。缺件、非有限、键名或摘要不同、版本冲突、词元差异、超限均 HOLD，留私有首错，不能伪造报告、继续发布或重训。允许恢复明确的路径和环境问题，使用独立新日志。已产报告只复验和交付。

## 3　唯一交付

只有 check 成功、核对报告全部字段、无私有内容时执行。唯一新文件 experiment_artifacts/native_cross_00/report.json，禁止夹带其他工件。脚本检查远端缺失、单父、差异及逐字节回读。禁止强推。若提交已生成而推送失败，确认目标分支仍缺失后只推同一 TIP。若同名分支已有内容，只取回检查，不覆盖。

```bash
bash native_cross/field.sh publish
```

## 4　复验与停止

从固定 REF 代码目录复验。已有结果时用新的私有临时目录保存只读回读件，不要求重新配置模型路径。若已有本地报告另用 cmp 对比。

```bash
git fetch --no-tags "$REMOTE" refs/heads/research/native-cross-00
TIP=$(git rev-parse FETCH_HEAD)
file=experiment_artifacts/native_cross_00/report.json
[[ $(git show -s --format=%P "$TIP") == "$REF" ]]
[[ $(git diff --name-only "$REF" "$TIP") == "$file" ]]
readback=$(mktemp)
git show "$TIP:$file" > "$readback"
"$PY" -I -B native_cross/check.py verify "$REF" "$TASK_SHA" "$readback"
if [[ -f ${REPORT:-} ]]; then cmp "$REPORT" "$readback"; fi
```

回执列 REF、DOC、TIP、父链、TASK_SHA、报告 SHA、版本、路径、适配器与映射摘要、57 对核验、前向 0、首错与未验项。公共 verify 只核固定字段与绑定，新增 FIX 公共格式摘要由现场产生，不能从公开材料独立证明私有字节或运行时行为。成功停 WAIT_INDEPENDENT_REVIEW，失败停 HOLD，均不进入推理。
