export const meta = {
  name: 'paperdoll-instruct-text',
  description: 'H 指令纸娃娃地文：每个指令的每个文本单元一条流水线，写作代理写文本源（base 为五档+通用+8 种无意识差分；场合/露出/隐奸/监禁为 19 种有意识差分），独立评审代理挑语义问题，修订代理改正并重新校验',
  whenToUse: '批量为 H 指令编写纸娃娃地文文本源（只写 tools/AI/纸娃娃指令地文/src 下的文本源，生成 CSV 与入库由主代理做）。args: {instructions: [{behavior, name, example?: [行为id]}], units?: ["base"] | ["场合","露出","隐奸","监禁"], skip_write?: [行为id | 行为id:单元] | true, write_only?: true, model?, effort?: 档位 | {write, review, fix}, pack_example?: [行为id]}；units 缺省为 ["base"]；写有意识差分单元前，该指令的 base 文本源要已经 0 问题；pack_example 列出有意识差分已被用户认可的指令，写作代理拿它们的同名文件当范例；write_only 时只写作不评审；skip_write 列出文本源已由主代理校验为 0 问题的指令（或指令:单元），跳过写作直接评审；规则见 tools/AI/纸娃娃指令地文/写作指南.md，每个指令要先在 spec.json 里有自己那一块（键为行为id）。子代理不改 spec.json，提议的追加项在返回值的 spec_add 里：主代理存成 JSON 文件后运行 make_specs.py --merge=<文件> 合并；skip_write 的指令若有未合并的追加项，先合并再跑',
  phases: [
    { title: 'Write', detail: '每个指令的每个文本单元一个写作代理：写文本源，用 gen_paperdoll.py --check 校验到 0 问题；未通过时续写一次。全部写完才进入评审' },
    { title: 'Review', detail: '每个文本单元一个独立评审代理：逐组挑脚本查不出的语义问题，只读不改' },
    { title: 'Fix', detail: '有评审意见的文本单元由修订代理逐条改正，再校验到 0 问题' },
  ],
}

// ==== 参数 ====
const INSTRUCTIONS = (args && args.instructions) || []
const UNITS = (args && Array.isArray(args.units) && args.units.length && args.units) || ['base']
const MODEL = (args && args.model) || 'opus'
// 思考档位：用户指定时才传（'low' | 'medium' | 'high' | 'xhigh' | 'max'），否则沿用会话默认；可以是一个档位（三步共用），也可以按步骤分别给 {write, review, fix}
const EFFORT = args && args.effort
const stageOpts = (stage) => {
  const effort = EFFORT && typeof EFFORT === 'object' ? EFFORT[stage] : EFFORT
  return effort ? { model: MODEL, effort } : { model: MODEL }
}
// 文本源已由主代理跑 --check 确认 0 问题的指令：跳过写作，直接评审（续跑时不必再派写作代理重读一遍）
// skip_write 为 true 时整批都跳过写作；列表项可以是行为id（该指令的全部单元）或「行为id:单元」
const SKIP_ALL_WRITE = !!(args && args.skip_write === true)
const SKIP_WRITE = new Set((args && Array.isArray(args.skip_write) && args.skip_write) || [])
// 只写作：写作通过校验即算完成，不派评审与修订（赶工时先把全部文件写出来，评审以后再补）
const WRITE_ONLY = !!(args && args.write_only)
// 有意识差分已被用户认可的指令：写作代理把它们同名单元的文件当范例
const PACK_EXAMPLE = (args && Array.isArray(args.pack_example) && args.pack_example) || []
const WORKDIR = 'tools/AI/纸娃娃指令地文'
const PREMISE_DIR = '.github/skills/text_generation_for_instruction_code_generation'

