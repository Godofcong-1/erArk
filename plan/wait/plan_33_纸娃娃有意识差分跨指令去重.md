# Plan 33：纸娃娃有意识差分跨指令去重

- 状态：未实施（工作流与脚本已备好并空跑核验，2026-11-30；用户决定先不跑，需要时照本文档执行）
- 来源：用户需求 → 96 个 H 指令的纸娃娃地文写完 19 种有意识H差分后（update.log v0.68「96个H指令的纸娃娃地文新增了19种有意识H的差分」），不同指令同组同段的句子有约 1% 雷同，用户要求把去重单独记成文档，之后照文档去跑
- 预计改动量：约 80 个指令的有意识差分文本源（`tools/AI/纸娃娃指令地文/src/<行为id>_场合/_露出/_隐奸/_监禁.txt`）共约 855 句，加上这些指令重新生成的 CSV（`data/talk_common/action_*/<dir>/<行为id>_<段>.csv`，约 400 个）与 update.log 一行
- 风险等级：低（只改文本，不动游戏逻辑；每句改写都要过 gen_paperdoll 的全套硬规则）
- 适用代码快照：`master @ d3fe74124`（v0.68，package.json 2026.11.28）＋ 未提交的有意识差分（480 个 CSV、工作流与脚本改动）
- 预计成本：80 个 opus（medium）子代理，估计 2500~4000 万子代理 token、约 1 小时；可能还要一轮补改（见 §4.5）

---

## 1. 目标

1. 96 个 H 指令的纸娃娃地文之间，同组同段、去掉占位符后相似度 ≥ 0.75 的句对清零（`cross_check.py --plan` 报「雷同句对 0」，或只剩两边都是范例的句对）
2. 改写后每个指令仍是 `gen_paperdoll.py --check` 问题 0 处，游戏内核对（`verify_paperdoll.py`）全部通过
3. 用户认可过的范例不改：帽子交的 base（五档、通用、无意识差分）、口交与正常位的有意识差分

## 2. 现状调查

### 2.1 雷同的规模（2026-11-30 实测，跑之前要重新计算）

`cross_check.py --plan` 的结果：雷同句对 1069；需改写 855 句，分到 80 个指令；另有 1 对两边都是范例（口交与正常位之间），按规则不分工。

- 全部出在有意识差分里，base（五档、通用、8 种无意识差分）在之前那轮去重后已是 0
- 有意识差分共 96 × 950 = 91200 句，雷同约 0.9%
- 按文件：场合 254、露出 227、隐奸 206、监禁 168
- 按段：A 226、C2 187、C1 157、B1 154、B2 131
- 按组：爱情旅馆 70 / 浴室 68 / 对方主动H 62 / 双不隐奸 58 / 群交(低露出) 57 / 女隐奸 54 / 常规 54 / 监禁(陌生) 52 / 男隐奸 48 / 双隐奸 46 / 监禁(思慕或恋慕) 44 / 群交(高露出) 41 / 无人室内露出 39 / 无意识人前露出 34 / 人前露出 32 / 监禁(恋人或爱侣) 26 / 监禁(屈从或驯服) 26 / 无人室外露出 24 / 监禁(宠物或奴隶) 20
- 一句可能同时撞上好几个指令的句子：只撞 1 句的 635 条，2 句 157，3 句 39，4 句 20，5 句以上 9（按改前 860 句的分工统计）
- 各指令分到的句数见附录 A

雷同为什么要紧：同池抽取的只有同一个指令内部的文本，跨指令雷同不影响游戏逻辑；但玩家换着用相近的指令（同体位换插入部位、同部位换体位）时，会读到几乎一样的句子。

### 2.2 工具与落点

