# MIXVAL 独立 CPU 验收器工程任务书 v1.0

协议 MIXVAL_CPU_AUDIT_01　|　2026-12-28　|　只读复算、主动篡改测试、GitHub 交付

## 0　执行授权和成功定义

执行人 Cursor。只交付可重复运行的验收工程及其证据。使用已存在的 TRI、VAL 正式工件。读旧 FO 收尾文件作为背景和证据边界，不重新执行 FO 收尾、FO/MIXVAL 流水线或任何历史 CLI。禁止模型实例化、前向、反向、训练、生成、额外探针、GPU 作业、AI Review、S 审核、人工语义评分、改 prompt/指标、FIX-S、DINGO。禁止推其他远端。允许离线 CPU tokenizer、读取本地适配器张量和已存词表行。禁止调用 nvidia-smi 或探测 CUDA。不得修复、覆盖、重封或删除原始文件。禁止用运行旧程序“补出”缺失材料。

交付时始终分开下列四项。

|字段|规则|
|---|---|
|historical_claim|从旧回执逐字提取，保留 SEALED、PASS 和旧路由，标注未获本次认可|
|historical_assessment|独立写 INCOMPLETE，formal_route=null，semantic=NOT_ASSESSED，next_allowed=REPORT_ONLY。首次冻结、解封时间和缺失的运行证据不能事后补证|
|recomputed_candidate|从本次独立数值按 §5 算出，只是研究候选。预期 STOP_LEXICAL_REGRESSION|
|auditor_result|只评价新验收工程。通过条件见 §9。即使全部通过也仅可写 READY_FOR_INDEPENDENT_REVIEW，不能解锁训练或授予历史实验 PASS|

旧数据中已知明确错误必须被检出。对“原始交付是否合规”的严格检查必须返回非零。工程可以因正确拒绝历史交付而通过自身测试。绝不将全绿 pytest、数值接近或旧 PASS 单独用作验收依据。

## 1　版本、目录和原件保护

R=git rev-parse --show-toplevel，预期 /data/lxy/agent_memory。分支 h-explore-s-assumed-v1，唯一授权远端 https://github.com/moilxyyyyy/AM.git 或对应 SSH。先读 AGENTS.md。确认 github 实际指向，不能把 origin 当成 GitHub。版本固定如下。

- BASE=9c870f1eeee03816730c2c324057a430c650a028，本次取证版本。其父 CODE=db6106abd83451ddf880a5b7e446860de9c039e7，再上一级 FOBASE=abfe4007eb05b4be814be7edc1dfa706500f7f30。
- 先 fetch 指定分支。首次启动本地和远端须等于 BASE，已有本项目中间提交只允许经链及路径复核后续做。其他漂移 HOLD_PARENT。保留原进度文档未提交删除，记录现有索引及工作树差异。无关变动不处理，依赖被改或索引已有他人暂存则停。禁止 reset、clean、stash、全量 add、force push、改 git 配置。
- P=R/gmem_research，A=R/experiment_artifacts，X=fixv3_mix_value_only_01，D=A/X，O=P/runs/X，B=A/ab_maskfix_b13，A0=A/ab_maskfix_12，旧 W0=R/.local_runs/X。X 出现在路径中时替换为实际值。
- 唯一新增工程 J=P/audits/mixval_cpu_audit_01，包含 spec/、src/、tests/、evidence/、README.md。两份本次文件原样放 J/spec/。若启动文件由用户先放 R，只复制入 J，未跟踪原件不动、不提交。唯一新临时区 W=R/.local_runs/mixval_cpu_audit_01。中间文件、变异副本、临时 ZIP 均限制在 W 的新 attempt 目录，离线库缓存只放在 W/hf，禁止写 W0。所有本次提交相对 BASE 只允许 J 内新增普通文件。
- 每次用 git ls-tree -r -z 和 git cat-file 从 BASE 对象取证，校模式和 blob。对工作树被审文件加 SHA256 前后快照，W0 只取使用的文件。BASE 相对 FOBASE 应只增455项，CODE 的17项均未再变。用清单定位旧文件，不得以当前 HEAD 或 mutable 软链接为信任根。镜像内容禁止软链、硬链及路径越界。原始文件不 chmod、不设置时间、不运行旧 git hook 脚本。历史审核资料不解析。
- 工作目录无关。CLI 所有路径显式传绝对路径。启动前清空 CUDA_VISIBLE_DEVICES，设置 HF_HUB_OFFLINE=1、TRANSFORMERS_OFFLINE=1、HF_HOME 指向 W、OMP_NUM_THREADS=1。使用已有 Python 3.11 环境，记录版本、NumPy、transformers、tokenizers、safetensors 等。执行 python -I -B，禁从 R/src 或 PYTHONPATH 导入。只允许标准库、NumPy、离线 tokenizer 依赖、safetensors 必要 CPU 读取。禁止下载/加载模型；若原 tokenizer 必须 trust_remote_code，仅允许锁摘要后的本地 tokenizer 文件，在隔离子进程执行，不许自定义模型或仓库代码。不可用则 HOLD_LOCAL，不猜测解码。

## 2　工程结构及独立性

新建 J/src/{driver,inventory,canvas,training,trajectory,scoring,findings,certify}.py 和 J/tests/{mutate,challenge,judge,disabled,package_test}.py。src 只读输入，tests 生成副本和封闭式挑战，judge 单独判卷。约定 CLI 在 §9。不得 import gmem、旧 c_verify、旧测试、顾问脚本或调用它们的函数，不得 exec、复制生产业务代码、借子进程调用旧 CLI。允许阅读历史源码作为规范。记录 AST 检查、所有子进程 argv、运行时导入路径和审计读取路径。禁止以 callable、grep 命中或“存在某字段”作为业务验证。禁止对测试样本编号、固定临时路径、已知哈希或特定分数硬编码成功或失败。

按以下三个独立层次执行。