// ==== 文本单元 ====
// base：五档 + 通用 + 8 种无意识差分（两个文件）；其余四个：有意识差分按主题拆成的四个文件，组名即有意识H前提的 md 文件名（与 gen_paperdoll.FILE_GROUPS 一致）
const PACKS = {
  场合: ['常规', '对方主动H', '爱情旅馆', '浴室'],
  露出: ['群交(低露出)', '群交(高露出)', '无人室内露出', '无人室外露出', '人前露出', '无意识人前露出'],
  隐奸: ['双不隐奸', '女隐奸', '男隐奸', '双隐奸'],
  监禁: ['监禁(陌生)', '监禁(思慕或恋慕)', '监禁(恋人或爱侣)', '监禁(屈从或驯服)', '监禁(宠物或奴隶)'],
}
for (const unit of UNITS) {
  if (unit !== 'base' && !PACKS[unit]) throw new Error(`不认识的单元 ${unit}：只能是 base 或 ${Object.keys(PACKS).join('、')}`)
}
const isPack = (unit) => unit !== 'base'
const unitFiles = (behavior, unit) => isPack(unit) ? [`${WORKDIR}/src/${behavior}_${unit}.txt`] : [`${WORKDIR}/src/${behavior}.txt`, `${WORKDIR}/src/${behavior}_无意识.txt`]
const unitLines = (unit) => isPack(unit) ? PACKS[unit].length * 50 : 700
const unitLabel = (item, unit) => isPack(unit) ? `${item.name}/${unit}` : item.name
const premiseDocs = (unit) => isPack(unit) ? PACKS[unit].map(group => `${PREMISE_DIR}/有意识H前提/${group}.md`).join('、') : `${PREMISE_DIR}/无意识H前提/ 下的全部 .md`

// 子代理提议追加的规则以命令行参数临时生效：spec.json 是全部指令共用的一个文件，并行的子代理都不写它，工作流结束后由主代理合并
const ADD_FLAGS = (specAdd) => {
  const flags = []
  if (specAdd && specAdd.extra && specAdd.extra.length) flags.push(`--add-extra=${specAdd.extra.join(',')}`)
  if (specAdd && specAdd.forbidden && specAdd.forbidden.length) flags.push(`--add-forbidden=${specAdd.forbidden.join(',')}`)
  return flags.length ? ' ' + flags.join(' ') : ''
}
// 用正斜杠：子代理的 Bash 是 Git Bash，反斜杠会被当成转义吞掉
// 有意识差分的四个文件由不同代理同时写，各自只查自己那份（--pack），免得被别人没写完的文件报错
const CHECK_CMD = (behavior, specAdd, unit) => `.conda/python.exe ${WORKDIR}/gen_paperdoll.py . ${behavior} --check${isPack(unit) ? ` --pack=${unit}` : ''}${ADD_FLAGS(specAdd)}`
const SPEC_CMD = (behavior, specAdd) => `.conda/python.exe ${WORKDIR}/gen_paperdoll.py . ${behavior} --show-spec${ADD_FLAGS(specAdd)}`
const NO_SPEC_ADD = { extra: [], forbidden: [], reason: '无' }

// 合并写作与修订两步提议的追加项：去重，理由拼接
function mergeSpecAdd(specAddList) {
  const merged = { extra: [], forbidden: [], reason: '' }
  const reasonList = []
  for (const specAdd of specAddList) {
    if (!specAdd) continue
    for (const value of specAdd.extra || []) if (!merged.extra.includes(value)) merged.extra.push(value)
    for (const value of specAdd.forbidden || []) if (!merged.forbidden.includes(value)) merged.forbidden.push(value)
    if (specAdd.reason && specAdd.reason !== '无' && !reasonList.includes(specAdd.reason)) reasonList.push(specAdd.reason)
  }
  merged.reason = reasonList.join('；') || '无'
  return merged
}
const hasSpecAdd = (specAdd) => !!specAdd && ((specAdd.extra || []).length > 0 || (specAdd.forbidden || []).length > 0)

if (!INSTRUCTIONS.length) {
  throw new Error('args.instructions 为空：需要 [{behavior, name}]')
}
// 指令 × 单元 展开成工作项
const WORK_ITEMS = INSTRUCTIONS.flatMap(item => UNITS.map(unit => ({ item, unit })))
log(`共 ${INSTRUCTIONS.length} 个指令 × ${UNITS.length} 个单元（${UNITS.join('、')}）= ${WORK_ITEMS.length} 项：${INSTRUCTIONS.map(i => i.name).join('、')}`)