| 工具 | 作用 | 要点 |
| --- | --- | --- |
| `tools/AI/纸娃娃指令地文/cross_check.py <行为id>` | 列出这个指令与其他全部指令的雷同 | 同组同段、去掉占位符后相似度 ≥ 0.75 算雷同；单个指令约 8 秒 |
| `cross_check.py --plan <输出.json> [--split]` | 全部指令两两比较，按「每对只改一句」分工 | 贪心：相似度从高到低，改「涉及雷同更多」的那一边；范例免改（`is_protected`）；`--split` 清空并重写 `dedup_plan/<行为id>.json` 与 `dedup_plan/_tasks.json` |
| `.claude/workflows/paperdoll-dedup.js` | 每个指令一个子代理改自己分到的句子 | args 就是 `_tasks.json`；effort 缺省 medium；子代理只能改本指令的 6 个文本源 |
| `gen_paperdoll.py . <行为id...> --check` | 全套硬规则校验 | 单个指令约 12 秒；不带 `--check` 时生成 CSV |
| `restore_src.py [行为id...] [--force]` | 从入库的 CSV 反推文本源 | src 被 gitignore，丢了就靠它还原 |
| `verify_paperdoll.py <行为id...>` | 在真实运行的游戏里把五档、无意识与 19 种有意识状态逐个设好，核对抽到的组与权重 | 96 个指令合计 54912 项 |

分工文件（`dedup_plan/<行为id>.json`）每条的字段：`group`（组）、`segment`（段）、`file`（所在文本源文件名）、`line`（原句）、`others`（雷同的其他指令句：`behavior`、`line`、`ratio`）。

### 2.3 为去重做的准备（2026-11-30 已完成）

原有的 paperdoll-dedup 工作流是给 base 去重写的，这次改了：

- **可改文件**：放开到本指令的 6 个文本源，原来只有 `<行为id>.txt` 与 `_无意识.txt`；每条分工标明所在文件
- **写作规则**：补上有意识差分的规则（指南 3.4：每条写出本组方式、监禁以外语气中性、监禁按攻略程度、不写旁人具体动作、不预设捆绑、「主人」限定、常规以外不写「只有两个人」）
- **雷同的口径**：子代理只负责「清单里的句子」与「自己新写的句子又撞上的」；自己没动过的清单外原句是分给对方改的，不用管。`cross_clean` 按这个口径填写
- **临时脚本**：要求文件名带行为id。这一轮写作时，有修订代理的 `fix.py` 被别的代理同名覆盖过
- **思考强度**：effort 缺省 medium（用户要求子代理用 opus 的 medium 或 low 来控制 token）
- **cross_check.py**：免改规则从「帽子交全部」改为按认可过的范例（见 §3.1）；分工条目加 `file` 字段；新增 `--split`
- **空跑核验**：用 node 把 agent 换成桩函数，确认 80 个任务、855 句都接上，提示词渲染正确，汇总逻辑正常。空跑脚本见附录 B

### 2.4 已知陷阱

| 陷阱 | 说明 | 对策 |
| --- | --- | --- |
| 按名字调用工作流会跑旧版本 | 会话内缓存了旧脚本 | 一律用 `scriptPath` 启动，启动后看 journal 首个 label 是不是「去重:<指令名>」 |
| 5 小时额度上限 | 这一轮写作时撞过两次（每批约 4000 万 token） | 中断后用 `resumeFromRunId` 原样续跑（同一份 args），已完成的调用从缓存回放；**续跑前不要重新 `--split`**，那会清掉并改写分工文件，与已完成的代理对不上 |
| gen_paperdoll 的根目录参数 | 第一个参数是仓库根；曾在子目录下传「.」，把 120 个 CSV 写到了别处 | 已加检查：生成模式下根目录里没有 `data/talk_common` 就退出。命令一律在仓库根运行 |
| buildconfig 会重写 PO | 会整份重写 `data/po/zh_CN/LC_MESSAGES/` 下由数据生成的 PO | 构建前备份、构建后还原（以往的纸娃娃地文提交都不含 PO） |
| src 不入库 | `tools/AI/纸娃娃指令地文/src` 被 gitignore | 开跑前先备份 src；丢了用 `restore_src.py` 从 CSV 还原 |
| 安全分类器超时的提示 | 子代理运行时偶尔有「safety classifier was unavailable」的提示 | 用附录 B 的审计脚本查这些代理有没有越权写文件（这一轮查过，都没有） |
| 单个代理报「没清零」 | 所有代理同时改，对方那句可能还没改完 | 不看单个代理，跑完后重新 `--plan` 看全局剩多少 |

