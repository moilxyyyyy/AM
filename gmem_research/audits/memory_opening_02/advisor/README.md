# MEMORY_OPENING_02 复算

[终审](REVIEW.md) · [首封](https://github.com/moilxyyyyy/AM/commit/63b28108adb80d5b20e4b8c6d5c5515bede963b6)。已按固定提交核父链与增量范围，首封前未聚合。以下仅复现封存后结果，需完整审计提交中的继承输入。Python 3.12.16、NumPy 2.3.5，CPU。所有输出另写临时目录。

| 文件 | SHA-256 |
|---|---|
| continuation/TASK.md | 0d2208eb5ef9b66e864c984ec693938fcc70eefd0271483d2c1c7fb9637a4467 |
| MANIFEST.sha256 | aaea99894bc3963917099e681b92ea0154fa3a7ece706b624a28788f168ca11c |
| pilot.lock | 5a66ddc004c9058d54299d8348c317e502cafb03d9d9b3dbdca266920a78fb5b |
| rest.lock | da28c173e241584aabd8ae0695cc90988f1c960626b40a2ce93d261e3d44e89b |
| reading.jsonl | d21497641d25eb889184813b47f996a2fc28110b4e6d4c3bcbde7f18ce2f75b1 |
| labels.jsonl | a5390c5732074f14ee3c5e071413d3c34e27ece7b7ae23e283eb64cf5f5295df |

阅读表可重建，不附加对话副本。原判在独立提交回读后解锁。DRAFT 9、18、27 的 SHA-256 分别为 c96b18ef9459ad18052979c5702229acd48dc1995051ff1e7eb91b17e2ee77ac、aa5c72621c6b890ca6f1c3f815bbc316fe2eb3b0e64509c21b688c8c2c61f71c 及上表原判摘要。审计目录清单不计自身。

```bash
set -euo pipefail
A=gmem_research/audits/memory_opening_02/advisor
D=experiment_artifacts/memory_opening_02
R=8abf9df76989565b57a5e8838ce1207c711eb568
W=$(mktemp -d ./recheck.XXXXXXXX)
(cd "$A" && sha256sum -c SHA256SUMS && sha256sum -c labels.sha256)
(cd "$D" && sha256sum -c MANIFEST.sha256)
python3 -IB continuation/verify.py "$D" "$R" "$R"
python3 -IB "$A/replay.py" --csv > "$W/log"
tail -49 "$W/log" | cmp - "$A/paths.csv"
python3 -IB "$A/stress.py"
python3 -IB continuation/score.py reading "$D" "$R" "$R" "$W/reading.jsonl"
echo "d21497641d25eb889184813b47f996a2fc28110b4e6d4c3bcbde7f18ce2f75b1  $W/reading.jsonl" | sha256sum -c -
python3 -IB - "$W/reading.jsonl" "$A/labels.jsonl" <<'PY'
import sys,json
def keys(p):return [json.loads(z)['binding'] for z in open(p)]
a,b=map(keys,sys.argv[1:])
assert len(a)==27 and a==b==sorted(set(a))
PY
python3 -IB continuation/score.py score "$D" "$R" "$R" "$W/result.json" "$A/labels.jsonl" "$(cut -c1-64 "$A/labels.sha256")"
cmp "$A/result.json" "$W/result.json"
python3 -IB "$A/derive.py" "$W/result.json" "$W"
python3 -IB "$A/trajectory.py" "$W/result.json" "$W/trajectory.csv"
for f in groups.csv moves.csv trajectory.csv; do cmp "$A/$f" "$W/$f"; done
```

paths 的 first_equal_input 是同题两条活跃路径首次相同的输入轮次，回退或未触发行留空。trajectory 的位置 1 从第 41 轮到该位写入止，P1_trace 是历次首选 ID，next_content 为首位以外首次非 EOS 写入轮次，零表示没有。first_eos_write 是最终可见边界的提交轮次。groups 的 units 以点/请求为单位，换算比例除 3。两路共享证据、原判和随机算法，互验统计实现，不能消除判读偏差。