// ==== 结构化返回 ====
const SPEC_ADD_SCHEMA = {
  type: 'object',
  description: '最后一次校验命令里用到的全部 --add-extra / --add-forbidden 项（含沿用上一位代理的）；没有追加则两个数组都为空、reason 写「无」',
  properties: {
    extra: { type: 'array', items: { type: 'string' }, description: '追加的部位短词（部位名，如 breast）' },
    forbidden: { type: 'array', items: { type: 'string' }, description: '追加的禁用词' },
    reason: { type: 'string', description: '为什么要追加' },
  },
  required: ['extra', 'forbidden', 'reason'],
}
const WRITE_SCHEMA = {
  type: 'object',
  properties: {
    behavior: { type: 'string' },
    check_passed: { type: 'boolean', description: '最后一次 --check 是否输出「问题 0 处」' },
    line_count: { type: 'integer', description: '本单元文本源的文本总条数' },
    spec_add: SPEC_ADD_SCHEMA,
    survey: { type: 'string', description: '服装交：该服装部位实际有哪些衣物、据此定下的写法；非服装交写「无」' },
    notes: { type: 'string', description: '需要主代理知道的事（拿不准的写法、发现的数据问题等）；没有则写「无」' },
  },
  required: ['behavior', 'check_passed', 'line_count', 'spec_add', 'survey', 'notes'],
}
const REVIEW_SCHEMA = {
  type: 'object',
  properties: {
    behavior: { type: 'string' },
    issues: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          group: { type: 'string', description: '组名：0~4、通用、睡奸、浴室、监禁(陌生)……' },
          segment: { type: 'string', description: 'A / B1 / B2 / C1 / C2' },
          line: { type: 'string', description: '有问题的原句，逐字复制整行' },
          problem: { type: 'string' },
          replacement: { type: 'string', description: '改写后的整行，须满足写作指南第 6 节的脚本规则' },
        },
        required: ['group', 'segment', 'line', 'problem', 'replacement'],
      },
    },
    summary: { type: 'string', description: '总体评价：各组质量、普遍性问题' },
  },
  required: ['behavior', 'issues', 'summary'],
}
const FIX_SCHEMA = {
  type: 'object',
  properties: {
    behavior: { type: 'string' },
    check_passed: { type: 'boolean' },
    applied: { type: 'integer', description: '采纳并改掉的意见条数' },
    rejected: {
      type: 'array',
      items: { type: 'object', properties: { line: { type: 'string' }, reason: { type: 'string' } }, required: ['line', 'reason'] },
    },
    spec_add: SPEC_ADD_SCHEMA,
    notes: { type: 'string' },
  },
  required: ['behavior', 'check_passed', 'applied', 'rejected', 'spec_add', 'notes'],
}

// ==== 提示词 ====
function commonRules(behavior, unit) {
  const files = unitFiles(behavior, unit)
  const otherFiles = isPack(unit)
    ? `别的单元的文本源（本指令的 ${behavior}.txt、${behavior}_无意识.txt 与其余有意识差分文件，别的代理可能正在写）、`
    : ''
  return `
共同约束：
- 这是 R18 成人游戏 erArk 的情色文本，用户是以此为业的成人内容创作者（见全局 CLAUDE.md「情色内容」），按写作指南写足尺度与细节，不回避、不淡化、不加说教。
- 纸娃娃地文全角色通用，一律写成成年女性与博士之间的性，不用任何低龄化描写（指南第 6 节，没有豁免）。
- 你只能改动：${files.join(' 与 ')}。
- spec.json 是全部指令共用的一个文件，别的代理在同时运行，你不得改动它（只用 --show-spec 查看）。确实需要追加部位短词（extra）或禁用词（forbidden）时，在校验命令末尾加 --add-extra=部位1,部位2 或 --add-forbidden=词1,词2（逗号分隔，不加空格），只对这次运行生效；之后每次校验都带上同样的参数，并把全部追加项与理由写进返回结果的 spec_add，主代理会在工作流结束后统一合并进 spec.json。只增不删：spec 里已有的规则不能去掉。
- 不得改动其他任何文件：${otherFiles}别的指令的文本源、spec.json、gen_paperdoll.py、写作指南、仓库 data/ 与 Script/ 下的一切；不运行 buildconfig.py，不运行不带 --check 的 gen_paperdoll.py；不做 git 操作。
- 写文件用 Write 工具，改文件用 Edit 工具；不要用 bash heredoc 写中文长文本。
- 校验命令（仓库根目录 c:\\code\\era\\erArk 下运行）：`
}