## 3. 设计决策

### 3.1 免改范围（用户 2026-11-30 拍板）

| 文本 | 是否免改 | 理由 |
| --- | --- | --- |
| 帽子交 base（五档、通用、无意识差分） | 免改 | 用户认可的 base 范例 |
| 口交、正常位的有意识差分 | 免改 | 试点，用户 2026-11-28 认可，是其余指令有意识差分的范例 |
| 帽子交的有意识差分 | 可改 | 第 1 批批量写的，没有单独认可 |
| 其余一切 | 可改 | — |

两边都是范例的句对（目前 1 对，在口交与正常位之间）谁都不改，`--plan` 会单独报出来。

### 3.2 其余取舍

- **每对只改一边**：改涉及雷同更多的那个指令，好打散重灾区；不两边都改，免得浪费，也免得两边各自改出新的雷同
- **一次工作流跑全部 80 个指令**：远低于单次 1000 代理的上限；并发上限约 16，wall-clock 约等于 5 轮
- **改完重新计算、补改一轮**：并行改写时新句可能撞上别的指令的新句，跑完后重新 `--plan`，剩下的再跑一轮，通常很少

## 4. 执行步骤

下面的命令都在仓库根 `c:\code\era\erArk` 下运行，`S` 是本次会话的临时目录（scratchpad）：

```bash
S="<本次会话的 scratchpad 目录>"
cd c:/code/era/erArk
```

### 4.1 前置检查

1. 确认本轮有意识差分已经提交，否则回滚时没有基线。未提交就先备份：
   ```bash
   git status --short data/talk_common | wc -l      # 已提交时应为 0
   mkdir -p $S/talk_common_bak && cp -r data/talk_common $S/talk_common_bak/
   ```
2. 备份文本源（src 不入库）：
   ```bash
   rm -rf $S/src_bak && cp -r tools/AI/纸娃娃指令地文/src $S/src_bak
   ```
3. 全部 96 个指令全量校验为 0，确认起点干净：
   ```bash
   ALL=$(cut -d, -f2 tools/AI/纸娃娃指令地文/指令列表.txt | tr '\n\r' '  ')
   .conda/python.exe tools/AI/纸娃娃指令地文/gen_paperdoll.py . $ALL --check | tail -1   # 要「问题 0 处」
   ```
   src 缺文件时先 `.conda/python.exe tools/AI/纸娃娃指令地文/restore_src.py` 还原。

### 4.2 生成分工

```bash
.conda/python.exe tools/AI/纸娃娃指令地文/cross_check.py --plan $S/dedup_round1.json --split
```

输出形如「雷同句对 N；需改写 M 句，分到 K 个指令」。数字与 §2.1 不同是正常的：文本在这之后改过的话会有出入。

### 4.3 启动工作流

用 Workflow 工具，`scriptPath` 指向脚本，`args` 填 `tools/AI/纸娃娃指令地文/dedup_plan/_tasks.json` 的全部内容：

```
Workflow({
  scriptPath: "c:\\code\\era\\erArk\\.claude\\workflows\\paperdoll-dedup.js",
  args: <_tasks.json 的内容，形如 {"tasks": [{"behavior": "...", "name": "...", "count": N}, ...]}>
})
```

- 参数要作为 JSON 对象传入，不要传成字符串
- 想用 low：在 args 里加 `"effort": "low"`
- 启动后看 journal（`<会话目录>/subagents/workflows/<runId>/journal.jsonl`），首个 label 应是「去重:<指令名>」
- 跑的时候不要再开别的大工作流，免得更快撞额度

### 4.4 中断后续跑

撞额度或被打断时，等额度恢复，用同一份 args 加 `resumeFromRunId` 续跑：

