export const meta = {
  name: 'instruction-implement',
  description: '新增或补齐玩家指令：每个指令一个设计代理调研同类指令出方案，一个代理统一分配编号并协调整批方案，单一实施代理改共用文件并补齐纸娃娃地文的 spec 块（文本默认全部用纸娃娃地文，调用方写明 regular_talk 时才另派代理写常规地文），再构建、无头冒烟测试与三视角复审，复审意见经两位核实代理对抗核实后修正，循环到没有新问题',
  whenToUse: '批量实现 erArk 的新指令（行为、指令配置、常量、处理函数、结算、前提、纸娃娃地文的 spec 块、ArkEditor 同步）。args: {instructions: [{name, en_name, behavior_exists?: true, analog?: [参考指令id], notes?, regular_talk?: true}], regular_talk?: true, mode?: "shared" | "h" | "non_h"（缺省 shared：H 版与非 H 版两条指令共用一个行为）, max_fix_rounds?: 数字（缺省 2）, model?, effort?}；en_name 是行为的英文名（纸娃娃地文等以它为键，实施时不许改）；behavior_exists 表示行为已存在、只补指令与配套；文本默认全部用纸娃娃地文（行为没有常规地文时游戏直接用纸娃娃地文），本工作流只在 tools/AI/纸娃娃指令地文/spec.json 补齐各行为的块，文本由 paperdoll-instruct-text 另写；某个指令写 regular_talk: true（或整批写在顶层）才写 data/talk 下的一段 / 二段行为地文；流程依据 .github/skills/add-new-instruction/SKILL.md；不提交、不改 update.log、不跑 buildpo/buildmo',
  phases: [
    { title: 'Design', detail: '每个指令一个设计代理：读新增指令的 skill 与同类指令的全部配套，出结构化方案（行为、指令行、结算、前提、地文要点、风险），不分配编号、不改文件' },
    { title: 'Plan', detail: '一个代理统一分配全部编号（行为、指令、状态、效果、前提），协调整批方案（同一族指令的结算与前提要一致），输出最终实施方案' },
    { title: 'Implement', detail: '一个实施代理按方案改全部共用文件（CSV、常量、处理函数、结算、前提、ArkEditor）并补齐纸娃娃地文的 spec 块；调用方要求常规地文的行为另由一个地文代理写 data/talk' },
    { title: 'Verify', detail: '构建与测试代理跑 buildconfig、无头冒烟测试（H 与非 H 两种状态下的可见性与结算）、相关回归与 ruff；同时三个复审代理分别从数据、逻辑、文本三个视角只读复审' },
    { title: 'Confirm', detail: '每条复审意见两个核实代理独立尝试驳倒，至少一位确认才算成立' },
    { title: 'Fix', detail: '一个修正代理改掉成立的意见与测试失败，再回到 Verify，直到没有新问题或达到轮数上限' },
  ],
}

// ==== 参数 ====
const INSTRUCTIONS = (args && args.instructions) || []
const MODE = (args && args.mode) || 'shared'
const MAX_FIX_ROUNDS = (args && Number.isInteger(args.max_fix_rounds) && args.max_fix_rounds) || 2
const MODEL = args && args.model
const EFFORT = args && args.effort
// 每一步的模型与思考档位：用户指定时才传，否则沿用会话默认；effort 可以是一个档位，也可以按步骤分别给 {design, plan, implement, talk, verify, review, confirm, fix}
const stageOpts = (stage) => {
  const opts = {}
  if (MODEL) opts.model = MODEL
  const effort = EFFORT && typeof EFFORT === 'object' ? EFFORT[stage] : EFFORT
  if (effort) opts.effort = effort
  return opts
}
if (!INSTRUCTIONS.length) throw new Error('args.instructions 为空：需要 [{name, en_name}]')
for (const item of INSTRUCTIONS) {
  if (!item.name || !item.en_name) throw new Error(`指令缺 name 或 en_name：${JSON.stringify(item)}`)
}
if (!['shared', 'h', 'non_h'].includes(MODE)) throw new Error(`mode 只能是 shared、h、non_h，收到 ${MODE}`)
// 文本默认全部用纸娃娃地文：调用方对某个指令（或在顶层对整批）写明 regular_talk: true，才写 data/talk 下的常规地文
const REGULAR_TALK_ALL = !!(args && args.regular_talk === true)
const wantsRegularTalk = (enName) => REGULAR_TALK_ALL || INSTRUCTIONS.some(item => item.en_name === enName && item.regular_talk === true)
const ANY_REGULAR_TALK = INSTRUCTIONS.some(item => wantsRegularTalk(item.en_name))
const PAPERDOLL_DIR = 'tools/AI/纸娃娃指令地文'