1. 身份层检查 Git、外部原件哈希、ZIP 和内部链接。只证明文件身份。
2. 业务层只收一棵输入镜像和一次性输出目录。不得接收 case_id、expected、patch、测试 seed、原始镜像地址或“关闭校验”参数。先重建计划、训练输入、轨迹、解码、评分及路由并写只读 derived 锁，再打开历史 eval、决策、报告和验收回执比对。禁止用 sources.text 当解码输入、用旧 rank 生成期望 logits、用 metrics 反推目标。模块之间用只读文件和子进程交接。业务层不拿顾问锚点作判定。变异和基线走完全相同的入口。
3. 外部判卷层持有规则表、变异记录和复审锚点。依据实际读取对象、计算输出、定位和预期规则判卷。检查代码和测试代码分开，判卷不能调用生产 verifier 来生成 expected。提供可单独复审的新进程，复核全量证据后才能发新结论。

所有检查输出 findings.jsonl，至少有 rule_id、stage、severity、relative_path、arm、seq、slot、t、step、line、field、expected、observed、evidence_sha256。无关维度 null。浮点写原值。比较必须报告所有独立异常，局部对象无法继续则记 BLOCKED_BY 并继续其他对象。相对路径、行号与键构成定位，不得只报“数据不对”。缺失整段证据时先核文件存在与严格 schema，禁止缺键引发未捕获异常。记录本次实际访问的行数/索引集合、有效工作量及耗时。程序崩溃、未导入、权限错误、超时和未执行均不能算击杀。

退出码：0 当前命令合格，10 业务检查正常完成并发现违规，20 HOLD，30 内部错误。driver 仅在严格基线或挑战子进程按预期返回10且证据正确时计通过。禁止 shell 无条件吞错、测试捕获一切异常后当成功。运行用 subprocess.run 记录真实返回值和 stdout/stderr，保留首错。

## 3　基线审计范围

### 3.1　文件及 C 收尾

核 O/delivery/MIXVAL_Review_01.zip 的实际字节 SHA256 应为 01e8527208b231d317a9d34da616074b8eaaba18dabb0057c399d7f07d6a91ec，并和 .sha256 文件、Git blob 一起比较。CRC、重复路径、路径穿越、软链和成员集逐项检查，不直接解压到原仓库。manifest.sha256 预期 451 项，摘要 36ad3ac8567dd270799bfececbf3782977884330073c27743351dce3145387ad。每项应在 Git 和 ZIP 中字节相同，包预期另含 manifest 自身。artifact_inventory.tsv 在包外，独立对账并报告原要求缺项。不得为了符合旧任务书重打包历史 ZIP。

核 P/audits/X/fo_closeout/ 的七项及 seal，输出逐项对账。将 train、metrics、endpoints 与 verifier_stdout 的 report 比对，和旧 A/fixv3_fo_matched_01 的端点与日志汇总交叉核。旧 MIX/FO 曝光2778/924、共享924、C 34/35、S 14/8、SC 5/5。仅做已有结论一致性核查，不重新执行旧 FO 脚本。列缺失的逐轮、逐槽、来源表及清单，指出 seal 只列文件名。旧 FO 不是新 V 的验收器。

### 3.2　逐行面板和画布

从 A0/source/qualification.jsonl 取 I_common=F_common=1、keep=true，fit 385→309，inner_dev 69→57。group_key 不交。训练用 B/freeze/train.jsonl 原序和 B/freeze/fit_inputs.jsonl 按 uid 连接，T2、H、S_assumed=YES_EXPLORATORY_ONLY、S_cert=NOT_REVIEWED。每臂926行，FULL/PLAN/FILL=309/309/308。一个 n=0 无 FILL。FILL 共620个值，保留两个带首尾空格的原值。训练可见 O、完整 H、完整 N，D 空。推理按 B/infer/inputs.jsonl 行号从1起，n=1/2/3/4 各1/51/4/1。校 request_id 唯一、drop 升序唯一合法、每个 n 与槽数一致。评分前禁止读取 B/score/gold.jsonl 正文，身份扫描可只散列。不得重划面板。

独立重建 tokenizer 输入。固定 R/models/iLLaDA-8B-Instruct，读取原 tokenizer 配置、词表及模板，禁用模型加载。参考 BASE 的 models/prompt_v3.py、views_v3.py、state/wire.py、experiment/h_explore_canvas.py、mixval/canvas.py 只读规范。UTF-8 compact JSON，不排序，ensure_ascii=False，allow_nan=False。按 O,H,N,D 顺序序列化，fit 由 old_items、old_dialogue、new_dialogue 转成公开 [role,text] 数组。尖括号替换为字面反斜杠 u003c、u003e，对仍出现的特殊标记按 tokenizer.all_special_tokens 顺序将首字符作四位小写 Unicode 转义。数组摘要为 compact JSON 字节 SHA256，active 布尔转 0/1。核 P/prompts/mixval 下 common.txt、tri.txt、val.txt 无 BOM 无末尾 LF，SHA256 顺序如下。

~~~text
2da7e1d41bef1352b9099ae130fcdba001d9d207cd0008baeeb4f76f5a489f8a
2cc91acc898eb38b220677711f62b46682aae4cdbbfcc119074cf76c034f3d85
debc681778c203ef9644a8ff2b58cdd1b1a2702427dc5ccf58870e555c99a478
~~~

FILL 消息 common + LF + 臂格式 + LF + DATA + LF + payload。旧 FULL、PLAN 消息为 prompts/v3/common.txt + 两 LF + TASK=T2 MODE=对应大写模式 + LF + 对应小写模式.txt + LF + DATA + LF + payload。单条 user，apply_chat_template(tokenize=True,add_generation_prompt=True)，仅签名显式有 enable_thinking 才设 False。后缀分段 encode 不添特殊 token。FILL 在消息后分别追加 "PLAN\n"、compact {drop,n}、每个 "\nSLOT j\n" 和96个5，j 从0起。FULL/PLAN 消息后分别640/96个5。长度上限8192，无截断。FULL/PLAN 正文为转义的 compact 原 target，TRI 各槽同法编码 item，VAL 只 encode(item[0]) 原文。不得使用旧 V1 数组。固定区不变。洞 truth 是正文、首2、补2至宽。b=正文长+1，r=宽−b。前 b 权重1，余位 min(0.05,0.2*b/r)，r=0 不除。输出每个画布的长度、洞坐标、truth/weights/空输入摘要、正文与尾长。原记录没有权重摘要时区分“独立推算”和“已核历史实测”。

### 3.3　训练曝光、端点