```
Workflow({ scriptPath: "...paperdoll-dedup.js", resumeFromRunId: "<上次的 runId>", args: <与上次完全相同> })
```

续跑前不要重新 `--split`。子代理改到一半时文件里是半成品，续跑的代理会照清单重新找原句：找不到的按组与段定位，或记进 skipped。

### 4.5 跑完后的收尾

1. **读结果**：返回值里的 `results` 每项有 `check_passed`、`cross_clean`、`rewritten`、`skipped`、`notes`，`check_failed` 列出校验没过的指令。返回值有中断提示或「代理未交卷」时，先读 journal。逐条看 `skipped` 和 `notes`。
2. **全量校验**：96 个指令要为 0（命令同 §4.1 第 3 步）。不为 0 的指令由主代理手改，或对它单独再跑一次工作流（args 只放这个指令）。
3. **重新计算全局雷同**：
   ```bash
   .conda/python.exe tools/AI/纸娃娃指令地文/cross_check.py --plan $S/dedup_round2.json --split
   ```
   - 只剩「两边都是范例」的句对：完成
   - 还有剩余：用新的 `_tasks.json` 跑第二轮（§4.3），再回到本步。连续两轮都降不下去的，列给用户决定，要么接受，要么由主代理手改
4. **生成 CSV**：只需要改动过的指令，但全部重生成也无害，内容没变的 CSV 不会出现在 git diff 里：
   ```bash
   .conda/python.exe tools/AI/纸娃娃指令地文/gen_paperdoll.py . $ALL
   git status --short data/talk_common | wc -l
   ```
5. **往返核对**：先备份 src，再从 CSV 还原，比对两边去掉空行与 CRLF 后的内容：
   ```bash
   rm -rf $S/src_rt && cp -r tools/AI/纸娃娃指令地文/src $S/src_rt
   .conda/python.exe tools/AI/纸娃娃指令地文/restore_src.py $ALL --force | tail -1    # 要「失败 0 个」
   .conda/python.exe -c "
   import os,sys
   a=sys.argv[1]; b=r'tools/AI/纸娃娃指令地文/src'
   norm=lambda p:[l for l in open(p,encoding='utf-8').read().replace('\r\n','\n').split('\n') if l.strip()]
   print('内容不一致', [n for n in sorted(os.listdir(a)) if os.path.exists(os.path.join(b,n)) and norm(os.path.join(a,n))!=norm(os.path.join(b,n))])
   " $S/src_rt
   ```
6. **构建**：构建前备份 PO，构建后还原：
   ```bash
   mkdir -p $S/po_bak && cp data/po/zh_CN/LC_MESSAGES/*.po $S/po_bak/ && cp Script/Config/config_def.py $S/po_bak/
   .conda/python.exe buildconfig.py > $S/buildconfig.log 2>&1; echo exit $?
   cp $S/po_bak/*.po data/po/zh_CN/LC_MESSAGES/
   cmp -s $S/po_bak/config_def.py Script/Config/config_def.py && echo "config_def 未变"
   ```
7. **游戏内核对**：
   ```bash
   .conda/python.exe tools/AI/纸娃娃指令地文/verify_paperdoll.py $ALL > $S/verify.log 2>&1; grep "PASS=" $S/verify.log   # 要 FAIL=0
   ```
8. **回归测试**：
   ```bash
   .conda/python.exe tools/tests/run_all.py | tail -1   # 要「失败 0」
   ```
9. **语义抽查**：随机抽每个指令改写过的几句，对照 `dedup_plan` 里的原句，确认动作、体位、本组方式都对。例如浴室组不写只属淋浴或浴池的东西，监禁组语气对档。
10. **update.log**：按 `.github/skills/update-changelog/SKILL.md` 的体例，在当前版本块的「调整」段末尾加一条，例如：
    `调整：H指令纸娃娃地文的有意识H差分改写了与其他指令几乎相同的约850句，相近的指令之间不再读到重复的句子`
    句数按实际填写。
11. **汇报并归档**：向用户汇报结果。补齐 §10 执行记录后，把本文件移入 `plan/done/`。**提交由用户决定。**