const PY = '.conda\\python.exe'
const SKILL = '.github/skills/add-new-instruction/SKILL.md'
const WORKFLOW_DOC = '.github/prompts/数据处理工作流/新增指令工作流.md'
const MODE_NOTE = {
  shared: `模式 shared：每个动作一个行为，拆成两条指令共用这个行为——非 H 版（instruct_type OBSCENITY 等日常/猥亵类，h_mode_show_type=1）与 H 版（instruct_type SEX，h_mode_show_type=2，前提含 TARGET_IS_H）。先例：hang_condom_decoration_daily（非 H）与 hang_condom_decoration（H）、remote_toy_off 与 remote_toy_off_in_h 都共用一个行为。已有的那条指令保留原 instruct_id 不改，只补另一条（新指令 id 沿用先例的后缀写法，非 H 版加 _daily、H 版加 _in_h，择一与同族一致）。同一个行为的结算、地文在 H 内外都会跑，方案必须保证两种场合都说得通`,
  h: '模式 h：只做 H 中的指令（instruct_type SEX，h_mode_show_type=2，前提含 TARGET_IS_H）',
  non_h: '模式 non_h：只做非 H 的指令（h_mode_show_type=1）',
}[MODE]
// 意识与监禁门槛：全部新指令一律放宽，不自行收紧；部位类指令另有前提模板（用户 2026-11-30 定，详见 SKILL 第六步第 5 条）
const PREMISE_GATE_RULE = '意识与监禁门槛（全部新指令，不限部位类）一律照 ${SKILL} 第六步第 5 条放宽：不加 T_NORMAL_5_6、T_UNCONSCIOUS_FLAG_0、T_IMPRISONMENT_0 这类挡掉交互对象无意识或监禁状态的前提（睡奸、醉酒、时停、平然、空气、体控、被监禁时都要能用，纸娃娃地文为这些状态写了差分）；要合意门槛时只用 T_NORMAL_56_OR_UNCONSCIOUS_FLAG，或照同族更宽的写法；无意识时的判定与结算照同族现有的处理；觉得某种状态下根本做不到、必须挡时，不要自己加，写进 risks 交给用户；现有指令里已有的这类前提是用户定下的，不要顺手改。部位类指令（摸、抚弄、把玩她身体某一处的指令及其 H 版，如摸头、摸脸、摸手、摸腿、摸脚）另照同一条里的模板：非 H 版 HAVE_TARGET，H 版 HAVE_TARGET|T_NPC_NOT_ACTIVE_H|TARGET_IS_H，只在这一处的动作本身做不到时加部位专属前提（如摸脚加 TARGET_NOT_WEAR_SHOES）。'.replace('${SKILL}', SKILL)
const COMMON_RULES = `通用约束：
- 实施依据 ${SKILL}（逐步照做，含选号核对的「两处 Behavior_Data.csv 都要空闲」、Behavior_Effect.csv 必须有行、常量四处手工维护、ArkEditor 的 csv 同步）；原理见 ${WORKFLOW_DOC}
- 仓库 CLAUDE.md 的代码指南照常适用：中文注释、每个函数中文文档字符串、优先复用现有前提/结算/函数，不另写一份作用相同的
- 行为英文名（en_name）由调用方给定，纸娃娃地文等以它为键，不许改名
- Python 解释器用 ${PY}（裸 python 不能用）；中文或带转义的临时脚本用 Write 工具写到临时目录再运行，不要用 bash heredoc（会吞反斜杠、中文可能乱码）
- 不 git commit、不改 update.log、不跑 buildpo.py / buildmo.py；buildconfig 会整份重写 data/po/zh_CN 下的 PO，这是正常的，不要还原也不要手改
- 术语：某个角色专属的文本叫口上，全角色通用的文本叫地文（data/talk 里 adv_id 为 0 的行是地文）
- 文本：新指令的文本默认全部用纸娃娃地文（data/talk_common 下按行为 en_name 生成，由 ${PAPERDOLL_DIR} 的流程另写，规则见其中的 写作指南.md）。行为没有常规地文时，游戏结算会直接用纸娃娃地文（一段、二段行为都一样），所以默认不写、不补 data/talk 下的一段行为地文与二段行为地文，只有调用方对某个指令写明 regular_talk 时才写；已有的常规地文不删不改。这一条优先于 ${SKILL} 第七步`

