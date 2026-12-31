# NATIVE_H_STAGE0｜现场任务书

仅授权用户转交后在 CPU 上执行分词和静态核算。0 次模型前向、0 次训练、0 次生成，不读权重，不调 GPU，不派生阶段 1。材料来自父提交 b2b61d0d55b67db91dffba2acde8c81ffe6aa413，整个目录是独立新增。不得更改旧审计、结果、主分支或准备分支。

## 1 范围

先阅读 [离线核查](REVIEW.md)。历史输入清单见 inputs.json。只用本机已安装分词器。推荐复用历史 Python 3.12、transformers 4.57.0、tokenizers 0.22.2 及 NumPy。field.py 只从模型目录核对并暂存 tokenizer.json、tokenizer_config.json、special_tokens_map.json、chat_template.jinja，按历史原字节摘要验证。禁止下载、信任远程代码、加载模型或启动模型服务。环境未配齐先查本机既有环境。不得把私有材料、原始词元、模板、浮点、权重或现场日志上传。

## 2 计算约定

- T2 FULL，复用历史三字段输入和用户任务，原生 user 的 generation prompt 紧接独立编码的完整 JSON 和一个 EOS 2。提示角色分隔保留。无补齐。禁止数据含 MASK 5。分别核对直接模板词元、渲染后编码、拼接后整体编码及双消息模板。只容忍终止后空白，记录严格匹配。原生格式不兼容应保留 HOLD，不得人工补标记。开发目标仅作离线长度检查，绝不进入训练流。
- e=0…11，Python Random(42+e) 洗牌，8192 无重叠窗口，短尾保留。Random(1000042+e) 每完整窗口抽一次，概率 0.30 在内部均匀切分。分段隔离，段内跨指令可见。每八个原窗口计一批，末批保留，仅估算步数。按来源检查同段完整、回答可见完整提示的监督位、回答被切开和终止符计数。
- Random(2000042+e) 逐段采 p=0.001+0.999u，全段每位置独立按 p 改为 5，不特殊处理提示、正文、角色和终止符。数值保护沿用上游示例。合成验证仅被遮位置的同位 CE/p，累加后除批内有效词元总数，空抽不补抽。参考 [iLLaDA §2](https://arxiv.org/pdf/2606.25331) 及 [预训练示例](https://github.com/ML-GSAI/LLaDA/blob/9182493720ed723ef8031210d85959364e51cbe0/GUIDELINES.md)。切点和随机流为本次约定。
- 任一来源完整次数为零、至少三次不足 279、完整段从未监督正文、模板或容量检查异常，报告 HOLD。几何统计不足仍需交回。硬校验异常保留首错暂停。即使全部通过也仅待复审。严禁换种子、截断、重排挑样或以压力测试代替分词。

## 3 获取与运行

在已有仓库确认拉取及推送远端确为 moilxyyyyy/AM。下列命令使用 Bash，REF 与 TASK_SHA 由启动词给出。REMOTE、TOK、W、TMPDIR 指向实际远端名、历史本机 iLLaDA-8B-Instruct 目录、全新专用工作树路径和可写私有临时目录。保持既有工作树不动。绝对路径，先检查剩余空间。

```bash
set -euo pipefail
export REF TASK_SHA REMOTE TOK W TMPDIR
export CUDA_VISIBLE_DEVICES='' HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
git fetch --no-tags "$REMOTE" refs/heads/research/native-h-stage0-ready
test "$(git rev-parse FETCH_HEAD)" = "$REF"
test "$(git show -s --format=%P "$REF")" = b2b61d0d55b67db91dffba2acde8c81ffe6aa413
git worktree add --detach "$W" "$REF"
cd "$W"
printf '%s  native_h0/TASK.md\n' "$TASK_SHA" | sha256sum -c -
export DOC=$(git rev-parse HEAD)
python -I -B native_h0/test_cpu.py
python -I -B native_h0/field.py run experiment_artifacts/native_h0 "$REF" "$DOC" "$TOK"
```

允许最小本机环境、路径、交付适配。若必须改脚本，只可在新工作树提交 native_h0 内最小工程变化，保留原 REF、补丁和实际 DOC，重新核对代码及测试。科学条件或数据冲突停止。输出目录必须不存在。确认工程错仅在本地 CPU 排障，不重复已完成计算。

## 4 交付

仅发布 lengths.jsonl、report.json、runtime.json、MANIFEST.sha256。先核四文件内容和版本。禁止在输出目录写日志。运行以下命令。

```bash
bash native_h0/deliver.sh
```

脚本以 DOC 为父，隔离索引构造四文件提交，首次发布到 research/native-h-stage0，抓回核对单父、字节与公开复算。若交付异常先核远端及 LOCAL_TIP，只修交付。远端已有分支则核实并暂停，不强推、不删除、不重复分词。回执给出 REF、DOC、TIP、清单摘要、环境版本与差异、真实长度总数、逐轮完整数、零次与至少三次人数、完整段有正文监督的覆盖、三类掩码计数、模板/容量冲突、首错和未验项。即使 HOLD 也停在 WAIT_INDEPENDENT_REVIEW，forwards=0。不得启动后续实验。
