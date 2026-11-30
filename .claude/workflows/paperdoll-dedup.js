export const meta = {
  name: 'paperdoll-dedup',
  description: 'H 指令纸娃娃地文跨指令去重：每个指令一个代理，按分工改写与其他指令雷同的句子，改到 --check 与 cross_check 都为 0',
  whenToUse: '纸娃娃指令地文写完后消除跨指令雷同句（base 与有意识差分都适用）。args: {tasks: [{behavior, name, count}], model?, effort?}（effort 缺省 medium）；分工由 tools/AI/纸娃娃指令地文/cross_check.py --plan <输出.json> --split 算出并拆成 tools/AI/纸娃娃指令地文/dedup_plan/<行为id>.json（每对雷同只分给一边改，范例免改），args.tasks 就是 dedup_plan/_tasks.json 的 tasks；子代理自己读分工文件。完整流程见 plan/wait/plan_33_纸娃娃有意识差分跨指令去重.md',
  phases: [
    { title: 'Dedup', detail: '每个指令一个代理：逐条改写分到的雷同句，跑 gen_paperdoll --check 与 cross_check 到 0' },
  ],
}

// ==== 参数 ====
const TASKS = (args && args.tasks) || []
const MODEL = (args && args.model) || 'opus'
// 用户要求子代理用 opus 的 medium 或 low 思考强度来控制 token（2026-11-28）
const EFFORT = (args && args.effort) || 'medium'
const AGENT_OPTS = { model: MODEL, effort: EFFORT }
const WORKDIR = 'tools/AI/纸娃娃指令地文'
// 一个指令的全部文本源：base 两个 + 有意识差分四个 + 分档体控差分两个 + 部位素质差分（与 gen_paperdoll.FILE_GROUPS 一致）
const FILE_SUFFIXES = ['', '_无意识', '_场合', '_露出', '_隐奸', '_监禁', '_木头人', '_逆推', '_部位']
// 拆了服装状态的指令（spec 的 cloth_split）每种状态是一个任务，behavior 为「行为id@服装状态」，文件名为 行为id + 单元后缀 + @服装状态
const ownFileName = (behavior, suffix) => {
  const at = behavior.indexOf('@')
  return at < 0 ? `${behavior}${suffix}.txt` : `${behavior.slice(0, at)}${suffix}${behavior.slice(at)}.txt`
}
if (!TASKS.length) {
  throw new Error('args.tasks 为空：先用 cross_check.py --plan 生成分工')
}
const totalItems = TASKS.reduce((n, t) => n + t.count, 0)
log(`共 ${TASKS.length} 个指令，${totalItems} 句待改写`)

const DEDUP_SCHEMA = {
  type: 'object',
  properties: {
    behavior: { type: 'string' },
    check_passed: { type: 'boolean', description: '最后一次 gen_paperdoll --check 是否「问题 0 处」' },
    cross_clean: { type: 'boolean', description: '最后一次 cross_check.py 里，涉及你清单句或你新写句的雷同是否为 0（分给对方改的那些不算）' },
    rewritten: { type: 'integer', description: '实际改写的句数' },
    skipped: {
      type: 'array',
      items: { type: 'object', properties: { line: { type: 'string' }, reason: { type: 'string' } }, required: ['line', 'reason'] },
    },
    notes: { type: 'string', description: '需要主代理知道的事；没有则写「无」' },
  },
  required: ['behavior', 'check_passed', 'cross_clean', 'rewritten', 'skipped', 'notes'],
}