## 5. 构建与缓存

- 必须跑：`gen_paperdoll.py`（生成 CSV）→ `buildconfig.py`（把 CSV 编进 `data/Talk_Common.json`；`auto_build_config` 在 Talk_Common.json 已存在时会跳过口上数据，所以要全量重建）
- 不用跑：`buildpo.py`、`buildmo.py`（不涉及翻译）、`init_data.py`
- PO：构建前备份、构建后还原（§4.5 第 6 步）

## 6. 验证清单

- [ ] 96 个指令 `gen_paperdoll.py --check` 问题 0 处
- [ ] `cross_check.py --plan` 雷同句对为 0，或只剩两边都是范例的句对
- [ ] 往返核对：`restore_src.py --force` 失败 0 个，内容不一致为空
- [ ] `buildconfig.py` 正常结束；PO 已还原；`config_def.py` 未变
- [ ] `verify_paperdoll.py` 96 个指令 FAIL=0（参考值：54912 项）
- [ ] `tools/tests/run_all.py` 失败 0（参考值：37 个文件、2806 条断言）
- [ ] 范例没被改：帽子交 base、口交与正常位的有意识差分，与开跑前的 `$S/src_bak` 比对一致
- [ ] 抽查改写句的语义（§4.5 第 9 步）
- [ ] update.log 已登记

范例比对：
```bash
for f in hat_job.txt hat_job_无意识.txt blowjob_场合.txt blowjob_露出.txt blowjob_隐奸.txt blowjob_监禁.txt normal_sex_场合.txt normal_sex_露出.txt normal_sex_隐奸.txt normal_sex_监禁.txt; do cmp -s $S/src_bak/$f tools/AI/纸娃娃指令地文/src/$f || echo "范例被改 $f"; done
```

## 7. 风险与回滚

| 风险 | 说明 | 对策 |
| --- | --- | --- |
| 改写句语义变差 | 子代理为躲雷同把句子改得生硬，或丢了本组方式 | 提示词要求按本指令重新构思并守 3.4；收尾时抽查 |
| 新句又撞上别的指令 | 80 个代理同时改 | 跑完重新 `--plan`，补改一轮 |
| 子代理越权写文件 | 提示词只许改本指令的 6 个文本源 | 看 git diff 有没有意外文件；有安全分类器超时提示的代理，用附录 B 的审计脚本查 |
| 额度中断 | 中途撞 5 小时上限 | §4.4 续跑 |

回滚：
- **文本源**：`rm -rf tools/AI/纸娃娃指令地文/src && cp -r $S/src_bak tools/AI/纸娃娃指令地文/src`
- **CSV**：有意识差分已提交时用 `git checkout -- data/talk_common`；未提交时从 `$S/talk_common_bak` 拷回
- 回滚后重跑 `buildconfig.py`（照样备份、还原 PO），让 `data/Talk_Common.json` 回到改前

## 8. 改动文件清单（预计）

| 文件 | 类型 | 改动 |
| --- | --- | --- |
| `tools/AI/纸娃娃指令地文/src/<行为id>_场合/_露出/_隐奸/_监禁.txt` | 修改（不入库） | 约 80 个指令共约 855 句改写 |
| `data/talk_common/action_{A,B1,B2,C1,C2}/<dir>/<行为id>_<段>.csv` | 重新生成 | 改到的指令、改到的段 |
| `update.log` | 修改 | 「调整」段一行 |
| `plan/wait/plan_33_…md` → `plan/done/` | 移动 | 补执行记录后归档 |

**未改动**：游戏代码、`spec.json`、`gen_paperdoll.py` 的规则、写作指南、PO/MO、base 文本（已是 0 雷同，且帽子交 base 免改）。

已在 2026-11-30 改好、跑时不用再动：`.claude/workflows/paperdoll-dedup.js`、`tools/AI/纸娃娃指令地文/cross_check.py`。

## 9. 不在本 Plan 范围