// ==== Schema ====
const INSTRUCT_ROW = {
  type: 'object',
  properties: {
    mode: { type: 'string', description: 'non_h 或 h' },
    exists: { type: 'boolean', description: '这条指令是否已存在（已存在的只列出、不改，除非 changes 里写明要改什么）' },
    cid: { type: 'string', description: 'InstructConfig 的 cid；设计阶段填「待分配」，Plan 阶段填数字' },
    instruct_id: { type: 'string' },
    name: { type: 'string', description: '显示名称' },
    instruct_type: { type: 'string' },
    instruct_sub_type: { type: 'string' },
    h_mode_show_type: { type: 'integer' },
    tired_type: { type: 'integer' },
    premise_set: { type: 'string', description: '| 分隔的大写前提常量名' },
    behavior_id: { type: 'string', description: '大写行为常量名' },
    web_category: { type: 'integer' },
    panel_id: { type: 'string' },
    web_major_type: { type: 'string' },
    web_minor_type: { type: 'string' },
    body_parts: { type: 'string' },
    judge: { type: 'string', description: '处理函数里的实行值判定档位（如「初级骚扰」），不判定时为空串' },
    changes: { type: 'string', description: '已存在的指令要改哪里与理由；不改时为空串' },
  },
  required: ['mode', 'exists', 'cid', 'instruct_id', 'name', 'instruct_type', 'instruct_sub_type', 'h_mode_show_type', 'tired_type', 'premise_set', 'behavior_id', 'web_category', 'panel_id', 'web_major_type', 'web_minor_type', 'body_parts', 'judge', 'changes'],
}
const DESIGN_SCHEMA = {
  type: 'object',
  properties: {
    name: { type: 'string' },
    en_name: { type: 'string' },
    behavior: {
      type: 'object',
      properties: {
        exists: { type: 'boolean' },
        cid: { type: 'string', description: '已存在时填现有 cid；新建时设计阶段填「待分配」' },
        name: { type: 'string' },
        duration: { type: 'integer' },
        trigger: { type: 'string' },
        tag: { type: 'string' },
        introduce: { type: 'string', description: 'Behavior_Introduce.csv 的介绍文字' },
        status_const: { type: 'string', description: 'CharacterStatus.py 的 STATUS_ 常量名' },
      },
      required: ['exists', 'cid', 'name', 'duration', 'trigger', 'tag', 'introduce', 'status_const'],
    },
    effects: { type: 'string', description: 'Behavior_Effect.csv 的效果列（如「21 - 11 - 12」），已存在且不改时照抄现值' },
    effects_rationale: { type: 'string', description: '每个效果 id 的含义、为什么选、在 H 与非 H 下是否都合适；不合适的怎么处理' },
    instructs: { type: 'array', items: INSTRUCT_ROW },
    new_premises: {
      type: 'array',
      items: {
        type: 'object',
        properties: { const_name: { type: 'string' }, cid: { type: 'string' }, doc: { type: 'string' }, module: { type: 'string' }, logic: { type: 'string' } },
        required: ['const_name', 'cid', 'doc', 'module', 'logic'],
      },
      description: '确实没有现成前提可用时才新增；优先现成前提与参数化 CVP token',
    },
    new_effects: {
      type: 'array',
      items: {
        type: 'object',
        properties: { const_name: { type: 'string' }, segment: { type: 'string' }, doc: { type: 'string' }, file: { type: 'string' }, logic: { type: 'string' } },
        required: ['const_name', 'segment', 'doc', 'file', 'logic'],
      },
      description: '确实需要专属结算时才新增；效果 id 留给 Plan 阶段分配',
    },
    talk: {
      type: 'object',
      properties: {
        needed: { type: 'boolean', description: '是否写或补常规地文（data/talk 下的一段 / 二段行为地文）；调用方没有对这个指令写明 regular_talk 时一律 false' },
        file: { type: 'string', description: 'data/talk 下的文件路径' },
        guidance: { type: 'string', description: '地文写什么：条数、按哪些前提分差分（参照同类指令的写法）、H 内外怎么兼顾' },
      },
      required: ['needed', 'file', 'guidance'],
    },
    paperdoll: {
      type: 'object',
      properties: {
        spec_exists: { type: 'boolean', description: 'tools/AI/纸娃娃指令地文/spec.json 里是否已有以 en_name 为键的块' },
        spec_entry: { type: 'string', description: '已有时填「已有」；没有时给出要加进 make_specs.py 的 TABLE 一行与 FLAGS 一项的完整写法' },
        notes: { type: 'string', description: '写纸娃娃地文时要注意的事：动作要点、H 内外两种场合、要不要部位素质差分、要不要按被摸那一处的服装状态拆' },
      },
      required: ['spec_exists', 'spec_entry', 'notes'],
    },
    other_changes: { type: 'array', items: { type: 'string' }, description: '其他需要改的地方（如 NPC 目标、面板、文档），没有就空数组' },
    risks: { type: 'array', items: { type: 'string' } },
  },
  required: ['name', 'en_name', 'behavior', 'effects', 'effects_rationale', 'instructs', 'new_premises', 'new_effects', 'talk', 'paperdoll', 'other_changes', 'risks'],
}
const PLAN_SCHEMA = {
  type: 'object',
  properties: {
    instructions: { type: 'array', items: DESIGN_SCHEMA },
    allocation_notes: { type: 'string', description: '各编号段的空闲核对结果（行为 cid 两处 Behavior_Data 都空闲、指令 cid 段、状态 id、效果 id、前提 cid）' },
    harmonization: { type: 'array', items: { type: 'string' }, description: '为了整批一致对设计做的改动与理由' },
  },
  required: ['instructions', 'allocation_notes', 'harmonization'],
}
const IMPLEMENT_SCHEMA = {
  type: 'object',
  properties: {
    done: { type: 'boolean' },
    changed_files: { type: 'array', items: { type: 'string' } },
    deviations: { type: 'array', items: { type: 'string' }, description: '与方案不一致之处与理由，没有就空数组' },
    notes: { type: 'string' },
  },
  required: ['done', 'changed_files', 'deviations', 'notes'],
}
const TALK_SCHEMA = {
  type: 'object',
  properties: {
    en_name: { type: 'string' },
    file: { type: 'string' },
    line_count: { type: 'integer' },
    notes: { type: 'string' },
  },
  required: ['en_name', 'file', 'line_count', 'notes'],
}
const TEST_SCHEMA = {
  type: 'object',
  properties: {
    passed: { type: 'boolean' },
    build_ok: { type: 'boolean' },
    checks: { type: 'array', items: { type: 'object', properties: { name: { type: 'string' }, ok: { type: 'boolean' }, detail: { type: 'string' } }, required: ['name', 'ok', 'detail'] } },
    failures: { type: 'array', items: { type: 'string' }, description: '每条失败的现象、复现命令与相关输出摘录' },
    test_script: { type: 'string', description: '冒烟测试脚本的路径（临时目录里）' },
  },
  required: ['passed', 'build_ok', 'checks', 'failures', 'test_script'],
}
const FINDINGS_SCHEMA = {
  type: 'object',
  properties: {
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          file: { type: 'string' },
          location: { type: 'string', description: '行号或条目（如 cid、函数名）' },
          problem: { type: 'string' },
          evidence: { type: 'string', description: '原文摘录或推导，能让别人独立复核' },
          fix: { type: 'string', description: '具体怎么改' },
          severity: { type: 'string', description: 'bug | inconsistency | minor' },
        },
        required: ['file', 'location', 'problem', 'evidence', 'fix', 'severity'],
      },
    },
  },
  required: ['findings'],
}
const VERDICT_SCHEMA = {
  type: 'object',
  properties: {
    real: { type: 'boolean', description: '复核后这个问题确实存在且值得改' },
    reason: { type: 'string' },
    better_fix: { type: 'string', description: '若原修法有问题，给出更好的修法；没有就空串' },
  },
  required: ['real', 'reason', 'better_fix'],
}
const FIX_SCHEMA = {
  type: 'object',
  properties: {
    fixed: { type: 'array', items: { type: 'string' } },
    not_fixed: { type: 'array', items: { type: 'string' }, description: '没改的条目与理由' },
    changed_files: { type: 'array', items: { type: 'string' } },
  },
  required: ['fixed', 'not_fixed', 'changed_files'],
}