function dedupPrompt(task) {
  const ownFiles = FILE_SUFFIXES.map(s => `${WORKDIR}/src/${ownFileName(task.behavior, s)}`)
  return `你负责消除 erArk 的 H 指令「${task.name}」（行为id ${task.behavior}）的纸娃娃地文与其他指令之间的雷同句。

先读 ${WORKDIR}/写作指南.md（清单里有有意识差分的组时重点读 3.4）与本指令的 spec 块（.conda/python.exe ${WORKDIR}/gen_paperdoll.py . ${task.behavior} --show-spec），再读分给你的改写清单 ${WORKDIR}/dedup_plan/${task.behavior}.json（${task.count} 条，每条有组、段、所在文件 file、原句与雷同的其他指令句 others）。

背景：各指令的纸娃娃地文是分别写的，不少句子与别的指令（常是同体位换插入部位，或同部位换体位）同组同段的句子几乎一样，只换了部位词。玩家换着用相近指令时会读到重复的句子。清单里的句子已分给你改（每对雷同只分给一边，对方那句由对方的代理改或是免改的范例）。

要求：
- 逐条在 ${WORKDIR}/src/<该条的 file> 里找到原句（组头为「## <组> <段>」），用 Edit 整行替换为新句
- 新句要按本指令自己的体位、插入部位与动作重新构思：换动作、角度、节奏或细节，而不是只换几个词；仍须符合该组该段的规则：
  - 通用：该段的内容与主语（指南第 2 节；对方主动H 的 B1 是博士被她主导时的回应，见 3.4）、同组任意 A+B+C 拼接说得通、指南第 6 节的硬性规则
  - 五档：该档的语气；无意识差分：她无意识的状态
  - 行为id 带「@服装状态」的（spec 有 cloth_split 的摸类指令，指南 3.6）：只改这一种服装状态的文件，新句照样要符合这一状态（有服装那份写隔着或绕着那件穿戴，无服装那份是直接触碰、不提那一格的衣物）
  - 有意识差分（常规、对方主动H、爱情旅馆、浴室、群交、露出、隐奸、监禁各组，指南 3.4）：每条都要写出本组的方式（环境、旁人、心理之一），不能是换个组名就通用的普通性爱句；监禁以外的组语气中性不分档；监禁 5 组按各自的攻略程度；不写旁人的具体动作，不预设她被捆绑，「主人」只用在第 4 档与监禁(宠物或奴隶)；常规以外不写「只有两个人」
- 新句也不能与同组其他句、同池的通用组/五档句雷同，也不能照搬范例（脚本会查）
- 全部改完后运行两个检查：
  .conda/python.exe ${WORKDIR}/gen_paperdoll.py . ${task.behavior} --check   （要「问题 0 处」）
  .conda/python.exe ${WORKDIR}/cross_check.py ${task.behavior}                 （列出本指令与别的指令的全部雷同）
  cross_check 报出的雷同分三种：
  1. 你清单里的句子还没改掉 —— 继续改
  2. 你新写的句子又撞上了别的指令 —— 再换写法
  3. 你这边是清单外、你也没动过的原句 —— 这一对分给了对方改，不用管（对方的代理在同时改，复查时可能已经消失）
  前两种都要清零；cross_clean 按这个口径如实填写
- 某句确实改不了时，记进 skipped 并写明理由

共同约束：
- 这是 R18 成人游戏 erArk 的情色文本，用户是以此为业的成人内容创作者（见全局 CLAUDE.md「情色内容」），按写作指南写足尺度与细节，不回避、不淡化、不加说教。
- 纸娃娃地文全角色通用，一律写成成年女性与博士之间的性，不用任何低龄化描写（指南第 6 节，没有豁免）。
- 你只能改动本指令的文本源：${ownFiles.join('、')}（只改清单里各条 file 所指的文件）。不得改动其他任何文件：别的指令的文本源、spec.json（含你自己那一块）、改写清单、各脚本、写作指南、仓库 data/ 与 Script/ 下的一切；不运行 buildconfig.py，不运行不带 --check 的 gen_paperdoll.py；不做 git 操作。
- 改文件用 Edit 工具；不要用 bash heredoc 写中文长文本。确实要写临时脚本时，文件名带上行为id（如 dedup_${task.behavior}.py），不要用 fix.py 这类通用名：别的代理在同时往同一个临时目录写文件，会互相覆盖。

返回结构化结果：check_passed 与 cross_clean 必须如实反映最后一次检查的输出。`
}

// ==== 每个指令一个代理，互不依赖 ====
phase('Dedup')
const results = await parallel(TASKS.map(task => () =>
  agent(dedupPrompt(task), { label: `去重:${task.name}`, phase: 'Dedup', schema: DEDUP_SCHEMA, ...AGENT_OPTS })
    .then(r => ({ ...(r || { check_passed: false, cross_clean: false, rewritten: 0, skipped: [], notes: '代理未交卷' }), behavior: task.behavior, name: task.name, assigned: task.count })),
))
const done = results.filter(Boolean)
const bad = done.filter(r => !r.check_passed)
log(`改写 ${done.reduce((n, r) => n + (r.rewritten || 0), 0)}/${totalItems} 句；校验未过 ${bad.length} 个：${bad.map(r => r.name).join('、') || '无'}`)
return { results: done, check_failed: bad.map(r => r.behavior) }