用 Python 3.11 各轮 e=0,1,2 对 range(926) 列表 Random(42+e).shuffle。o 为轮内0起序号，i 为原行号。逐行生成 [58*e+o//16+1,e,o,i,min(16,926-16*(o//16)),mode,uid,seed]，seed 为 SHA256("fo1|42|e|i" 以十进制实际值替入)前8字节大端模2**63。compact 数组逐行 LF，计划 SHA256 为 87ef75443b28cce3d1818ce93d463bf45454eb092e0bf678a99925f41a90be55。对照 D/panel/plan.jsonl，不能把计划本身当生成器。

随机噪声另用 Random(int.from_bytes(SHA256(f"42|{e}|{uid}|H|{mode}|0".encode()).digest()[:8],"big"))。仅多槽 FILL 抽 random()<0.25，命中 serial 后 randrange(n)，过去真值、未来全遮不监督、当前参与。其余全洞参与。抽 random()<0.25 全遮，否则再抽 t=0.05+0.95*random()，参与位升序逐位 random()<t。没有任何权重1的参与位被遮则 forced_full=true，遮全部参与位。未遮参与位恢复真值，active 只含实际遮住的参与位。独立逐行核 n_active、n_loss_positions、active_sha256、truth_sha256、input_sha256、serial/current_slot/forced_full、weight、drop_seed、denom、行键。辅助行另核 A0/audit/masks.jsonl。RNG 摘要核字段长度、两臂实际记录一致性，不能凭摘要宣称重现 CUDA 随机流。

核 D/train/{TRI,VAL}/ 的 exposures、steps、init、endpoint、reload。按 O/runtime/*/ticket.json 和阶段定位 out、exit、result，核 pilot 前64行4步，rest 续到174，分段与正式 exposure/step 按字节拼接一致。首批 FULL/PLAN/FILL=28/18/18。检查 scaled_loss=loss*weight/denom，逐步 loss_mean、scaled_sum、active、n_exec、梯度范数正且有限，所有标量拒绝非有限。lr 为 5e-5*s/9 至9步，随后 5e-5*(1+cos(pi*(s-9)/165))/2。步间 after=下一 before，4→5 不例外，仅174步前后相同。核 endpoint.trainable_sha256 与末步，初态与 B/train/FIX4/summary.json 按对应键核。浮点误差≤1e−12，lr 绝对误差≤1e−16。无原始 logits 不重建 CE 或优化器矩。

端点按 W0/train/{arm}/adapter 的 adapter_config.json、adapter_model.safetensors 实际文件复核。CPU 读取448个张量、41943040参数、LoRA A/B 键、rank16、alpha32、dropout0.05、7个目标模块、FP32 和有限性。按原 ab_b13.train.state_digest 定义独立实现排序键名 UTF-8 后接连续张量原始字节累计 SHA256。PEFT 键与含 default 的模型键分开核，禁止直接混比。逐张量输出键、shape、dtype、摘要。PEFT 预期 TRI da4ac33c402382b8cfcf77fcbfc82e05a2857581657b5f69d968139827a03510，VAL bf65b87ac0476005d9e381b9d6ae6a1fccf3d076bb4fca4d39c0e82f776444c1。核 endpoint.adapter_sha256、reload.result、ticket 和预测身份。不能据此追认当时模型实际挂载。禁止读 pickle 断点或运行 torch.load。

## 4　逐请求、逐轮与词表行

精确枚举 D/pred/{arm}/{seq:03d}/{raw.json,trace.jsonl,receipt.json}，114组三件套。receipt 对 raw、trace 的 SHA 使用实际文件字节。核请求身份、plan、两臂各自的 adapter_digest、闭区间 slot_positions、input_sha256、length、forwards。检查日志中 pilot 为1、8、38、49，rest 为余集，各臂57个唯一请求。无完整账本只说明记录所示，不声称绝无其他启动。

从盲画布完整 token 向量 x 开始，不用 raw 的洞位置初始化。每轮 t=1…64，free 为全部洞内仍为5的位置，k=ceil(len(free)/(65−t))。核 x_sha256、t、forward_index、free、k、nonfinite_count=0。rank 每行 [q,id,entropy_hex]，位置集合和长度与 free 相同；0≤id<155136 且非0/1/5/6，熵 float.fromhex 有限，按熵和位置升序。commits 等于前 k 的位置及 ID，check_ids 与之相符但只算冗余字段。重建首 EOS 向量，先核 eos_before，仅更新仍为5的合法位，再核 eos_after、固定区逐位不变、z_sha256 和下一轮 x。所有 token 最终逐位等于 raw.slots，洞序号从0起，末态无5。逐轮记录实际与预期摘要及写入数。

每轮首提交位置 q0 核 check_row.q，按 W0/rows/{arm}/{seq:03d}/t{t:02d}.f32 定位。每份620544字节、小端 float32、155136项，全有限，SHA256 与 check_row 相符。一次只读一行，允许 CPU float64 稳定 logsumexp，排除禁词，argmax 并列选最小合法 ID，H=log(sum(exp(z−max)))−sum(p*(z−max))，与 rank 首项熵误差≤2e−5+2e−5*abs(H)。记录实际差与最大误差。此项只覆盖7296个首提交位置，不能推断其余排名的模型真实性。额外报告 q0 命中首位、最终 cut 位置的覆盖率，不新增前向。

每槽首2之前解码，无2取全槽。tokenizer.decode(...,skip_special_tokens=True)，逐字符对归档文本。记录 cut、首位置候选和提交轮次、最终 cut 位置首次以2为候选的轮次、写入轮次及之前同槽右侧已写入2的数量，all_eos 表示96位均为2。保存实际 ID 摘要，禁止修补正文。

## 5　独立评分和判据

用 §4 实际解码文本，按 B/score/gold.jsonl 的 request_id 联表，逐条核 O/H/N/plan 和输入相等，G 长度=n，仅匹配 G 的 value。完整监督定义以 BASE 根目录 CURSOR_TASK_FIXV3_FO_Closeout_MIX_ValueOnly_v1.0.md §7 为准，原文件 SHA256=28735d75272f15c3e04c2dfec78cc5b1c4364312a92e93f760f04f6bacb0ce14。禁止以旧 score.py 的行为覆盖文档。

- norm=NFKC 后 casefold，再按空白切分并以单空格连接。TRI 主值仅当原串以 `["` 起始且 JSONDecoder.raw_decode(text,1) 读到完整首字符串时取它。VAL 取原文，strip 后为空、首字符属左方括号/左花括号/ASCII双引号/反引号、原文含 CR 或 LF、strip 后忽略大小写命中 `^(?:slot\s*\d+\b|plan\s*[:=]|value\s*[:=])` 均置空。共同 norm 后无 isalnum 或等于 user、user is、user has 也置空。核旧 reasons 仅按格式层记录。
- R=非空值数，Z=1[R=0]，DUP=非空值有完全重复。若等于未 drop 的 O 旧值或此前已出现则置空得到 clean，U=非空 clean 数，C=1[U=n]。S_native 要求全槽有 EOS 且每槽值可读，TRI 还需全文 json.loads 成三元素数组，前两项非空白字符串、第三项字符串或 null。Q=C*S_native。Q_VAL 为57例 Q 的和。
- 以 re.findall(r"[^\W_]+",norm(s)) 取词频。重合 F1=2*交集词数/max(1,双方词数和)。每来源枚举 n! 个参考排列，按槽顺序求和除以 n，最大为 L，同分取字典序最小排列。L_end 将缺 EOS 的值在去重前置空后重算。L_relax 两臂先 lstrip，遇 `["` 读首字符串，未闭合取此前缀后至下一个双引号前或末尾的字面片段，否则取全原文。共同规范化、短残片过滤、去重、枚举重新执行。不得引用主差值。输出三套逐槽值及每来源匹配排列。
- 来源等权 VAL−TRI，np.random.Generator(np.random.PCG64(2701)).integers(0,57,size=(10000,57),dtype=np.int64)。连续小端 int64 摘要 c091e077387b6efa103ce3e5dc1d31bb2769e8837cdfd4286519839bbef4fcb9。对每个来源指标的差向量取重采样均值和 linear 2.5%、97.5% 分位数。整数保护使用总组数差。保留未舍入分数、分层 n/drop、C/Z/DUP 转移、R>0 四格及其 dL 贡献，报告 Q×L。
- 按优先级只取第一项。dL≤−.03 且上界<0 为 STOP_LEXICAL_REGRESSION。dC<−2 或 dZ>2 或 dDUP>2 为 STOP_VALUE_GUARD。若 dL≥.03 且下界>0，先看 dL_relax 或 dL_end≤0 时为 EXTRACTION_SENSITIVE_REPORT_ONLY，否则 10*Q_VAL<171 为 VALUE_SIGNAL_LOW_DELIVERY，余为 VALUE_SIGNAL_REPLICATION_ONLY。其余 dC≥6 或 dZ≤−6 为 READABILITY_ONLY，否则 INCONCLUSIVE_STOP。绝对值≤1e−12 的零附近浮点视零。历史工程失败时正式路由始终 null。
- 逐项比较 D/eval/{arm}/sources.jsonl、paired.jsonl、metrics.json、decision_candidate.json、O/decision.json、REPORT.md 内嵌 metrics 和 verify/final.json，逐一列原值、独立值、差异、影响。旧 paired 只含 seq/TRI/VAL/dL。完成后把独立计算的完整表存新目录。

### 5.1　外部判卷复审锚点

锚点仅写入 tests/expected 和判卷器。verifier 先从材料推导，后由 judge 比较。完整整数全等，表内高精度浮点≤1e−12。

|实测对象|TRI|VAL|
|---|---:|---:|
|曝光、步|2778 / 174|2778 / 174|
|active|543375|544077|
|PLAN forced_full|36|36|
|FILL serial / FILL forced_full|235 / 0|235 / 6|
|请求、槽、轮、rank、写入|57 / 119 / 3648 / 368720 / 11424|同左|
|cut=0 / cut=1…7 / 无 EOS|0 / 25 / 0|52 / 31 / 0|
|R / U / C / Z / DUP|91 / 79 / 33 / 14 / 8|67 / 59 / 22 / 24 / 5|
|S_native / Q|14 / 7|30 / 22|
|L|0.22543729178290117|0.14563664969193843|

FILL 回退差异按**全训练曝光**1起行号为144、435、848、1553、2038、2273。TRI 对应 active 为24、10、9、8、6、9，VAL 为192、96、192、96、96、96。前两臂共享 PLAN 回退不应混入上述差异。VAL 的52个 cut=0 中50个全槽为2，另两个为 #50 槽0 和 #55 槽0。首位置提交轮次中位数 TRI 2、VAL 60。dL=−0.07980064209096277，区间 [−0.13211111844997342,−0.02650090723372227]，dL_end=dL，dL_relax=−0.09135930064210256。不得以数值相同证明算法实际实现。

原件严格基线必须实际检出以下问题。按原路径和原内容锁定，禁止通配豁免。

- D/eval/metrics.json 的 Q_VAL=0 应为22，dL_relax 误用 dL，追踪镜像字段到候选和报告。dL_end 恰相等，列为实现缺陷，不列数值差异。原候选仍为 STOP_LEXICAL_REGRESSION。
- O/locks/freeze.json 只含计划，D/raw_seal.json 仅数量和状态，独立终验未绑定上游。O/tests/cpu.xml 32项不等于完整覆盖。无完整计量与提交前独立验证。旧 verifier/c_verify.py 仅验 C。列缺 T01–T18 子例、空验收和旧 C 缺项。旧 CLAIM 不能盖过重算。
- 对旧源代码的静态结论独立列入 source_review.md，逐项引用文件、函数及行号，记录“历史动作不可追溯”。不要伪造 AST 证明实际运行。实际测试验的是新工程。任何未列出的数据不一致另列 HOLD_DATA，不能扩大基线容错表。

## 6　主动篡改方法

### 6.1　防止假阳性

建立只读基线镜像 M0。每个测试由外部 harness 从同一真实基线创建独立视图，使用完整复制、reflink 或严格只读底层加独立写时复制层，不用硬链。已存词表约4.53 GB，不按测试个数重复占盘，未变文件只读复用。每次变异落到真实文件，fsync，关闭后由第三个 reader 复读目标，证明原键存在、旧新值不同、目标摘要已变、原件未变且只发生许可差异。每个测试单独临时目录，生产输入不得写。若修改文件后不再能被解析，只有专门的格式负例可计分。

正式验收器与变异测试都调用同一个 check 入口、同一实现与规则。随机无意义目录名，expected 文件留在检查进程之外。先对未变副本执行检查，业务报告须复现基线。对每个变异用同一规则提取 B=基线发现集合、M=变异后发现集合，集合键含规则、对象定位及预期/实测值摘要。要求 M−B 中存在指定规则和对象，并校验检测值源于变异，单凭旧基线的 exit 10 不能过。不能只靠同一异常消息。修复型对照则验证 B−M 精确减少目标缺陷，仍拒绝历史正式通过。

每个业务负例至少做一次“联动摘要”版本。同步更新 raw→receipt、trace→raw→receipt、对应清单及依赖哈希；同改曝光时同步其 runtime 分段副本；同改候选时同步报告镜像。基于 BASE 的外部校验自然会报变化，允许身份层记录但禁止因此提前结束业务层。副本内部索引按新字节重建，不伪造签名、Git 历史或原封存。严格 Git、ZIP 测试独立计分。所有非身份负例必须命中预定业务规则，PATH、HASH、MANIFEST、旧缺陷、普通错误和异常退出均不计。不能将缺证变成自动成功。

允许缓存按输入字节、规则版本、依赖文件和代码哈希寻址的未变记录。每次新进程，新改对象与所有受影响下游必须重算并出具实际读取摘要。首轮和最终复算完全禁缓存。不同输入共用缓存键、依赖未失效或仅检查 inode/mtime 一律失败。

### 6.2　固定挑战清单

同一份历史数据在不同层次有不同职责。M01–03 在文件层判卷，M47 在测试证据层判卷，其他在业务层判卷。生成器与判卷器不向 verifier 提供原始副本。镜像中原 delivery ZIP 仅供文件层，业务层禁读其备份。M04 使用盲输入 ID 与对应 seq 的预测身份序列核对，不以 gold 的物理行序为准。M05–06 的 CANVAS_INPUT 指盲画布整串 ID 摘要与 raw.input_sha256 不一致。训练原文件按其实际字节保留。M40 和动态分数扰动只改归档主 L 所在字段及直接下游 dL、区间、报告镜像，保留真实 raw、解码文本、独立重算结果不可改。统计 delta 与影响到的派生字段必须记录。M42、M43 在错误值原本就存在时，以 observed 变化判别。M48 必填派生 formal_route=null，禁止默认信任旧回执。

若某个变异有多个自然下游差异，提前按数据依赖图登记允许出现的附带规则、受影响对象范围和因果路径，禁止事后扩大容错。所有数值型告警的 expected、observed 都需由独立判卷器核对；不得只检查规则名。

下表是必做负例，逐行一个独立 case。代码实现前逐项转录 J/spec/required_cases.json 冻结，包含 stage、选择器、操作、预期规则、精确定位、原值前提、联动修改项。独立 judge 从本 Markdown 的表格取 ID/规则比对注册表，禁止从 pytest 收集列表生成要求。未特别指定均取 TRI、#001、槽0、轮1、曝光第1行，序号1起，槽0起。规则名固定，定位必须细到被改对象。表中“首”按臂 TRI 在前、对象序号及行号升序。改摘要统一翻转首个十六进制字符。每个 case 前后都有基线对照，按 §6.1 验差。

|ID|必须操作|目标规则|
|---|---|---|
|M01|从旧交付 ZIP 的副本删首个 raw 成员并重算 ZIP 文件摘要|ZIP_MEMBER|
|M02|副本 ZIP 增加一个同名 trace 成员，内容相同|ZIP_DUP|
|M03|把旧 inventory 中首个 raw 的 SHA 改掉，保留实际 raw|INVENTORY_LINK|
|M04|交换盲输入第1、2行，保持57行，参考顺序不变|INPUT_ORDER|
|M05|VAL 模板正文换为 TRI，按实际模板重新构造盲输入，与 VAL 原始画布摘要比|CANVAS_INPUT|
|M06|删除 #001 输入 N 最后一个 turn，保留 O、H、plan|CANVAS_INPUT|
|M07|计划第1行 denom 16→15，并使两臂对应曝光分母、scaled_loss、步汇总随动|PLAN_DENOM|
|M08|交换计划前两行，重写 o 保持0和1，数量不变|PLAN_INDEX|
|M09|VAL 训练曝光第144行 forced_full 改 false|NOISE_FALLBACK|
|M10|TRI 第4行 serial 当前槽0改1|SERIAL_SLOT|
|M11|VAL 第435行 active_sha256 替换为 TRI 同行|ACTIVE_MASK|
|M12|TRI 第9行 input_sha256 改为 VAL 同行|TRAIN_INPUT|
|M13|TRI 第4行 truth_sha256 改为 VAL 同行|TRAIN_TRUTH|
|M14|TRI 第1行 scaled_loss 加0.125并同步 steps.scaled_sum|LOSS_SCALE|
|M15|VAL 第1行 n_loss_positions 加1|LOSS_COUNT|
|M16|VAL 第1行 rng_before.cuda 改摘要|RNG_PAIR|
|M17|第5步 before 改摘要，保持第4步 after|STEP_CHAIN|
|M18|第174步 lr 改为0.00001|LR_RULE|
|M19|第174步 after 改摘要，连带 endpoint.trainable_sha256|ZERO_LR|
|M20|VAL 的 reload.result.peft_digest 换 TRI|RELOAD_LINK|
|M21|把 TRI 的 endpoint、reload、ticket、所有 raw 及 receipt 中 PEFT 摘要全换 VAL|ARM_COLLISION|
|M22|pilot 结果列表的8换成未入 pilot 的2，rest 保留|DISPATCH_SET|
|M23|移走 #001 的 receipt，raw 数仍57|RECEIPT_MISSING|
|M24|#001 raw 和 receipt 同改 request_id 为 #002|REQUEST_JOIN|
|M25|#001 trace 去掉末轮|ROUND_COUNT|
|M26|#001 轮1把 rank 末项位置改为倒数第二项位置|FREE_SET|
|M27|#001 轮1交换 rank 第4、5项，前三项不变|RANK_ORDER|
|M28|#001 轮1把 k 加1并按新 k 扩展 commits 与 check_ids|K_RULE|
|M29|#001 轮1首项 rank 的 id 及对应 commits、check_ids 同改5|ILLEGAL_ID|
|M30|#001 轮1首个 commit 位置替换为 rank 第4项的位置|COMMIT_SELECTION|
|M31|#001 轮1将 eos_after 的第二槽改 null|EOS_STATE|
|M32|#001 轮1 z_sha256 和轮2 x_sha256 同改为同一错误摘要|STATE_REBUILD|
|M33|#001 raw 末态槽0首 ID 7257 改2，更新 receipt|FINAL_IDS|
|M34|#001 轮1 check_row.q 改第二提交位置|CHECK_POSITION|
|M35|#001 轮1 f32 副本把合法非胜者改为有限最大值+100，更新 check_row 和所有关联摘要|ROW_ARGMAX|
|M36|#001 轮1 f32 副本保持原胜者，设其分数100、其余合法分数0，联动摘要|ROW_ENTROPY|
|M37|VAL #001 sources.texts[0] 从空改为 Does|DECODE_TEXT|
|M38|VAL #001 sources.cuts[0] 从0改1|CUT|
|M39|TRI #045 sources.perm 从[1,0]改[0,1]|MATCH_PERM|
|M40|VAL #045 的 L 从0.75改0.65，同改 paired 和汇总、区间|SOURCE_SCORE|
|M41|把 dL_end 改为 dL+0.01，联动所有汇总|END_SCORE|
|M42|把旧 dL_relax 改为0，要求新差异实际值是0|RELAX_SCORE|
|M43|把旧 Q_VAL 改成21，必须定位21与22的差异|Q_COUNT|
|M44|将 bootstrap 区间替换为 seed=2702 的实际重算结果|BOOTSTRAP|
|M45|所有候选、报告、final 路由同改为 INCONCLUSIVE_STOP|ROUTE_PRIORITY|
|M46|只改 REPORT.md 内 L_TRI 加0.1|REPORT_LINK|
|M47|CPU XML 删首个 testcase 但保留 tests 属性原数|XML_COUNT|
|M48|用下述历史空壳组合攻击|EMPTY_EVIDENCE|

M48 在真实副本中两臂曝光各2778行 {}、步各174行 {}、reload={}、endpoint 仅伪摘要、114个 raw={}，删除 trace 和 receipt，保留空壳 seal，metrics={}，候选和 final 写 FAKE_ROUTE。必须同时指出 EMPTY_EVIDENCE、缺轨迹、缺回执、候选无效和无法确认路由，不能异常退出或发 PASS。新验收器独立运行，不调用旧 controller。

M35/M36 的 f32 不得自行生成当成原行。若本地已丢失则该项 BLOCKED，允许继续其余核查及上传明确不合格的缺证报告，严禁 COMPLETE。若缺 tokenizer 导致无法生成正对照，禁止使用旧 sources 冒充正常复算。缺原件永远不靠重跑补齐。

## 7　防止写死答案、只验摘要或伪造测试

### 7.1　真实副本上的六个非破坏性对照

每个独立运行，均保留历史工程 INCOMPLETE。业务检查使用复算得到的期望，不能规定“见到22就绿”。

|ID|操作|必须观察到|
|---|---|---|
|P01|全新未改镜像，无缓存|逐行复现原基线、数值及已知缺陷|
|P02|只对 TRI #001 raw 对象键逆序、改缩进，同步 receipt 和副本索引|身份层差异存在，业务层的重建、评分及发现集合不变|
|P03|只将副本 Q_VAL 在 metrics、candidate metrics、REPORT 中修正为独立实算|Q_COUNT 数值缺陷消失，RELAX_SCORE 保留|
|P04|只将副本 dL_relax 在上述三个位置修正|RELAX_SCORE 消失，Q_COUNT 保留|
|P05|同时修正两项|两类数值缺陷均消失，历史治理缺陷和研究候选仍保留|
|P06|只逆序排列 gold 的57行，不改任何 ID 与内容，重建副本索引|按 request_id 连接，评分全等，不发生错位|

P02、P06 的文件哈希差异与固定身份差异单列，不计业务告警。P03–05 消失的是数值差异，静态源码中旧常量赋值的记录必须保留。副本不保存为正式修正版。

### 7.2　提交后生成20个动态挑战

先提交完整程序和测试得到 AUDIT_CODE。再由独立调度器用 secrets.token_bytes(32) 生成 nonce，写 W，先记录 SHA256(nonce) 和 AUDIT_CODE，挑战结束才在证据中公开 nonce.hex()。生成器用 Random(int.from_bytes(SHA256(nonce + bytes.fromhex(AUDIT_CODE)).digest(),"big"))。按组依次无放回 sample 4 个，候选列表按臂 TRI、VAL 再按整数键升序排列，排除相同规则的固定目标。每个独立副本。非零扰动通过 randint(1,9)/1000 产生，记录随机流与实际修改值。命名 H01–H20。

- H01–04 从两臂2778行各组成的全集选，改 scaled_loss 加扰动，同步步骤和 runtime。规则 LOSS_SCALE。
- H05–08 从两臂各57请求、t=1…63 选，z 和下轮 x 同改为 SHA256(原摘要字符串 UTF-8)，规则 STATE_REBUILD。
- H09–12 从 rank 长度至少 k+2 的所有轮选，交换第 k+1、k+2 名，规则 RANK_ORDER。
- H13–16 从两臂119槽的全体槽选，raw 在首 EOS 位置把2改为合法普通 ID 6087，保持 trace，规则 FINAL_IDS。
- H17–20 从 L 介于0.01和0.99的来源臂对选，改 L 加扰动，联动 paired 及汇总，规则 SOURCE_SCORE。

独立 judge 重放 nonce 的选择顺序和扰动。不得在挑战后改程序、在 verifier 内读取 challenge 列表、预期异常、工作根原件或比较同路径未篡改副本。对每组至少再提供一个由复审者自行指定非默认 nonce 的重放命令。重放只写新目录，不改变正式证据。

### 7.3　失能替身与验收器自身负例

测试 harness 在验收进程**外部**替换执行文件。生产不接受 bypass 参数。对以下每个替身分别重放原基线、M01–48、H01–20、P01–06。每个替身用合法的相同 JSON 协议和可读输出，不能靠命令不存在或接口解析失败过关。

|替身|实现|必须导致判卷失败的关键原因|
|---|---|---|
|A|始终返回0和无异常|漏报严格基线和业务负例|
|B|只抄历史 final/status|错误接受历史路由，漏报 M48|
|C|只数请求、步和行数|漏报等长变异 M12、M27、M45|
|D|只验散列和文件清单|漏报内部重新签摘要后的 M14、M32、M40|
|E|返回第一次真实基线 findings 与 derived，永不重算|M−B 为空，且 P03–05 不撤告警|
|F|所有输入恒报拒绝并列出全部规则码|缺精确差分定位且 P02/P06 误报|

每个替身必须有指定原因的失败证据，不能仅因源码签名不同被拦截。替身外再对真实程序做三次**单点失能**，只在 W 复制源码并以可复核的小补丁分别停用 STEP_CHAIN、RANK_ORDER、Q_COUNT 数值比较。每个副本必须能启动、仍能读真实数据、在无关检查上保持有效，分别让 M17、M27、M43 的预期规则缺失；即便其他规则也报错，judge 必须拒绝这一套件。保存三份 diff 和受影响回执。禁止把测试改成断言坏替身自己的返回值。

判卷器自身也必须测试。以真实完整证据副本分别删除一个 case、重复一个 ID、替换错误码、改定位、删 stderr/读取清单、将执行耗时伪成负值、复用其他 case 的报告、删一个替身结果、改报告 Q、改 final 路由、把缺证写成 PASS，均重新计算相邻摘要。独立 certify 必须逐个拒绝，分别记录 J01–J11。再对新交付 ZIP 副本做删成员、加重复路径、同名换字节后重写 ZIP 摘要，K01–03 均应由包验证拒绝。K 测试用预交付包，不把最终包摘要写回包内形成循环。

## 8　证据格式、流程和停止条件

J/evidence/ 下实际提交以下内容，采用 UTF-8、LF、有限数值、稳定键序。二进制、原始对话、原始适配器、f32、临时输入副本、含秘密的日志均不得再上传。已有 Git 材料用路径、行号、Git blob、SHA256 引用，避免二次复制训练或对话数据。禁止上传令牌、密钥或用户环境变量。审计证据保证复审者可从 BASE 和本次提交重做。

- provenance/ 下含 inventory.tsv、parent_before/after、原 ZIP 差异、版本、依赖锁、代码和规范摘要、tokenizer 输入资产摘要、离线/设备环境、命令 JSONL、stdout/stderr、导入及读取记录。清单按相对路径排序，字段 path、size、mode、sha256、git_blob、class。
- baseline/ 下含 prompt_audit、panel、每臂2778行 exposure_checks、174行 step_checks、endpoint_tensors、114行 requests、7296行 rounds、7296行 check_rows、238行 slots、114行 sources、57行 paired、bootstrap、metrics、candidate、findings、source_review.md、coverage 和 decision。逐项表含对象主键、重算值与旧值或其摘要、规则、差异、证据等级。区分 RECOMPUTED、RECORDED_ONLY、UNAVAILABLE、CONTRADICTION。实际业务数值及差异必须直接可读。保留去掉原文的 cut、token摘要、匹配、L 三口径、Q 和错误原因。每个输出 JSON 或 JSONL 扩展名固定到 README。
- tests/ 下含 required_vs_run、tests.xml、seed_commit、nonce、case_index、mutation.jsonl、controls、disabled、ablations、judge_negative、package_negative 和各 case 证据。每项有 case_id、实际 nodeid/入口、AUDIT_CODE、baseline_digest、输入对象、变异前后字节摘要、补丁或精确操作、联动对象、目标业务规则及定位、实际 rule/定位/值、读入摘要、判定器返回码、stdout/stderr 路径、差异集合、判卷结果、耗时。敏感值只用摘要。按内容寻址去重日志，同一文件只存一次，逐项保留引用和独有运行记录。缺索引目标视为未执行。不要上传数十份相同大表。
- REPORT.md 逐项回答原件是否一致、哪些历史结论被修正、哪部分无法追认、两臂差值、轨迹时序、三类反证和动态挑战、所有缺证及影响。OPEN_ISSUES.md 列每个 unresolved 项；禁止“见上表”空壳。decision.json 分开写 §0 四项和实际计数。保留 raw 输入身份和派生结果两条锁。

### 8.1　命令契约

这些是需新实现的入口。执行前先实现所有命令与依赖，禁止改旧 CLI。规格和最初完整代码提交到本地后才能开始计分运行。自测可在 W 上进行，不计正式结果。以下逐行执行，外层命令只有在其定义的阶段完成时返回0。不能把预期的严格拒绝写为旧实验通过。

~~~bash
set -euo pipefail
cd /data/lxy/agent_memory
R="$(git rev-parse --show-toplevel)"
J="$R/gmem_research/audits/mixval_cpu_audit_01"
W="$R/.local_runs/mixval_cpu_audit_01"
PY="$R/gmem_research/runs/v3_h_exploratory_01/dingo_hfill_v1/.venv/bin/python"
export CUDA_VISIBLE_DEVICES="" NVIDIA_VISIBLE_DEVICES=none
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=1
export HF_HOME="$W/hf" TOKENIZERS_PARALLELISM=false
unset PYTHONPATH
audit_mixval_cpu() {
  "$PY" -I -B "$J/src/driver.py" --root "$R" --work "$W" --base 9c870f1eeee03816730c2c324057a430c650a028 "$@"
}
audit_mixval_cpu preflight
audit_mixval_cpu snapshot
audit_mixval_cpu verify-baseline
audit_mixval_cpu test
audit_mixval_cpu challenge
audit_mixval_cpu test-disabled
audit_mixval_cpu test-judge
audit_mixval_cpu verify-fresh
audit_mixval_cpu report
audit_mixval_cpu test-package
audit_mixval_cpu certify
audit_mixval_cpu package
audit_mixval_cpu verify-package
~~~

原 worker 解释器不可用时可用 P/.venv/bin/python，先锁版本并核本地 tokenizer 和必要 CPU 依赖。preflight 验路径、空间、输入、父状态和代码指纹。snapshot 只从可信输入制作镜像。verify-baseline 运行严格子进程并核 §5.1，必须确实收到10和精确已知违规，输出新的历史不合格意见。test 检查注册表与 Markdown、可发现测试双向覆盖，challenge 后由 certify 再核实际执行集合。test 强制运行独立手算金例，n=2、keep 空、参考 red tea 与 blue cup，顺序颠倒得 L=1 和排列[1,0]，重复 red tea 得 R=2、U=1、C=0、L=0.5，两个 user 得 Z=1。另测无 EOS 时 L_end 归零、未闭合首串只在 relax 命中、无效 JSON 尾允许读完整首串。逐项测路由保护组数2/3、改善5/6、Q=17/18、dL=±0.03、上下界为0、正向敏感性分数≤0及优先级。合成金例只补真实原件未命中的分支，不计入 M/P/H。challenge 执行真实 M/P/H 套件。test-disabled、test-judge 见 §7。verify-fresh 在新进程、新路径、无缓存下重跑真实基线和全部规则，剔除允许的时间、进程和绝对路径后，派生业务表和发现集合必须逐字节一致。report 只写候选，不得先声明验收成功。test-package 使用临时预交付包。certify 为新进程，重新读取所有原始证据核报告、预期集合、计数、差分和上游锁，不接受 summary PASS。test-judge 在 W 用已生成的真实基线、测试和临时报告准备完整判卷输入副本，先验证同一判卷核心能接受未变副本，再做 J01–11；J 和 K 结果由外层 certify 检查，内层不要求自己的未来结果，禁止递归或生产跳过选项。package 和 verify-package 见 §9。

还必须实现以下复审接口并在 README 给可复制命令。使用同一已锁 AUDIT_CODE，所有重放输出只落 W 新子目录。

- `audit_mixval_cpu replay --case M32`，单独重建挑选的真实变异并报告前后差分，支持全部 M/P/H，H 默认读取已公开 nonce。
- `audit_mixval_cpu replay-random --nonce-hex <64位十六进制>`，使用复审者新种子执行20个额外动态挑战。
- `audit_mixval_cpu replay-public`，仅 Git 公开源，在无本地模型环境下复算日志、位置回放、归档文本评分及可用负例。显式 PUBLIC_PARTIAL，区分归档文本和独立解码，绝不出完整通过回执。
- `audit_mixval_cpu inspect-case --case M48`，展示每条证据路径和首个业务拒绝原因，不重新写入 J。

新工程允许修自己的缺陷。正式计分后如需修复，先保存失败 run ID、差异、原因和旧证据摘要，另提 CODE，在新 attempt 从头完整重验，旧尝试不得算入通过数。不得改原要求、降阈值、删除失败案例或挑 seed。原件矛盾、工作树被改、变异意外写穿、GPU 意外调用立即停。缺本地材料先尽可能做合法的公开与其余独立核查；只可报告 BLOCKED 或 PARTIAL。对判定器自身漏检，优先修实现并重跑 CPU 验收，不能靠声明风险放行。

## 9　判卷硬门、GitHub 交付与暂停

完整通过要求同时满足：

1. BASE 保护零新增历史差异，核完451项及原 ZIP；两臂训练全量、114请求、7296轮、7296词表首行、238槽、所有端点及评分均已独立检查。所有 §5.1 锚点成立，无未知数值冲突。原始立场仍为历史不合格。
2. 预注册 M01–M48、P01–P06、H01–H20全部逐项有证据并符合预期，无漏检、额外未解释告警、空变异、跳过或替代成功。六个失能替身全部被相应原因拒绝，三个单点失能全部被检出，J01–J11、K01–K03全部有效。任何必做项目缺失即失败。pytest 无 skip、xfail、xpass，不能只对测试数设门。
3. 双次无缓存基线相同。最终判卷只读，报告和实际计算一致。新工程唯一正向状态 READY_FOR_INDEPENDENT_REVIEW。禁止把“等待复审”写成研究通过。对未通过情况写实际 HOLD_*、阻塞范围和可核证据；可提交隔离的部分交付并明确 PARTIAL，不得发 COMPLETE。

最终文件封口后不再改。J/delivery/ 下 inventory.tsv 列 J 内所有应交源码、规范、测试和 evidence，不含 delivery 自身。manifest.sha256 覆盖上述成员和 inventory。MIXVAL_CPU_Audit_01.zip 含清单列出的成员及 manifest 本身，旁置 ZIP.sha256。最终 verify-package 核 CRC、成员集合与路径安全、每项字节、报告及状态一致，结果写 W 回执。禁止循环锁。单文件接近 GitHub 限制先按确定行数分片、去重，不得删证据。若压缩包超过90 MiB，按字节顺序分为每片64 MiB 并给出每片和全包 SHA、恢复命令，重组验包。敏感数据和 W 下大文件不进入提交。

用户已授权本工程完成后推 GitHub。只 stage J 内已核文件，提交证据并核 BASE..HEAD 仅 J 新增、CODE 未变。推前再 fetch，远端漂移则 HOLD_REMOTE。以已验证的 GitHub 远端快进 push HEAD:refs/heads/h-explore-s-assumed-v1，不推 Gitee。推后再次 fetch 核提交、远端每项 blob/模式/大小/实际 SHA256 和历史树。回执只留 W，不能为写回自己提交号再改已封口证据。推送无权限或无法核远端时报告本地提交与阻塞，不得声称已推送。

回传分支、BASE/AUDIT_CODE/交付 SHA、所有尝试及修正、四项状态、真实复算表、旧错误的 expected/observed、完整测试计数、动态 nonce、M17/M32/M35/M43/M48/P03/P05 的实际差分链接、三项规则失能、六个替身、独立判卷、ZIP 与 GitHub 核验链接、未决事项及复现命令。通过才报 MIXVAL_CPU_AUDIT_READY_WAIT_INDEPENDENT_REVIEW。到此暂停。任何情况下均不得启动后续研究或 GPU。