// ==== 提示词 ====
const itemLine = (item) => `「${item.name}」（行为英文名 ${item.en_name}${item.behavior_exists ? '，行为已存在' : '，行为待新建'}${item.analog && item.analog.length ? `，参考指令 ${item.analog.join('、')}` : ''}${item.notes ? `；调用方说明：${item.notes}` : ''}${wantsRegularTalk(item.en_name) ? '；调用方要求写常规地文' : '；文本用纸娃娃地文，不写常规地文'}）`
const batchLine = INSTRUCTIONS.map(itemLine).join('\n- ')

function designPrompt(item) {
  return `你是 erArk 的指令设计代理，为指令${itemLine(item)}出实施方案。只读调研、不改任何文件。

本批一起实现的指令（同一族，方案要能彼此一致）：
- ${batchLine}

${MODE_NOTE}

${COMMON_RULES}

要做的事：
1. 读 ${SKILL} 与 ${WORKFLOW_DOC}。
2. 找同类指令作参照（调用方给的参考指令优先，再在 data/csv/InstructConfig.csv、Behavior_Data.csv、Behavior_Effect.csv、Behavior_Introduce.csv 里找同一族的现有指令），把参照指令的全部配套读一遍：InstructConfig 行、行为行、效果列、介绍、常量（Script/Core/constant/Behavior.py、BehaviorStr.py、CharacterStatus.py、Script/System/Instruct_System/Instruct.py）、处理函数（handle_instruct.py）、data/talk 下的地文。行为已存在时，把它现有的全部配套读清楚，只补缺的部分。
3. 结算：逐个弄清参照效果 id 的含义（Script/Core/constant_effect.py 的 docstring 与 Script/Settle/ 下的实现），说明为什么选；模式 shared 时同一行为的结算在 H 内外都会跑，逐个判断每个效果在两种场合是否都合适（例如只适用于日常骚扰的惩罚类效果在 H 中是否会出错或不合理），不合适的给出处理办法（拆效果、加条件、换效果），写进 effects_rationale。
4. 前提：优先现成前提与参数化 CVP token；指令显示前提参照同族指令（非 H 版通常有 HAVE_TARGET 与合意前提，H 版有 T_NPC_NOT_ACTIVE_H、TARGET_IS_H）。${PREMISE_GATE_RULE}查清 tag 列（猥亵 / 性爱|部位|手 等）在代码里被谁读、影响什么，选合适的值。
5. Web 分类、身体部位列（body_parts）参照同族，查 data/csv/BodyPart.csv 或现有取值确认部位名合法。
6. ${wantsRegularTalk(item.en_name)
    ? '常规地文（调用方要求写）：参照同族指令的 data/talk 文件（文件位置、前提差分的写法、条数），说明这个行为需要写什么地文；行为已有地文时，判断它在新增的那种场合（H 或非 H）是否说得通，不通就说明要补哪些带前提的行。纸娃娃地文的准备照下一句同样要做。'
    : '文本：调用方没有要求常规地文，talk.needed 填 false、file 与 guidance 填空串（同族指令的 data/talk 只用来理解动作）。'}纸娃娃地文的准备：读 ${PAPERDOLL_DIR}/写作指南.md（第 1 节、3.5、3.6、5.4）、${PAPERDOLL_DIR}/make_specs.py（开头的字段说明与 TABLE / FLAGS 的写法）、spec.json 里同族指令的块（如 touch_head），查 spec.json 有没有以 en_name 为键的块（运行 ${PY} ${PAPERDOLL_DIR}/gen_paperdoll.py . <en_name> --show-spec，报 KeyError 就是没有）。没有就在 paperdoll.spec_entry 里给出 TABLE 一行与 FLAGS 一项：新指令一律 "tiered_variants": True；H 内外共用的猥亵类加 "non_h": True；主部位是臀、腿、胸、子宫、脚或要写阴茎时考虑 "part_traits": True；摸某一处身体、且这一处有服装格时加 "cloth_split"（取值见 gen_paperdoll.CLOTH_SPLIT）。已有就填「已有」，不改。写纸娃娃地文要注意的事写进 paperdoll.notes。
7. 不分配编号（cid 填「待分配」），由下一步统一分配。

返回结构化方案；risks 里写你不确定、需要实施或复审时特别注意的点。`
}

