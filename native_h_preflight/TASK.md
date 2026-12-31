# NATIVE_H_REPAIR_PREFLIGHT · 修订目标真实分词与原 INTACT 可比性

2027-01-01 · 正式任务书。仅限用户转交后的本机 CPU 离线核查。预算为旧、新目标各 309 条配对材料，开发 0，模型前向、反向、训练、生成、GPU、模型服务均为 0。不下载、不联网取模型、不读权重、不安装新环境、不运行历史训练入口。Git 只用于取固定提交与交付。无论 PASS 或 HOLD 均等待顾问独立回读，不能进入训练。

## 1　固定对象

- REF 由启动词提供，唯一父提交 [修订终审](https://github.com/moilxyyyyy/AM/commit/8e38e33c58ebf4bccfa09dc515da5fdfe8d96ccd)。原 [INTACT 结果](https://github.com/moilxyyyyy/AM/commit/93cfdc0724497ca1cd52b8458c9534ac49c4f47b)、[阶段 0B](https://github.com/moilxyyyyy/AM/commit/b9b184592c96140bdf25a28bb28a53578c5c9f88) 已由该父链保留。以 [sources.json](sources.json) 的 24 项摘要和 [CODE.sha256](CODE.sha256) 为准。CODE 文件 SHA-256 为 a284b1eaaeaf48ec2505ef300aeb12fe8f1883518d788134bf37cc572d8ed14b。
- fit_inputs 物理行号从 1 开始。原 I_common=F_common=1、T2/H/FULL，309 组单一来源。保持 uid、group_key、视图、O/H/N、原始顺序、提示和模板。按修订首封重建整表，私有 FULL 摘要 4a5b129d739d60053a36df9e47a8c578e0dde59bd9871514935b9a081bd9aebb。模型答案仅为 target 的紧凑 JSON，禁加入 ID、plan、评审字段。只读取已锁定材料，旧 57 个开发来源不重分词、不改评价。
- 复用本机 Python 3.11 或 3.12、transformers 4.57.0、tokenizers 0.22.2、NumPy。优先原 INTACT 环境。记录实际版本。只核对并暂存历史四文件 tokenizer.json、tokenizer_config.json、special_tokens_map.json、chat_template.jinja。离线 fast tokenizer，trust_remote_code=False。不能用近似长度、其他 tokenizer 或训练模型代替。

## 2　现场执行

从已确认的 AM 仓库、全新专用路径执行 Bash。按实际环境设置 REMOTE（历史曾用 github）、TOK（iLLaDA-8B-Instruct 本机目录）、W（尚不存在的工作树）、TMPDIR（可写私有目录，在工作树外）。均用绝对路径，远端名除外。先核已有日志、工作树、输出、远端分支和进程，若已有结果或在执行，不并发、不重跑。REF 与 TASK_SHA 取自启动词。不得在旧工作树切分支。

```bash
set -euo pipefail
umask 077
: "${REF:?}" "${TASK_SHA:?}" "${W:?}" "${REMOTE:?}" "${TMPDIR:?}" "${TOK:?}"
export REF TASK_SHA W REMOTE TMPDIR TOK
test -d "$TMPDIR" && test -d "$TOK" && test ! -e "$W" || exit 1
for u in "$(git remote get-url "$REMOTE")" "$(git remote get-url --push --all "$REMOTE")"; do
  [[ $u =~ ^(https://github\.com/|git@github\.com:|ssh://git@github\.com/)moilxyyyyy/AM(\.git)?$ ]]
done
branch=refs/heads/research/native-h-repair-preflight
exists=$(git ls-remote --heads "$REMOTE" "$branch")
[[ -z "$exists" ]]
git fetch --no-tags "$REMOTE" refs/heads/research/native-h-repair-preflight-ready
[[ $(git rev-parse FETCH_HEAD) == "$REF" ]]
git worktree add --detach "$W" "$REF"
cd "$W"
export DOC=$(git rev-parse HEAD)
printf '%s  native_h_preflight/TASK.md\n' "$TASK_SHA" | sha256sum -c -
LOG=$(mktemp "$TMPDIR/h-preflight.XXXXXXXX")
echo "LOG=$LOG"
bash native_h_preflight/field.sh run 2>&1 | tee "$LOG"
```

入口先验证单父、干净目录、远端和冻结摘要，CPU 测试与历史重放使用已有材料和合成夹具，再执行真实配对。只有 run 正常退出并写完目录才执行交付。任务日志、临时目录始终私有。若需工程修复，仅改路径、环境选择或交付包装，必要时只在独立工作树提交 field.sh 的最小差异，保留 REF、实际 DOC、补丁及首错，重新验证。其他代码、数据、种子、阈值有冲突即停，不在现场调科学条件。

## 3　验收与止损

1. 逐行复算历史长度、prefix、target、seq、模板标志及 UID，须与阶段 0 完全相同。原每轮 1,206,382 词元，提示 1,168,657，答案 37,416，EOS 309。新旧提示 ID 逐位相等，36 个不变目标的整行记录相同，另 273 个正文与整序列摘要必须改变。对等长改写同样核查。单独编码提示与答案，验证转义后 JSON 往返、聊天模板真实拼接、内联拼接、模板文本、无重复 BOS、干净序列无 5、答案无特殊 ID，末位唯一追加 EOS 2，提示中的历史模板分隔符不误算。答案长度 y 不含 EOS。要求 y+1≤640，p+640≤min(8192,原容量)，p+y+1≤8192。
2. 材料层硬错如指纹、ID、旧版不能重现、解码、私有环境异常，保留首错、UID 与本地证据并停止，勿发布伪完整结果。新版模板或容量不通过则保留全部 309 行的 HOLD 与冲突行号，不切窗、截断、换样或继续算违规布局。完整 HOLD 也要交回。
3. 旧版按公开 INTACT 逻辑步和 0B 的 steps、coverage 逐字节复核。每轮 309 个单样本微批，完整序列无填充，模拟独立双向上下文、位置从零起，12 轮共 3708 条。e=0…11，Random(42+e) 洗牌。动态组数为 ceil(总词元/65536)，累计边界选距等分点最近的完整样本边界，同距取靠前。65536 非硬上限。最后一批正常计步。原每轮 19 步，12 轮 228 步，每步 12–20 条。报告新版步数、成员变化、尾批、有效词元 B、累积条数、超过名义值的步数与长度平方和。不得强凑 228。
4. 每条 q=0.001+0.999u，每轮 Random(2000042+e) 连续流，先抽 q，再在提示、答案及 EOS 全部位置顺序取 u<q。空抽不补。原提示、答案、EOS 被遮 7019654、224184、1876，有正文监督 3674/3708。按来源及逻辑步核三类命中、正文有信号、正文全遮、空抽、EOS 及二者同时被遮。完整曝光不等于正文监督，正文指序列化答案，含结构符号。输出每来源信号、EOS 分布，无 EOS 只报告不补抽。
5. 单微批贡献为被遮干净同位目标的 CE 之和除以 q 和本步总有效词元 B，跨微批相加。B 包含未遮位置和空抽微批。禁止移位、掩码数归一、按微批平均、固定累积次数再除。报告三类掩码 1/q 总质量占比及 1/(qB) 归一后质量占比、归一总质量和对应来源旧 B/新 B。数值只代表系数，不含模型 CE、真实梯度或参数更新。旧版归一前正文 30924 ppm，逐步归一后 30945 ppm。CPU 用合成 CE、方向差分，独立掩码流重建、边界二分和分母复算，现场不跑模型或反向。
6. 主核算 **dynamic** 按原算法在真实新长度上重算边界与连续随机流。诊断 **fixed** 原批成员不变但按新长度重算 B，连续流同 dynamic，逐来源掩码必须相同。诊断 **paired** 也固定原批，改为原 q、原提示掩码、正文共有相对位置掩码和原末位 EOS 掩码；只对新增长的尾部从每轮独立 Random(3000042+e) 顺序补抽。不得把原 EOS 当正文。三者仅做零前向静态核算，不是三组训练。记录来源换步、相同批次、相同 B、q 与提示掩码一致、EOS 翻转。配对仅同位置，不保证语义对齐。不能按结果择优改种子或改主要口径。
7. 任一方案总步数偏离 228、来源正文有信号不足 3 轮或存在整步无正文监督，交付 HOLD 复审。相同算法允许换步和噪声漂移，要如实量化。即使门槛全部通过也不自动认可严格配对。需要顾问判断，禁止启动下一阶段。

## 4　交付和恢复

```bash
cd "$W"
bash native_h_preflight/field.sh deliver 2>&1 | tee -a "$LOG"
```

只新增 experiment_artifacts/native_h_preflight/ 的 runtime.json、lengths0.jsonl 至 lengths2.jsonl（各 103 行）、comparison.json、MANIFEST.sha256。材料门通过再加 dynamic、fixed、paired 各自的 _steps.csv 与 _coverage.csv，共 12 文件，材料 HOLD 为 6 文件。不得上传原始词元、对话、训练目标、模型、私有浮点、缓存或日志。摘要不能替代未公开私有词元的现场证明。每行按旧物理行号和 uid 对应原、修订目标。统计中的三元数组为提示/答案/EOS，范围数组为最小/中位/最大。

交付入口从 DOC 隔离索引构树，先比对本地归档复算，再仅新建 research/native-h-repair-preflight，抓回确认 TIP=FETCH_HEAD、单父 DOC、解包字节一致及公开复算。禁强推、删除、修改 main、准备分支、历史分支或旧审计。若中断先核远端、LOCAL_TIP、首错和本地完整文件。若已发布，直接抓回核验原 TIP，不重复推送。只修交付不重分词。完整包可用 `python -I -B native_h_preflight/preflight.py verify "$OUT" "$REF" "$DOC"` 冷启动复算，OUT 指向解包目录。部分包隔离保留并报告，不拼接伪造结果。

回执给 REF、DOC、TIP、父链、TASK_SHA、MANIFEST、工程差异、环境、309 对计数、模板及容量冲突、真实长度、三种布局的步数和漂移、掩码曝光及归一份额、首错、未验项、工作树与私有日志位置。不要给训练效果裁决。最终停在 WAIT_INDEPENDENT_REVIEW 或 HOLD。forwards=0，training=NOT_AUTHORIZED，inference=NOT_AUTHORIZED。