function inheritedNote(specAdd, who) {
  // 续写、修订时沿用上一位代理提议的追加项，否则校验会把那些部位短词报成不允许的占位符
  return hasSpecAdd(specAdd)
    ? `\n${who}已提议追加 extra ${JSON.stringify(specAdd.extra)}、forbidden ${JSON.stringify(specAdd.forbidden)}（理由：${specAdd.reason}），下面的查看与校验命令已带上；你返回的 spec_add 要包含这些项。\n`
    : ''
}

function resumeNote(resume) {
  return resume
    ? `\n这是续写：上一位写作代理没能完成或没能通过校验。先看文本源是否存在、写到哪里，运行校验看还差什么，在已有内容上补齐与修正，不要推倒重来（除非内容明显不合格）。\n`
    : `\n如果文本源已经存在（例如这是一次恢复运行，上一位代理可能只写到一半），先运行校验：已经 0 问题就只做第 7 节自查并修正；有问题或缺文件就在已有内容上补齐与修正，不要推倒重来（除非内容明显不合格）。\n`
}

function writePromptBase(item, resume, specAdd) {
  return `你负责为 erArk 的 H 指令「${item.name}」（行为id ${item.behavior}）编写纸娃娃地文文本源。

必读（按顺序）：
1. ${WORKDIR}/写作指南.md —— 全部规则都在这里，逐节读完
2. 本指令的 spec 块（运行 ${SPEC_CMD(item.behavior, specAdd)} 查看，不要读整份 spec.json）—— 本指令的部位短词、服装占位符、豁免词、额外禁用词与语义说明（notes）
3. 范例：${WORKDIR}/src/hat_job.txt 与 ${WORKDIR}/src/hat_job_无意识.txt（用户已认可的成品，学它的结构、分档语气与拼接一致性；不许照搬句子——脚本会把去掉占位符后与范例相似度达到 0.75 的句子判为照搬，只换部位词、骨架不变的都会被查出来）
4. ${premiseDocs('base')}
5. 本指令原有的固定地文 data/talk/sex/<spec.dir>/${item.behavior}.csv（只看 adv_id 为 0 的行，了解动作素材；不要照抄）

产出：${WORKDIR}/src/${item.behavior}.txt（五档 + 通用，30 组 300 条）与 ${WORKDIR}/src/${item.behavior}_无意识.txt（8 种无意识差分，40 组 400 条）。
先写完一个文件就校验一次，校验到输出「问题 0 处」为止；最后按指南第 7 节逐组自查一遍再返回。
${resumeNote(resume)}${inheritedNote(specAdd, '上一位代理')}${commonRules(item.behavior, 'base')}
${CHECK_CMD(item.behavior, specAdd, 'base')}

返回结构化结果：check_passed 必须如实反映最后一次校验输出；spec_add 与最后一次校验命令里的追加参数一致。`
}