function planPrompt(designs) {
  return `你是 erArk 的指令实施方案统筹代理。下面是本批每个指令的设计方案（JSON）。你要统一分配编号、协调整批方案，输出最终实施方案。只读，不改任何文件。

${MODE_NOTE}

${COMMON_RULES}

设计方案：
${JSON.stringify(designs, null, 1)}

要做的事：
1. 分配编号并逐个核对空闲（写进 allocation_notes）：
   - 新行为 cid：在 data/csv/Behavior_Data.csv 与 tools/ArkEditor/csv/Behavior_Data.csv 两处都空闲，尽量挨着同族行为
   - 指令 cid：按 InstructConfig.csv 的分段（日常 1001 / 工作 2001 / 娱乐 3001 / 技艺 4001 / 猥亵 5001 / 性爱 6001 等），放在同族指令附近的空闲号
   - CharacterStatus.py 的 STATUS_ 值、Behavior_Introduce.csv 的 cid、新效果 id（constant_effect.py 对应分类段内的空闲号）、新前提 cid，都要查重
   - 同一批里的编号互不冲突
2. 协调：同一族指令的效果列、前提、Web 分类、tag、judge 写法要一致（有差异必须有理由）；instruct_id 与常量名不与现有冲突；Instruct.py 里的定义顺序决定 Web 指令显示顺序，说明插在哪里。
3. 复核每个设计的 effects_rationale：H 与非 H 共用行为时有没有不合适的效果被漏掉；设计之间有矛盾时取更稳妥的一方并记进 harmonization。例外是前提的门槛：${PREMISE_GATE_RULE}不能以「更稳妥」为由收紧任何指令的意识与监禁门槛，设计里有收紧的改回（部位类改回模板）并记进 harmonization，设计代理认为必须挡的列进 risks 交给用户。
4. 纸娃娃：各指令 paperdoll.spec_entry 的写法与同族一致（dir、main、notes 的写法、各开关）；调用方没要求常规地文的指令 talk.needed 必须为 false。
5. 输出与设计同结构的最终方案，所有「待分配」换成真实编号；把常量插入位置、Instruct.py 顺序等实施细节写进各指令的 other_changes。`
}

function implementPrompt(plan) {
  return `你是 erArk 的指令实施代理。按下面的最终方案实现本批全部指令${ANY_REGULAR_TALK ? '（调用方要求的常规地文由别的代理同时在写 data/talk，你不要碰 data/talk）' : '（本批不写常规地文：不要新建或修改 data/talk 下的任何文件，文本全部由纸娃娃地文提供）'}。

${MODE_NOTE}

${COMMON_RULES}

最终方案（JSON）：
${JSON.stringify(plan, null, 1)}

要做的事（逐个指令、逐步照 ${SKILL} 做）：
1. CSV：data/csv/InstructConfig.csv、Behavior_Data.csv、Behavior_Introduce.csv、Behavior_Effect.csv；tools/ArkEditor/csv/Behavior_Data.csv 同步新行为；有新效果同步 tools/ArkEditor/csv/Effect.csv，有新前提同步 tools/ArkEditor/csv/Premise.csv。照抄同文件现有行的格式（列数、分隔、换行风格），插在同族行附近。
2. 常量：Script/Core/constant/Behavior.py、BehaviorStr.py、CharacterStatus.py、Script/System/Instruct_System/Instruct.py，照既有条目位置与 docstring 写法添加。
3. 处理函数：Script/System/Instruct_System/handle_instruct.py 加 @add_instruct 函数（中文 docstring，judge 按方案）。
4. 新前提、新效果（如方案有）：constant_promise.py / constant_effect.py 插到同分类相邻位置，实现写在对应模块，函数带中文文档字符串。
5. 方案 other_changes 里列的其他改动。
6. 纸娃娃地文的准备：方案里 paperdoll.spec_exists 为 false 的行为，把 spec_entry 给的 TABLE 一行与 FLAGS 一项加进 ${PAPERDOLL_DIR}/make_specs.py（放在同族条目旁），再运行 ${PY} ${PAPERDOLL_DIR}/make_specs.py（只补缺的块；绝不加 --force，那会用 TABLE 覆盖全部已有块、丢掉合并过的追加项），然后运行 ${PY} ${PAPERDOLL_DIR}/gen_paperdoll.py . <en_name> --show-spec 确认能打印。已有的块不改；纸娃娃文本本身（src 下的文本源与 data/talk_common 的 CSV）不写，由另一个工作流写。
7. 不要跑 buildconfig（构建由下一步统一跑${ANY_REGULAR_TALK ? '；地文代理还在写 data/talk，半成品会让构建报错' : ''}）；可以用 ${PY} -c 导入改过的 Python 模块确认没有语法错误。
8. 与方案不一致的地方（例如发现编号其实被占用）要改正并写进 deviations。`
}