- base 文本的跨指令去重：已是 0
- 同一指令内部的雷同：`gen_paperdoll --check` 已经查（同组、同池的五档与通用、有意识差分组之间）
- 调整雷同阈值 0.75，或改成别的比较方法
- 有意识差分的内容扩写或返工（例如评审指出、但未达到雷同阈值的「同骨架换环境词」）

## 10. 执行记录

（实施时填写：每轮的 runId、分工数、实际改写数、skipped 与 notes 摘要、收尾各步的结果与断言计数、用量与耗时。）

---

## 附录 A：各指令分到的句数（2026-11-30 快照，跑之前重新计算）

对面座位肛交（face_seat_anal_sex）31、背面卧位肛交（back_lay_anal_sex）29、眼镜交（glasses_job）27、后背位子宫口姦（back_cervix_sex）26、胸衣交（corset_job）25、背面骑乘位尿道姦（back_riding_urethral_sex）24、对面骑乘位子宫姦（riding_womb_sex）24、袜子交（socks_job）24、对面卧位（face_lay_sex）23、对面座位子宫口姦（face_seat_cervix_sex）21、对面座位子宫姦（face_seat_womb_sex）21、对面立位尿道姦（face_stand_urethral_sex）21、对面立位子宫姦（face_stand_womb_sex）21、后背位肛交（back_anal_sex）18、背面卧位子宫口姦（back_lay_cervix_sex）18、后背位子宫姦（back_womb_sex）18、对面骑乘位肛交（riding_anal_sex）18、背面立位尿道姦（back_stand_urethral_sex）17、对面抱位子宫姦（face_hug_womb_sex）17、背面抱位子宫口姦（back_hug_cervix_sex）16、背面抱位尿道姦（back_hug_urethral_sex）16、背面座位尿道姦（back_seat_urethral_sex）16、背面骑乘位子宫口姦（back_riding_cervix_sex）15、背面骑乘位子宫姦（back_riding_womb_sex）15、对面座位（face_seat_sex）15、帽子交（hat_job）15、腿交（legjob）14、对面骑乘位子宫口姦（riding_cervix_sex）14、上衣交（top_job）14、背面立位子宫姦（back_stand_womb_sex）13、裤子交（trousers_job）13、对面卧位子宫姦（face_lay_womb_sex）12、背面座位子宫口姦（back_seat_cervix_sex）11、对面立位子宫口姦（face_stand_cervix_sex）11、背面骑乘位（back_riding_sex）10、正常位肛交（normal_anal_sex）10、裙子交（skirt_job）10、背面骑乘位肛交（back_riding_anal_sex）9、对面立位（face_stand_sex）9、背面抱位肛交（back_hug_anal_sex）8、背面卧位（back_lay_sex）8、背面立位肛交（back_stand_anal_sex）8、足交（footjob）8、鞋子交（shoes_job）8、背面座位子宫姦（back_seat_womb_sex）7、对面卧位尿道姦（face_lay_urethral_sex）7、口罩交（mouth_ornament_job）7、背面卧位尿道姦（back_lay_urethral_sex）6、背面立位子宫口姦（back_stand_cervix_sex）6、后背位尿道姦（back_urethral_sex）6、对面抱位肛交（face_hug_anal_sex）6、脖饰交（neck_ornament_job）6、对面骑乘位尿道姦（riding_urethral_sex）6、隔着刺激阴道（stimulate_vagina）6、对面抱位尿道姦（face_hug_urethral_sex）5、对面骑乘位（riding_sex）5、内裤交（underwear_job）5、武器交（weapons_job）5、背面抱位子宫姦（back_hug_womb_sex）4、背面座位（back_seat_sex）4、对面立位肛交（face_stand_anal_sex）4、正常位子宫姦（normal_womb_sex）4、玩弄子宫口（womb_os_caress）4、对面卧位子宫口姦（face_lay_cervix_sex）3、阴茎蹭脸（face_rub）3、手交（handjob）3、乳交口交（tits_blowjob）3、背面座位肛交（back_seat_anal_sex）2、背面立位（back_stand_sex）2、耳饰交（ear_ornament_job）2、对面卧位肛交（face_lay_anal_sex）2、正常位子宫口姦（normal_cervix_sex）2、乳交（paizuri）2、腋交（axillajob）1、阴茎蹭耳朵（ears_rub）1、对面座位尿道姦（face_seat_urethral_sex）1、发交（hairjob）1、手交口交（hand_blowjob）1、阴茎蹭角（horn_rub）1、尾交（tailjob）1