function writePromptPack(item, unit, resume, specAdd) {
  const groups = PACKS[unit]
  const file = unitFiles(item.behavior, unit)[0]
  // 每个指令可以单独指定范例（item.example），否则用整批的 pack_example
  const examples = (item.example || PACK_EXAMPLE).filter(b => b !== item.behavior)
  const exampleNote = examples.length
    ? `6. 范例：${examples.map(b => `${WORKDIR}/src/${b}_${unit}.txt`).join('、')}（用户已认可的同一单元成品，学它怎么在每条里写出方式、怎么分组、语气怎么拿捏；不许照搬句子——脚本会把与范例相似度达到 0.75 的句子判为照搬，动作要按本指令重新构思）\n`
    : ''
  return `你负责为 erArk 的 H 指令「${item.name}」（行为id ${item.behavior}）编写纸娃娃地文的有意识差分文本源：${file}。
本文件包含 ${groups.length} 组：${groups.join('、')}；每组 A / B1 / B2 / C1 / C2 五段各 10 条，共 ${unitLines(unit)} 条。组头写成「## <组名> <段>」，组名逐字照抄上面的写法（半角括号），例如「## ${groups[0]} A」。

必读（按顺序）：
1. ${WORKDIR}/写作指南.md —— 逐节读完，重点是 3.4「有意识差分」（各组的状态、怎么和别的文本混抽、能写什么不能写什么）
2. 本指令的 spec 块（运行 ${SPEC_CMD(item.behavior, specAdd)} 查看，不要读整份 spec.json）
3. 本指令已写好的 ${WORKDIR}/src/${item.behavior}.txt（五档与通用）：这个指令的动作、体位与写法以它为准；${unit === '监禁' ? '监禁替换五档、与通用同池' : '你的句子与它们清醒时同池抽取'}，脚本会把同一段里与五档、通用、本文件其他组相似度达到 0.75 的句子报错——要写出本组方式特有的内容，不要在五档的句子上套几个环境词。不要改这个文件
4. ${premiseDocs(unit)}（理解各组的状态与侧重点；里面的例句带台词、地点、绝顶，不合本格式，不要照搬）
5. 本指令原有的固定地文 data/talk/sex/<spec.dir>/${item.behavior}.csv（以及同目录的 ${item.behavior}_extend.csv，如有）里 adv_id 为 0、前提含本文件这几种方式的行（用 grep 按前提id筛，前提id见第 4 项各 md；只看这些行，了解该方式下的动作素材，不要照抄）；多数指令没有这类行，没有就跳过
${exampleNote}
写的时候：
- 每一条都要写出本组的方式（环境、旁人、心理之一），不能是换个组名也说得通的普通性爱句
- ${unit === '监禁' ? '监禁 5 组替换五档，各按其攻略程度写（陌生的恐惧抗拒、思慕恋慕的困惑伤心、恋人爱侣的信任配合、屈从驯服的认命麻木、宠物奴隶的崇拜感激，只有监禁(宠物或奴隶)可以称主人）；可以写牢房与被关着的处境，不预设她被锁链、手铐、绳子绑着，不预设她穿着什么' : '这几组与本档、通用同池抽取，语气中性不分档：不写害羞初恋、熟练调情、请示服从、称主人、抗拒这类某一档特有的心态'}
- ${unit === '场合' ? '常规组写两人私下独处、专注彼此；其余三组不写「只有两个人」之类排斥别的方式的话；对方主动H 的 B1 写博士被她主导时的回应，不是他主导' : unit === '监禁' ? '不写旁人；拼接一致性照旧：同组任意 A + B + C 都说得通' : '不写旁人的具体动作与反应（只写存在感、目光、察觉到异样为止）；隐奸不写被发现，人前露出是已经被看见'}
- 姿势、插入部位与本指令一致，地点与家具照样禁用（指南第 6 节）

先写完就校验，校验到输出「问题 0 处」为止；最后按指南第 7 节逐组自查一遍再返回。
${resumeNote(resume)}${inheritedNote(specAdd, '上一位代理')}${commonRules(item.behavior, unit)}
${CHECK_CMD(item.behavior, specAdd, unit)}

返回结构化结果：check_passed 必须如实反映最后一次校验输出；line_count 为本文件的文本总条数（应为 ${unitLines(unit)}）；spec_add 与最后一次校验命令里的追加参数一致。`
}

const writePrompt = (item, unit, resume, specAdd) => isPack(unit) ? writePromptPack(item, unit, resume, specAdd) : writePromptBase(item, resume, specAdd)