function talkPrompt(item) {
  const talk = item.talk
  return `你是 erArk 的一段行为地文写作代理，为行为 ${item.en_name}（${item.behavior.name}）写或补地文：${talk.file}。只改这一个文件。

${MODE_NOTE}

${COMMON_RULES}

方案对地文的要求：
${talk.guidance}

要做的事：
1. 先读同族指令的地文文件（同目录的 touch_*.csv 之类）学格式与写法：五列 cid,behavior_id,adv_id,premise,context，表头 5 行照抄同目录文件；adv_id 填 0（地文）；behavior_id 填行为小写英文名 ${item.en_name}；premise 用现成前提小写 cid（& 连接），照同族文件的差分方式；context 用 {Name}（博士）与 {TargetName}（对方）占位符，换行写成 \\n。
2. 文件已存在时只追加缺的行，cid 接着现有最大号往后编，不改已有行。
3. 文本里不能有半角逗号（CSV 分隔符）；前提只用 Script/Core/constant_promise.py 里存在的 cid（逐个 grep 确认）。
4. 模式 shared 时，同一个行为在 H 内外都会显示这些地文：每一行都要在两种场合说得通，或者用前提（如 is_h / not_h 一类，先 grep 确认 cid）把只适用于一种场合的行限定住。
5. 写完自查：逐行确认列数为 5、前提都存在、没有半角逗号。`
}

function testPrompt(plan, round) {
  return `你是 erArk 的构建与测试代理（第 ${round} 轮）。本批指令已按下面的方案实现完毕，你要构建并验证它们真的能用。只在临时目录写测试脚本；发现问题不要改仓库文件，写进 failures。

${MODE_NOTE}

${COMMON_RULES}

最终方案（JSON）：
${JSON.stringify(plan, null, 1)}

要做的事：
1. 运行 ${PY} buildconfig.py（在仓库根目录；超时给足，600000 毫秒），确认成功；失败时把报错摘进 failures。
2. 写一个无头冒烟测试脚本（参考 tools/tests/README.md、tools/tests/headless_base.py 与 skill headless-game-test；用 make_character 造玩家与一个干员同场景），逐个指令核对：
   - 注册：constant.handle_instruct_data 有处理函数、constant.instruct_premise_data（或等价结构）有前提、game_config.config_behavior 有行为、game_config.config_behavior_effect_data 有效果、config_instruct 有指令行
   - 可见性：非 H 状态下非 H 版指令的前提能通过、H 版不通过；H 状态（交互对象进入 H，参考现有测试里怎么设 H 状态）下 H 版能通过、非 H 版不通过（用指令的前提集合逐个求值）
   - 结算：分别在非 H 与 H 状态下对每个行为跑一次结算（参考 tools/tests/core/test_settle_smoke.py 的做法），不抛异常，数值变化合理（打印主要变化）；文本：${ANY_REGULAR_TALK ? '调用方要求常规地文的行为，talk 模块能为它选出文本；其余行为' : '本批'}默认不写常规地文——确认 data/talk 下没有新增这些行为的行，确认 ${PAPERDOLL_DIR}/spec.json 有本批每个行为的块（${PY} ${PAPERDOLL_DIR}/gen_paperdoll.py . <en_name> --show-spec 能打印）；纸娃娃地文还没写，这些行为暂时取不到文本是预期的，不算失败
3. 运行 ${PY} tools/tests/run_all.py core/test_config_integrity core/test_premise_smoke core/test_settle_smoke（超时 600000 毫秒），再运行 ${PY} -m ruff check --config ruff.toml .（未安装 ruff 时如实记录跳过）。
4. 每项检查写进 checks（name、ok、detail）；passed 为全部通过。test_script 填测试脚本路径，后面的轮次会复用。`
}