## 附录 B：辅助脚本

这两个脚本原先在 2026-11-30 那次会话的临时目录里，临时目录会被清掉，所以全文抄在这里，用时存成文件再跑。

### B.1 空跑工作流（不花 token）

改了 `paperdoll-dedup.js` 之后，先空跑一次确认能解析、参数接得上、提示词对。把 agent 换成桩函数，打印第一个任务的提示词与汇总结果：

```js
// 用法：node dryrun_dedup.mjs <工作流脚本> <_tasks.json>
import fs from 'node:fs'

const [scriptPath, tasksPath] = process.argv.slice(2)
const tasks = JSON.parse(fs.readFileSync(tasksPath, 'utf-8'))
let printed = false
globalThis.args = { tasks: tasks.tasks }
globalThis.log = m => console.log('[log]', m)
globalThis.phase = t => console.log('[phase]', t)
globalThis.parallel = async thunks => Promise.all(thunks.map(t => t()))
globalThis.agent = async (prompt, opts) => {
  if (!printed) {
    printed = true
    console.log('[agent opts]', JSON.stringify({ ...opts, schema: Object.keys(opts.schema.properties) }))
    console.log('----- 提示词 -----\n' + prompt + '\n------------------')
  }
  return { behavior: 'x', check_passed: true, cross_clean: true, rewritten: 1, skipped: [], notes: '无' }
}
const source = fs.readFileSync(scriptPath, 'utf-8').replace(/^export const meta/m, 'const meta')
const run = new Function(`return (async () => {\n${source}\n})()`)
const result = await run()
console.log('[return] 结果数', result.results.length, 'check_failed', result.check_failed)
```

### B.2 审计子代理有没有越权写文件

结果里出现「safety classifier was unavailable」的提示时使用。逐个读工作流转录目录里的代理记录，列出 Edit/Write，以及带重定向、`sed -i`、`cp`、`mv`、`rm` 的 Bash 命令。去重代理本来就会 Edit 自己的文本源，所以要看的是有没有改到别的文件：

```python
# 用法：audit.py <工作流转录目录> <标签前缀，如「去重:」>
import json, os, re, sys
sys.stdout.reconfigure(encoding="utf-8")
folder, prefix = sys.argv[1], sys.argv[2]
RISKY = re.compile(r"sed\s+-i|>\s*[^&\s]|\bcp\b|\bmv\b|\brm\b|tee\b|open\([^)]*['\"][wa]|write_text|\.write\(")
for name in sorted(os.listdir(folder)):
    if not name.endswith(".meta.json"):
        continue
    label = json.load(open(os.path.join(folder, name), encoding="utf-8")).get("description", "")
    if not label.startswith(prefix):
        continue
    hits = []
    for line in open(os.path.join(folder, name.replace(".meta.json", ".jsonl")), encoding="utf-8"):
        try:
            content = (json.loads(line).get("message") or {}).get("content")
        except (json.JSONDecodeError, AttributeError):
            continue
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            tool, data = block.get("name", ""), block.get("input", {}) or {}
            if tool in ("Edit", "Write", "NotebookEdit", "MultiEdit"):
                hits.append(f"{tool} {data.get('file_path', '')}")
            elif tool == "Bash":
                command = re.sub(r"\d?>&\d|\d?>\s*/dev/null|2>\s*nul", "", data.get("command", ""))
                if RISKY.search(command):
                    hits.append("Bash " + data.get("command", "")[:200])
    if hits:
        print("==", label, *hits, sep="\n   ")
```