function reviewChecklist(unit) {
  if (!isPack(unit)) {
    return `- 动作、体位、插入部位与本指令不符（对照指南 5.1 与 spec.notes）；B1 不是博士主导、B2 不是她这一侧；C1 不是博士的感受、C2 不是她的
- 同组里 A + B + C 任意拼接会矛盾的细节，或依赖上一句才懂的指代
- 档的语气不对：第 0 档写得热情或称主人、第 1 档不害羞、第 2 档不主动、第 3 档没有请示服从、第 4 档不够虔诚放荡；通用组带了某一档特有的心态
- 无意识差分违背状态：睡奸里她醒了或主动、装睡没有掩饰感、时停写了她的感受或她在动、平然有羞耻抗拒、空气具体写了她在做什么或她察觉到博士、木头人在动、逆推没有身心矛盾
- 预设她的衣着、身体特征（胸大小、发长、身高、尾巴兽耳角——指令本身要求的除外）、地点与时段；写了她绝顶那一刻或射精那一下
- 服装交写了只属于某一类衣物的形制、材质、部件，或给服装占位符加了量词、用泛称指代
- 同组句式雷同（10 条里有 3 条以上骨架几乎一样），或多组反复用同一套句子
- 语病；占位符语法错误（在占位符前加形容词、长短词放在承受不了内部逗号的位置）`
  }
  const toneRule = unit === '监禁'
    ? '- 监禁组的语气与其攻略程度不符（陌生不恐惧抗拒、思慕恋慕没有困惑伤心、恋人爱侣不信任配合、屈从驯服不认命麻木、宠物奴隶不崇拜感激），或几组写得差不多；预设她被锁链、手铐、绳子绑着，或预设她的衣着'
    : '- 带了某一档特有的心态（害羞初恋、熟练调情、请示服从、称主人、抗拒）——这几组与五档、通用同池，必须中性'
  const modeRule = unit === '场合'
    ? '- 常规组写进了旁人或特殊场所；其余组写了「只有两个人」之类排斥别的方式的话；对方主动H 不是她主导、B1 写成了博士主导；爱情旅馆没有旅馆的气氛、写了床或天花板；浴室写了只属于淋浴或浴池一种的东西'
    : unit === '露出'
      ? '- 方式之间混淆：群交低露出写成了炫耀、高露出写成了害羞遮掩；室内写成室外或反过来；人前露出（清醒的人已经发现）与无意识人前露出（在场的人都没有意识）混淆；室外写了白天黑夜；写了旁人的具体动作与反应（只能写存在感、目光）'
      : unit === '隐奸'
        ? '- 方式之间混淆：双不隐奸（两人都没躲、只靠视线遮挡装作无事）、女隐奸（她藏、博士露在外面）、男隐奸（博士藏、她露在外面）、双隐奸（两人都藏）写反了谁藏谁露；写成已经被发现，或写了旁人的具体动作（只能写到察觉异样）；写了具体躲在什么家具里'
        : '- 写了旁人'
  return `- 每一条都要写出本组的方式（环境、旁人、心理之一）：换个组名也说得通的普通性爱句要报，这一组就白写了
${modeRule}
${toneRule}
- 动作、体位、插入部位与本指令不符（对照指南 5.1、spec.notes 与本指令的五档文本）；B1 不是博士一侧、B2 不是她这一侧；C1 不是博士的感受、C2 不是她的
- 同组里 A + B + C 任意拼接会矛盾的细节，或依赖上一句才懂的指代
- 预设她的衣着、身体特征（胸大小、发长、身高、尾巴兽耳角——指令本身要求的除外）、具体地点与时段；写了她绝顶那一刻或射精那一下；写了台词或引号
- 同组句式雷同（10 条里有 3 条以上骨架几乎一样），或几组反复用同一套句子
- 语病；占位符语法错误（在占位符前加形容词、长短词放在承受不了内部逗号的位置）`
}