function reviewPrompt(plan, lens, seenNote) {
  const lensRule = {
    数据: `数据与注册视角：CSV 行的列数与格式、编号唯一且两处 Behavior_Data.csv 同步、Behavior_Effect.csv 有行、Behavior_Introduce.csv 有行、常量四处齐全且命名一致、Instruct.py 位置、ArkEditor csv 同步、InstructConfig 的 Web 分类与 body_parts 取值合法、tag 与同族一致；方案里的编号与实际写入的一致`,
    逻辑: `游戏逻辑视角：H 版与非 H 版指令的显示前提是否只在各自场合出现且与同族一致；意识与监禁门槛是否放宽、部位类指令是否照模板（${PREMISE_GATE_RULE}收紧了就报）；judge 用得对不对；处理函数是否正确；共用行为的结算在 H 与非 H 下是否都合理（逐个效果 id 看实现，找出在 H 中会出错或不合理的，例如骚扰惩罚、拒绝后的处理）；新前提 / 新效果的实现是否正确、是否与现有的重复；NPC 能否也触发这个行为（trigger 列）以及是否合理`,
    文本: `文本视角：新指令的文本默认全部用纸娃娃地文——调用方没要求常规地文的行为，data/talk 下不应有它们的新增或改动（git status / git diff 查）；${PAPERDOLL_DIR}/spec.json 与 make_specs.py 里本批各行为的块是否齐全、两处一致、与指令动作一致（dir、main、extra、literals、notes），开关是否符合 写作指南.md（新指令 tiered_variants；H 内外共用的猥亵类 non_h；部位素质 part_traits；摸某一处身体的服装状态 cloth_split，取值见 gen_paperdoll.CLOTH_SPLIT）；Behavior_Effect.csv 有行（没有行的行为结算时不出任何文本，纸娃娃地文也不出）${ANY_REGULAR_TALK ? '。调用方要求常规地文的行为：data/talk 下的文件格式（五列、表头 5 行、cid 不重复、无半角逗号）、前提 cid 全部存在、behavior_id 正确；文本是否在 H 与非 H 两种场合都说得通（模式 shared），差分是否与同族一致，有没有语病、人称错误（{Name} 博士、{TargetName} 对方），口上与地文的术语是否用对' : ''}`,
  }[lens]
  return `你是 erArk 指令实施的独立复审代理，视角：${lens}。只读，不改任何文件。

${MODE_NOTE}

${COMMON_RULES}

最终方案（JSON）：
${JSON.stringify(plan, null, 1)}

用 git diff 与 git status 看本批改动（工作区里还有与本批无关的未提交改动，只看与本批指令相关的部分），逐项检查：
- ${lensRule}
${seenNote}
只报真问题，每条给出文件、位置、问题、可复核的证据、具体修法、严重度（bug / inconsistency / minor）。没有问题就返回空列表。`
}

function confirmPrompt(finding, index) {
  return `你是 erArk 指令实施的核实代理（第 ${index + 1} 位）。下面是复审代理报的一条问题，你的任务是尝试驳倒它：亲自读相关文件与代码，独立判断它是否真的存在、是否值得改。默认怀疑；证据不足、是误读、或改了反而更糟时判为不成立。只读，不改任何文件。

${MODE_NOTE}

问题（JSON）：
${JSON.stringify(finding, null, 1)}

返回 real（是否成立）、reason（依据）、better_fix（原修法有问题时给出更好的修法，否则空串）。`
}

function fixPrompt(plan, issues, failures) {
  return `你是 erArk 指令实施的修正代理。下面是经核实成立的复审意见与测试失败，逐条改正（只改与本批指令相关的地方）。

${MODE_NOTE}

${COMMON_RULES}

最终方案（JSON，供对照）：
${JSON.stringify(plan, null, 1)}

成立的复审意见（JSON，better_fix 非空时按它改）：
${JSON.stringify(issues, null, 1)}

测试失败：
${failures.length ? failures.map(f => `- ${f}`).join('\n') : '（无）'}

改完后跑 ${PY} buildconfig.py 确认构建通过（超时 600000 毫秒）。改不了或判断不该改的写进 not_fixed 并说明理由。`
}

// ==== 流程 ====
phase('Design')
const designs = (await parallel(INSTRUCTIONS.map((item, index) => () =>
  agent(designPrompt(item), { label: `设计:${item.name}`, phase: 'Design', schema: DESIGN_SCHEMA, ...stageOpts('design') })
    .then(result => result ? { ...result, en_name: item.en_name } : null)
))).filter(Boolean)
if (designs.length !== INSTRUCTIONS.length) {
  const missing = INSTRUCTIONS.filter(item => !designs.some(d => d.en_name === item.en_name)).map(item => item.name)
  throw new Error(`设计代理没有交卷：${missing.join('、')}`)
}
log(`设计完成 ${designs.length} 个`)

// 统一分配编号需要整批设计（编号互不冲突、同族一致），这里是必要的汇合点
phase('Plan')
const plan = await agent(planPrompt(designs), { label: '统筹:分配编号与协调', phase: 'Plan', schema: PLAN_SCHEMA, ...stageOpts('plan') })
if (!plan) throw new Error('统筹代理没有交卷')
for (const item of INSTRUCTIONS) {
  if (!plan.instructions.some(p => p.en_name === item.en_name)) throw new Error(`最终方案缺少 ${item.en_name}`)
}
log(`编号分配：${plan.instructions.map(p => `${p.en_name}=${p.behavior.cid}`).join('，')}`)