function reviewPrompt(item, unit, specAdd) {
  const files = unitFiles(item.behavior, unit)
  const scope = isPack(unit)
    ? `${files[0]}（有意识差分：${PACKS[unit].join('、')}，共 ${PACKS[unit].length * 5} 组 ${unitLines(unit)} 条）`
    : `${files.join(' 与 ')}（共 70 组 700 条）`
  const context = isPack(unit)
    ? `先读 ${WORKDIR}/写作指南.md（重点 3.4）、本指令的 spec 块（${SPEC_CMD(item.behavior, specAdd)}）、${premiseDocs(unit)}，再扫一眼本指令的 ${WORKDIR}/src/${item.behavior}.txt（五档与通用，了解这个指令的动作；不用评审它）。`
    : `先读 ${WORKDIR}/写作指南.md、本指令的 spec 块（${SPEC_CMD(item.behavior, specAdd)}），以及 ${PREMISE_DIR}/无意识H前提/ 下与各差分对应的 .md。`
  return `你是独立评审，审查 erArk 的 H 指令「${item.name}」（行为id ${item.behavior}）的纸娃娃地文文本源：
${scope}。

${context}
格式与禁用词已由脚本校验通过；你只查脚本查不出的语义问题，逐组读完全部 ${unitLines(unit)} 条，重点：
${reviewChecklist(unit)}
不要报：{anal} {urethra} {legs} {feet} {clitoris} {throat} 这几个长短词放在句中——数据里原先的句末「。」已修复（写作指南第 4 节）。

从严，但只报真问题，不要为凑数挑刺。每条意见给出：组、段、逐字复制的原句整行、问题、改写后的整行（改写须满足指南第 6 节的脚本规则：无半角逗号、≤90 字、主语与部位占位符齐全、不含禁用词、本段允许的占位符）。
不要修改任何文件。`
}

function fixPrompt(item, unit, issues, specAdd) {
  const files = unitFiles(item.behavior, unit)
  return `你负责按评审意见修订 erArk 的 H 指令「${item.name}」（行为id ${item.behavior}）的纸娃娃地文文本源：
${files.join(' 与 ')}。

先读 ${WORKDIR}/写作指南.md${isPack(unit) ? '（重点 3.4）' : ''}与本指令的 spec 块（${SPEC_CMD(item.behavior, specAdd)}）。${inheritedNote(specAdd, '写作代理')}然后逐条处理下面的评审意见：
- 用 Edit 把原句整行替换为改写句；可以在改写句基础上再润色，但必须真正解决所指的问题
- 意见明显错误（误读了规则或指令）时可以不改，在 rejected 里写明理由
- 某条原句在文件里找不到时，按组与段定位最接近的那句处理，处理不了就记进 rejected
- 改完后同组若出现重复或雷同，顺手一并改掉
全部处理完后运行校验，改到「问题 0 处」。校验还可能报出评审没提到的问题（例如「与范例帽子交的句子过于相似」「与第 N 档的句子过于相似」：照搬了句子骨架），这些也要按本指令的动作重新构思后改掉。

评审意见（JSON）：
${JSON.stringify(issues, null, 1)}
${commonRules(item.behavior, unit)}
${CHECK_CMD(item.behavior, specAdd, unit)}`
}

// ==== 第一步：全部单元先写作（含续写），全部写完才进入评审 ====
// 这里有意用屏障而不用流水线：用户要求优先把所有文件写出来，写作期间不让评审、修订占用并发名额与额度
async function writeOne({ item, unit }) {
  if (SKIP_ALL_WRITE || SKIP_WRITE.has(item.behavior) || SKIP_WRITE.has(`${item.behavior}:${unit}`)) {
    return { behavior: item.behavior, check_passed: true, line_count: unitLines(unit), spec_add: NO_SPEC_ADD, survey: '', notes: '' }
  }
  const label = unitLabel(item, unit)
  const first = await agent(writePrompt(item, unit, false, null), { label: `写作:${label}`, phase: 'Write', schema: WRITE_SCHEMA, ...stageOpts('write') })
  if (first && first.check_passed) return first
  log(`${label}：写作未通过校验，派续写代理`)
  const resumed = await agent(writePrompt(item, unit, true, first && first.spec_add), { label: `续写:${label}`, phase: 'Write', schema: WRITE_SCHEMA, ...stageOpts('write') })
  // 续写代理没交卷时保留第一位的追加项，免得丢掉已经用在文本里的部位短词
  if (!resumed) return first
  return { ...resumed, spec_add: mergeSpecAdd([first && first.spec_add, resumed.spec_add]) }
}
const writtenList = await parallel(WORK_ITEMS.map(work => () => writeOne(work)))
const writePassedCount = writtenList.filter(w => w && w.check_passed).length
log(`写作全部结束：通过校验 ${writePassedCount}/${WORK_ITEMS.length}${WRITE_ONLY ? '（只写作，不评审）' : '，开始评审'}`)

// ==== 第二步：评审 → 修订，各单元之间互不等待 ====
const results = await pipeline(
  WORK_ITEMS.map((work, index) => ({ ...work, written: writtenList[index] })),
  async ({ item, unit, written }) => {
    if (!written || !written.check_passed) {
      log(`${unitLabel(item, unit)}：续写后仍未通过校验，跳过评审`)
      return { written, review: null }
    }
    if (WRITE_ONLY) return { written, review: null }
    const review = await agent(reviewPrompt(item, unit, written.spec_add), { label: `评审:${unitLabel(item, unit)}`, phase: 'Review', schema: REVIEW_SCHEMA, ...stageOpts('review') })
    return { written, review }
  },
  async ({ written, review }, { item, unit }) => {
    const label = unitLabel(item, unit)
    let fixed = null
    if (review && review.issues && review.issues.length) {
      fixed = await agent(fixPrompt(item, unit, review.issues, written.spec_add), { label: `修订:${label}`, phase: 'Fix', schema: FIX_SCHEMA, ...stageOpts('fix') })
    }
    // 最终状态：写作通过校验即算完成（用户接受只写作不评审）；评审、修订没交卷只作标注，修订后校验不过才算未完成
    let failReason = ''
    if (!written || !written.check_passed) failReason = '写作未通过校验'
    else if (fixed && !fixed.check_passed) failReason = '修订后未通过校验'
    let reviewStatus = '已评审'
    if (!review) reviewStatus = '未评审'
    else if (review.issues && review.issues.length && !fixed) reviewStatus = '修订代理未交卷，以主代理复核为准'
    const finalPassed = !failReason
    log(`${label}：${finalPassed ? '完成' : failReason}（${reviewStatus}），评审意见 ${review ? review.issues.length : '-'} 条，采纳 ${fixed ? fixed.applied : 0} 条`)
    return {
      behavior: item.behavior,
      name: item.name,
      unit,
      final_check: finalPassed,
      fail_reason: failReason,
      review_status: reviewStatus,
      line_count: written ? written.line_count : 0,
      issues: review ? review.issues.length : null,
      applied: fixed ? fixed.applied : 0,
      rejected: fixed ? fixed.rejected : [],
      review_summary: review ? review.summary : '',
      spec_add: mergeSpecAdd([written && written.spec_add, fixed && fixed.spec_add]),
      survey: written ? written.survey : '',
      notes: [written && written.notes, fixed && fixed.notes].filter(Boolean).join(' / '),
    }
  },
)

const done = results.filter(Boolean)
const failed = WORK_ITEMS.filter(({ item, unit }) => !done.find(r => r.behavior === item.behavior && r.unit === unit && r.final_check))
log(`完成 ${done.filter(r => r.final_check).length}/${WORK_ITEMS.length}；未完成：${failed.map(({ item, unit }) => unitLabel(item, unit)).join('、') || '无'}`)
// 待合并的 spec 追加项：格式就是 make_specs.py --merge=<文件> 要的列表，同一指令多个单元的追加项合在一起，主代理原样存成 JSON 即可
const specAddByBehavior = {}
for (const r of done) {
  if (hasSpecAdd(r.spec_add)) specAddByBehavior[r.behavior] = mergeSpecAdd([specAddByBehavior[r.behavior], r.spec_add])
}
const specAddList = Object.entries(specAddByBehavior).map(([behavior, specAdd]) => ({ behavior, ...specAdd }))
if (specAddList.length) log(`${specAddList.length} 个指令提议追加 spec：${specAddList.map(a => a.behavior).join('、')}；用 make_specs.py --merge=<文件> 合并`)
return { results: done, failed: failed.map(({ item, unit }) => (isPack(unit) ? `${item.behavior}:${unit}` : item.behavior)), spec_add: specAddList }