// 共用文件由一个代理改（并行改同一批 CSV 与常量文件会互相覆盖）；调用方要求的常规地文各写各的文件，与它同时进行
phase('Implement')
// 常规地文只写调用方要求的；方案里另外标了 needed 的不派代理，只记一笔
const talkItems = plan.instructions.filter(p => p.talk && p.talk.needed && wantsRegularTalk(p.en_name))
const talkSkipped = plan.instructions.filter(p => p.talk && p.talk.needed && !wantsRegularTalk(p.en_name))
if (talkSkipped.length) log(`方案想写常规地文但调用方没要求，已跳过：${talkSkipped.map(p => p.en_name).join('、')}（文本用纸娃娃地文）`)
const implementResults = await parallel([
  () => agent(implementPrompt(plan), { label: '实施:共用文件', phase: 'Implement', schema: IMPLEMENT_SCHEMA, ...stageOpts('implement') }),
  ...talkItems.map(p => () => agent(talkPrompt(p), { label: `地文:${p.en_name}`, phase: 'Implement', schema: TALK_SCHEMA, ...stageOpts('talk') })),
])
const implementResult = implementResults[0]
if (!implementResult || !implementResult.done) throw new Error(`实施代理没有完成：${implementResult ? implementResult.notes : '没有交卷'}`)
const talkResults = implementResults.slice(1)
talkResults.forEach((r, i) => { if (!r) log(`地文代理没有交卷：${talkItems[i].en_name}`) })

// ==== 验证与修正循环 ====
const seen = []
const confirmedAll = []
const fixLog = []
let lastTest = null
let round = 0
while (true) {
  round += 1
  phase('Verify')
  const seenNote = seen.length
    ? `下面这些问题前几轮已经处理过（已改或判定不成立），不要重复报：\n${seen.map(s => `- ${s}`).join('\n')}`
    : ''
  const verifyResults = await parallel([
    () => agent(testPrompt(plan, round), { label: `测试:第${round}轮`, phase: 'Verify', schema: TEST_SCHEMA, ...stageOpts('verify') }),
    ...['数据', '逻辑', '文本'].map(lens => () => agent(reviewPrompt(plan, lens, seenNote), { label: `复审:${lens}:第${round}轮`, phase: 'Verify', schema: FINDINGS_SCHEMA, ...stageOpts('review') })),
  ])
  lastTest = verifyResults[0]
  const findings = verifyResults.slice(1).filter(Boolean).flatMap(r => r.findings)
  // 同一轮里不同视角可能报同一处：按文件 + 位置 + 问题去重
  const key = (f) => `${f.file}|${f.location}|${f.problem}`
  const fresh = findings.filter((f, i) => findings.findIndex(g => key(g) === key(f)) === i && !seen.includes(key(f)))
  fresh.forEach(f => seen.push(key(f)))
  log(`第 ${round} 轮：测试${lastTest && lastTest.passed ? '通过' : '未通过'}，复审新问题 ${fresh.length} 条`)

  phase('Confirm')
  const judged = await parallel(fresh.map(f => () =>
    parallel([0, 1].map(i => () => agent(confirmPrompt(f, i), { label: `核实:${f.file.split('/').pop()}:${i + 1}`, phase: 'Confirm', schema: VERDICT_SCHEMA, ...stageOpts('confirm') })))
      .then(votes => {
        const valid = votes.filter(Boolean)
        const yes = valid.filter(v => v.real)
        return { finding: f, real: yes.length >= 1, votes: valid, better_fix: yes.map(v => v.better_fix).filter(Boolean).join('；') }
      })
  ))
  const confirmed = judged.filter(j => j && j.real).map(j => ({ ...j.finding, better_fix: j.better_fix, votes: j.votes.map(v => v.reason) }))
  confirmedAll.push(...confirmed)
  const failures = lastTest && !lastTest.passed ? lastTest.failures : []
  if (!confirmed.length && !failures.length) {
    log(`第 ${round} 轮没有成立的问题，测试通过，结束`)
    break
  }
  if (round > MAX_FIX_ROUNDS) {
    log(`已达修正轮数上限 ${MAX_FIX_ROUNDS}，剩余成立问题 ${confirmed.length} 条、测试失败 ${failures.length} 条留给主代理`)
    fixLog.push({ round, unresolved: confirmed, failures })
    break
  }
  phase('Fix')
  const fixResult = await agent(fixPrompt(plan, confirmed, failures), { label: `修正:第${round}轮`, phase: 'Fix', schema: FIX_SCHEMA, ...stageOpts('fix') })
  fixLog.push({ round, confirmed: confirmed.length, failures: failures.length, result: fixResult })
}

return {
  plan,
  implement: implementResult,
  talk: talkResults,
  last_test: lastTest,
  confirmed_findings: confirmedAll,
  fix_log: fixLog,
  rounds: round,
}
