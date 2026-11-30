# -*- coding: UTF-8 -*-
"""H 指令纸娃娃地文的生成与校验：A / B1 / B2 / C1 / C2 五段 x（攻略程度五档 + 通用 + 8 种无意识差分）

用法（在仓库根目录运行）:
    .conda\\python.exe tools/AI/纸娃娃指令地文/gen_paperdoll.py . <行为id>... [--check]
    --check  只校验文本源，不写 CSV（子代理写作时只用这个）
    --all    处理 spec.json 里全部已写好文本源的行为
    --show-spec  只打印所列行为的 spec 块（不读整份 spec.json，省得把全部指令的规则都读进上下文）；
             spec 的 part_traits 为 true 时另列出本指令要写的部位素质差分组与各组的前提文档
    --pack=base|场合|露出|隐奸|监禁|木头人|逆推|部位
             配合 --check 与单个行为id：只校验这一个文本单元（base 为五档与通用、无意识差分两个文件；
             其余为一个差分文件，另读五档与通用作比较），各单元由不同的写作代理同时写，各自只查自己那份
    --add-extra=部位1,部位2 / --add-forbidden=词1,词2
             只对这一次运行，给所列的单个行为追加部位短词 / 禁用词（只增不删，不写回 spec.json）。
             子代理不改 spec.json，需要追加时用这两个参数校验，并把追加项写进返回结果；
             主代理在工作流结束后用 make_specs.py --merge=<文件> 合并进 spec.json
    <行为id>@<服装状态>
             spec 有 cloth_split 的指令：配合 --check 只校验这一种服装状态的文本源（各状态由不同的写作代理同时写）；
             只写行为id时校验或生成全部状态

文件:
    spec.json                 全部指令的规则，以行为id为键：部位短词、服装占位符、豁免词、额外禁用词，见 写作指南.md
    src/<行为id>.txt          五档与通用：`## 0 A` ... `## 4 C2`、`## 通用 A` ... `## 通用 C2`
    src/<行为id>_无意识.txt   无意识差分：`## 睡奸 A` ... `## 逆推 C2`（spec 的 tiered_variants 为 true 时只有前 6 种，到 `## 空气 C2`）
    src/<行为id>_场合.txt / _露出.txt / _隐奸.txt / _监禁.txt
                              有意识差分（19 种，组名即有意识H前提的 md 文件名，见 FILE_GROUPS）；四个文件要么都有、要么都没有
    src/<行为id>_木头人.txt / _逆推.txt
                              spec 的 tiered_variants 为 true 时：木头人与逆推按攻略程度分五档，`## 木头人(未陷落) A` ... `## 逆推(宠物或奴隶) C2`
    src/<行为id>_部位.txt     spec 的 part_traits 为 true 时：部位素质差分，只写与本指令主部位相关的那几类素质（见 PART_TRAIT_CATEGORY_RULE），
                              每种素质分有意识、无意识两组，组名为身体部位前提的 md 文件名加「(有意识)」「(无意识)」，
                              如 `## 巨乳(有意识) A`、`## 粗大(无意识) C1`；无意识组只写 A、B1、C1 三段
    src/<行为id><单元后缀>@<服装状态>.txt
                              spec 有 cloth_split 的指令（摸某一处身体）：上面每个文本源按这一处的服装状态（CLOTH_SPLIT）各写一份，
                              如 src/touch_legs@有服装.txt、src/touch_legs_无意识@无服装.txt；组与段同上，不带状态的文件不再使用
    每组 10 行，一行一条；空行忽略
输出:
    data/talk_common/action_<段>/<spec.dir>/<行为id>_<段>.csv；类型名 action_part_<行为id>_<A|B|C>（B1/B2 同属 B，C1/C2 同属 C）
cid（游戏会在前面拼上文件名，B1 与 B2 不冲突）:
    五档 1000 + 档*100 + 序号；通用 1500 + 序号；无意识差分 2000 + 差分序号*100 + 序号；有意识差分 3000 + 差分序号*100 + 序号；
    分档体控差分 5000 + 组序号*100 + 序号（木头人五档在前、逆推五档在后）；部位素质差分 6000 + 组序号*100 + 序号（PART_TRAIT_LIST 的顺序：每种素质有意识在前、无意识在后）
前提:
    五档 = 档前提 & t_unconscious_flag_0；通用 = t_unconscious_flag_0；无意识差分 = 各自前提；有意识差分见 CONSCIOUS_PREMISE；
    分档体控差分 = 木头人或逆推的前提 & 档前提；
    部位素质差分 = 素质前提 & (有意识 t_unconscious_flag_0 | 无意识 t_unconscious_flag) & 固定权重 TRAIT_WEIGHT
    t_unconscious_flag_0（对方没有任何无意识状态）让清醒文本与各无意识差分互斥：平然状态下普通文本本来也能通过无意识判定，不加会混着抽
    写了有意识差分的指令，五档再加 t_imprisonment_0 与固定权重（原权重不变）：被监禁时由监禁差分替换五档
    写了部位素质差分的指令，无意识差分与分档体控差分再加固定权重 UNCONSCIOUS_WEIGHT：与部位素质的无意识组混抽时比例不失衡
    服装差分（spec 的 cloth_split）：每行再加本服装状态的前提（各状态互斥），cid 加 CLOTH_CID_STEP * (状态序号 + 1)；
    原本按前提个数计权重的行补上等值的固定权重，加进来的服装前提不改变各组的权重
权重（纸娃娃按「每个通过的前提记 1」求和，先按权重值抽桶、再桶内等概率）:
    五档 2～3，通用 1；常规固定 1（与通用同桶）；其余 13 种方式固定 4；监禁与对应档相同；
    部位素质差分固定 1：有意识组与通用、常规同桶，无意识组单独一桶，对上固定权重 4 的无意识差分
"""
import json
import os
import re
import sys

ROOT = sys.argv[1]
CHECK_ONLY = "--check" in sys.argv
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
# 生成模式要往 <ROOT>/data/talk_common 写 CSV：ROOT 不是仓库根时（例如在本目录下运行时传了「.」）直接退出，
# 免得在别处新建一棵 data/talk_common 静默写进去（2026-11-28 第 1 批的 120 个 CSV 就这样写错了地方）
if not CHECK_ONLY and not os.path.isdir(os.path.join(ROOT, "data", "talk_common")):
    print(f"{os.path.abspath(ROOT)} 下没有 data/talk_common，第一个参数要传仓库根目录（在仓库根运行时传「.」）")
    sys.exit(1)
SPEC_FILE = os.path.join(HERE, "spec.json")
SRC_DIR = os.path.join(HERE, "src")


def cli_list(flag: str) -> list:
    """读命令行里 `<flag>=a,b` 形式的参数（可出现多次），返回去掉空项后的值列表

    参数:
        flag (str): 参数名，如 --add-extra
    返回:
        list: 值列表
    """
    values = []
    for arg in sys.argv:
        if arg.startswith(flag + "="):
            values += [value for value in arg[len(flag) + 1 :].split(",") if value]
    # 去掉重复项，保留先后顺序
    return list(dict.fromkeys(values))


# 子代理提议追加的规则：只在这次运行里叠加到 spec 上，不写回 spec.json（子代理并行写作时不共用一个可写文件）
ADD_EXTRA = cli_list("--add-extra")
ADD_FORBIDDEN = cli_list("--add-forbidden")

HEADER = "cid,type_id,adv_id,premise,context\r\n组件id,组件类型名,组件限定的剧情npcid,前提id,组件内容\r\nstr,str,int,str,str\r\n0,0,0,0,1\r\n组件配置数据,,,,\r\n"

# 攻略程度五档：未陷落 / 思慕·恋慕 / 恋人·爱侣 / 屈从·驯服 / 宠物·奴隶
TIER_PREMISE = [
    "CVP_A2_G_E_0",
    "CVP_A2_G_GE_1&CVP_A2_G_LE_2",
    "CVP_A2_G_GE_3",
    "CVP_A2_G_GE_-2&CVP_A2_G_LE_-1",
    "CVP_A2_G_LE_-3",
]
GENERAL_GROUP = "通用"
# 无意识差分（.github/skills/text_generation_for_instruction_code_generation/无意识H前提）；时停解放只在高潮时触发，指令文本不做
VARIANT_PREMISE = {
    "睡奸": "t_unconscious_flag_1&target_not_sleep_h_awake_but_pretend_sleep",
    "装睡": "t_unconscious_flag_1&target_sleep_h_awake_but_pretend_sleep",
    "醉酒": "t_unconscious_flag_2",
    "时停": "t_unconscious_flag_3",
    "平然": "t_unconscious_flag_4",
    "空气": "t_unconscious_flag_5",
    "木头人": "t_unconscious_flag_6&t_hypnosis_blockhead",
    "逆推": "t_unconscious_flag_6&t_hypnosis_active_h",
}
VARIANT_LIST = list(VARIANT_PREMISE)


def fixed_weight(weight: int) -> str:
    """固定权重前提：其余前提全部通过时，这条候选的权重直接取 weight（见 handle_premise.get_weight_from_premise_dict）

    参数:
        weight (int): 权重
    返回:
        str: 前提id
    """
    return f"CVP_A2_Weight|0_E_{weight}"


# 五档原本的权重：纸娃娃按「每个通过的前提记 1」求和，再加上 t_unconscious_flag_0 的 1
TIER_WEIGHT = [len(premise.split("&")) + 1 for premise in TIER_PREMISE]
# 有意识差分（.github/skills/text_generation_for_instruction_code_generation/有意识H前提，组名即 md 文件名），只在她清醒时出现：
#   常规：清醒且不在其余任何一种方式中（私下独处），固定权重 1，与通用同桶，不改变五档的出场率
#   对方主动H、爱情旅馆、浴室、群交、隐奸、露出：固定权重 4，生效时约占一半，与本档、通用混抽，所以写法不分档
#   监禁：替换五档（写了有意识差分的指令，五档前提会加上 t_imprisonment_0），权重与对应档相同，保持与通用的比例不变
CONSCIOUS_ONLY = "t_unconscious_flag_0"
PRIVATE_PREMISE = "&".join([CONSCIOUS_ONLY, "group_sex_mode_off", "hidden_sex_mode_0", "exhibitionism_sex_mode_0", "t_imprisonment_0", "h_not_in_love_hotel", "h_not_in_bathroom", "t_npc_not_active_h"])
MODE_WEIGHT = 4
HIDDEN_WITNESS = "place_someone_not_in_hidden_and_conscious"
CONSCIOUS_PREMISE = {
    "常规": f"{PRIVATE_PREMISE}&{fixed_weight(1)}",
    "对方主动H": f"t_npc_active_h&{CONSCIOUS_ONLY}&{fixed_weight(MODE_WEIGHT)}",
    "爱情旅馆": f"h_in_love_hotel&{CONSCIOUS_ONLY}&{fixed_weight(MODE_WEIGHT)}",
    "浴室": f"h_in_bathroom&{CONSCIOUS_ONLY}&{fixed_weight(MODE_WEIGHT)}",
    "群交(低露出)": f"group_sex_mode_on&CVP_A2_A|34_LE_4&{CONSCIOUS_ONLY}&{fixed_weight(MODE_WEIGHT)}",
    "群交(高露出)": f"group_sex_mode_on&CVP_A2_A|34_G_4&{CONSCIOUS_ONLY}&{fixed_weight(MODE_WEIGHT)}",
    "无人室内露出": f"exhibitionism_sex_mode_1&{CONSCIOUS_ONLY}&{fixed_weight(MODE_WEIGHT)}",
    "无人室外露出": f"exhibitionism_sex_mode_2&{CONSCIOUS_ONLY}&{fixed_weight(MODE_WEIGHT)}",
    "人前露出": f"exhibitionism_sex_mode_3&{CONSCIOUS_ONLY}&{fixed_weight(MODE_WEIGHT)}",
    "无意识人前露出": f"exhibitionism_sex_mode_4&{CONSCIOUS_ONLY}&{fixed_weight(MODE_WEIGHT)}",
    "双不隐奸": f"hidden_sex_mode_1&{HIDDEN_WITNESS}&{CONSCIOUS_ONLY}&{fixed_weight(MODE_WEIGHT)}",
    "女隐奸": f"hidden_sex_mode_2&{HIDDEN_WITNESS}&{CONSCIOUS_ONLY}&{fixed_weight(MODE_WEIGHT)}",
    "男隐奸": f"hidden_sex_mode_3&{HIDDEN_WITNESS}&{CONSCIOUS_ONLY}&{fixed_weight(MODE_WEIGHT)}",
    "双隐奸": f"hidden_sex_mode_4&{HIDDEN_WITNESS}&{CONSCIOUS_ONLY}&{fixed_weight(MODE_WEIGHT)}",
    # 监禁五种与五档一一对应（攻略程度取值为 -4～4，md 里的上下界与五档的前提覆盖范围相同）
    "监禁(陌生)": f"t_imprisonment_1&CVP_A2_G_E_0&{CONSCIOUS_ONLY}&{fixed_weight(TIER_WEIGHT[0])}",
    "监禁(思慕或恋慕)": f"t_imprisonment_1&CVP_A2_G_GE_1&CVP_A2_G_LE_2&{CONSCIOUS_ONLY}&{fixed_weight(TIER_WEIGHT[1])}",
    "监禁(恋人或爱侣)": f"t_imprisonment_1&CVP_A2_G_GE_3&CVP_A2_G_LE_4&{CONSCIOUS_ONLY}&{fixed_weight(TIER_WEIGHT[2])}",
    "监禁(屈从或驯服)": f"t_imprisonment_1&CVP_A2_G_GE_-2&CVP_A2_G_LE_-1&{CONSCIOUS_ONLY}&{fixed_weight(TIER_WEIGHT[3])}",
    "监禁(宠物或奴隶)": f"t_imprisonment_1&CVP_A2_G_GE_-4&CVP_A2_G_LE_-3&{CONSCIOUS_ONLY}&{fixed_weight(TIER_WEIGHT[4])}",
}
CONSCIOUS_LIST = list(CONSCIOUS_PREMISE)
# 按攻略程度分五档的体控差分（木头人、逆推）：写了 _木头人 / _逆推 两个文本源的指令，这两种无意识差分拆成五档，
#   前提为原差分前提加上对应档的攻略程度前提，权重照常按前提个数计（体控状态下只有本差分能命中，与别的组不混抽）；
#   这时 _无意识 文本源里不再写不分档的木头人与逆推
TIER_GROUP_NAME = ["未陷落", "思慕或恋慕", "恋人或爱侣", "屈从或驯服", "宠物或奴隶"]
TIERED_VARIANT_BASE = ["木头人", "逆推"]
TIERED_VARIANT_PREMISE = {f"{variant}({TIER_GROUP_NAME[tier]})": f"{VARIANT_PREMISE[variant]}&{TIER_PREMISE[tier]}" for variant in TIERED_VARIANT_BASE for tier in range(5)}
TIERED_VARIANT_LIST = list(TIERED_VARIANT_PREMISE)
# 部位素质差分（.github/skills/text_generation_for_instruction_code_generation/身体部位前提，组名即 md 文件名）：
#   spec 的 part_traits 为 true 的指令才写，只写与本指令主部位相关的那几类（PART_TRAIT_CATEGORY_RULE），文件为 _部位.txt；
#   每种素质只分有意识、无意识两组（TRAIT_MIND_PREMISE），不再细分是哪一种有意识方式或哪一种无意识状态：
#   有意识组（她清醒，含被监禁）固定权重 1：与通用、常规同桶（按条数摊）；私下 H 时命中一种素质约 8%～11%，两种约 12%～17%，
#     三种（如再带泌乳）约 15%～20%（较低的是思慕或恋慕档，五档权重为 3；较高的是未陷落、恋人或爱侣档，五档权重为 2）
#   无意识组（任意一种无意识状态）固定权重 1，单独一桶；此时无意识差分与分档体控差分固定权重 UNCONSCIOUS_WEIGHT，
#     命中的部位素质合计约占 1/5，几种素质平分。没有对应无意识差分的状态（心控、其他体控方式）只出部位素质的无意识组
#   身体类与阴茎类素质往往同时命中
# 素质分类 -> {组名: 素质前提}；分类的顺序即 cid 的顺序，不要调换（调换会让已生成的 CSV 对不上）
PART_TRAIT_CATEGORY = {
    "臀部": {"小臀": "CVP_A2_T|126_E_1", "普臀": "CVP_A2_T|127_E_1", "巨臀": "CVP_A2_T|128_E_1"},
    "腿部": {"细腿": "CVP_A2_T|129_E_1", "肉腿": "CVP_A2_T|130_E_1"},
    "胸部": {
        "绝壁": "CVP_A2_T|121_E_1",
        "贫乳": "CVP_A2_T|122_E_1",
        "普乳": "CVP_A2_T|123_E_1",
        "巨乳": "CVP_A2_T|124_E_1",
        "爆乳": "CVP_A2_T|125_E_1",
        "泌乳": "CVP_A2_T|27_E_1",
    },
    "子宫": {"未初潮": "CVP_A2_T|6_E_1", "刚受精怀孕": "CVP_A2_T|20_E_1", "妊娠中期": "CVP_A2_T|21_E_1", "育儿期": "CVP_A2_T|24_E_1"},
    "足部": {"小足": "CVP_A2_T|131_E_1", "长足": "CVP_A2_T|132_E_1"},
    # 阴茎素质是博士自己的阴茎大小（纸娃娃的前提固定按玩家求值）
    "阴茎": {"短小": "jj_0", "普通": "jj_1", "粗大": "jj_2", "巨根": "jj_3"},
}
# 各类素质与哪些指令相关：只看 spec 的主部位（main）；阴茎素质给全部要写阴茎的指令（penis_required 缺省为 true）
PART_TRAIT_CATEGORY_RULE = {
    "臀部": lambda spec: "anal" in spec.get("main", []),
    "腿部": lambda spec: "legs" in spec.get("main", []),
    "胸部": lambda spec: "breast" in spec.get("main", []),
    "子宫": lambda spec: "womb" in spec.get("main", []),
    "足部": lambda spec: "feet" in spec.get("main", []),
    "阴茎": lambda spec: bool(spec.get("penis_required", True)),
}
# 各类素质的前提文档所在目录（相对 .github/skills/text_generation_for_instruction_code_generation/身体部位前提）
PART_TRAIT_DOC_DIR = {"臀部": "肛肠部位前提", "腿部": "腿部部位前提", "胸部": "胸部部位前提", "子宫": "子宫部位前提", "足部": "足部部位前提", "阴茎": "阴茎部位前提"}
assert list(PART_TRAIT_CATEGORY) == list(PART_TRAIT_CATEGORY_RULE) == list(PART_TRAIT_DOC_DIR)
TRAIT_WEIGHT = 1
# 写了部位素质差分的指令，无意识差分与分档体控差分的固定权重（与有意识的 13 种方式同为 4）
UNCONSCIOUS_WEIGHT = 4
# 部位素质差分的两种意识状态 -> 前提；组名为「素质(有意识)」「素质(无意识)」
TRAIT_MIND_PREMISE = {"有意识": CONSCIOUS_ONLY, "无意识": "t_unconscious_flag"}
# 组名 -> (素质, 意识状态)；每种素质有意识在前、无意识在后（即 cid 的顺序）
PART_TRAIT_GROUP = {f"{trait}({mind})": (trait, mind) for traits in PART_TRAIT_CATEGORY.values() for trait in traits for mind in TRAIT_MIND_PREMISE}
PART_TRAIT_PREMISE = {
    group: f"{PART_TRAIT_CATEGORY[category][trait]}&{TRAIT_MIND_PREMISE[mind]}&{fixed_weight(TRAIT_WEIGHT)}"
    for group, (trait, mind) in PART_TRAIT_GROUP.items()
    for category in PART_TRAIT_CATEGORY
    if trait in PART_TRAIT_CATEGORY[category]
}
PART_TRAIT_LIST = list(PART_TRAIT_PREMISE)
assert PART_TRAIT_LIST == list(PART_TRAIT_GROUP)
TRAIT_CONSCIOUS_GROUPS = {group for group, (_trait, mind) in PART_TRAIT_GROUP.items() if mind == "有意识"}
GROUP_LIST = list(range(5)) + [GENERAL_GROUP] + VARIANT_LIST + CONSCIOUS_LIST + TIERED_VARIANT_LIST + PART_TRAIT_LIST
# 组名全局唯一（文本源的组头只写组名，restore_src 也按组名拆文件）
assert len(set(GROUP_LIST)) == len(GROUP_LIST)
# 文本源文件名后缀 -> 该文件里的组（restore_src.py 按它把 CSV 拆回各个文本源）
#   有意识差分按主题拆成四个文件（各由一位写作代理负责），四个文件要么都有、要么都没有
FILE_GROUPS = {
    "": list(range(5)) + [GENERAL_GROUP],
    "_无意识": VARIANT_LIST,
    "_场合": ["常规", "对方主动H", "爱情旅馆", "浴室"],
    "_露出": ["群交(低露出)", "群交(高露出)", "无人室内露出", "无人室外露出", "人前露出", "无意识人前露出"],
    "_隐奸": ["双不隐奸", "女隐奸", "男隐奸", "双隐奸"],
    "_监禁": ["监禁(陌生)", "监禁(思慕或恋慕)", "监禁(恋人或爱侣)", "监禁(屈从或驯服)", "监禁(宠物或奴隶)"],
    # 分五档的体控差分，每种一个文件（两个文件要么都有、要么都没有）
    "_木头人": [group for group in TIERED_VARIANT_LIST if group.startswith("木头人(")],
    "_逆推": [group for group in TIERED_VARIANT_LIST if group.startswith("逆推(")],
    # 部位素质差分：全部素质都登记在这里（restore_src 按它拆文件），每个指令实际要写哪几组见 part_trait_groups
    "_部位": PART_TRAIT_LIST,
}
BASE_SUFFIXES = ["", "_无意识"]
CONSCIOUS_SUFFIXES = ["_场合", "_露出", "_隐奸", "_监禁"]
TIERED_SUFFIXES = ["_木头人", "_逆推"]
TRAIT_SUFFIXES = ["_部位"]
# 部位素质差分命中时可能同池的其他差分：有意识组与常规、各种方式、监禁五组（被监禁时照样出）同池；
#   无意识组与各无意识差分、分档体控差分同池
TRAIT_POOL_SUFFIXES = ["_场合", "_露出", "_隐奸", "_监禁"]
TRAIT_POOL_CONSCIOUS = [group for suffix in TRAIT_POOL_SUFFIXES for group in FILE_GROUPS[suffix]]
TRAIT_POOL_UNCONSCIOUS_SUFFIXES = ["_无意识", "_木头人", "_逆推"]
TRAIT_POOL_UNCONSCIOUS = [group for suffix in TRAIT_POOL_UNCONSCIOUS_SUFFIXES for group in FILE_GROUPS[suffix]]
assert sorted(group for suffix in CONSCIOUS_SUFFIXES for group in FILE_GROUPS[suffix]) == sorted(CONSCIOUS_LIST)
assert sorted(group for suffix in TIERED_SUFFIXES for group in FILE_GROUPS[suffix]) == sorted(TIERED_VARIANT_LIST)
# 可以称「主人」的组：宠物·奴隶档、监禁(宠物或奴隶)与分档体控差分的宠物或奴隶档
MASTER_GROUPS = {4, "监禁(宠物或奴隶)", "木头人(宠物或奴隶)", "逆推(宠物或奴隶)"}
SEGMENT_LIST = ["A", "B1", "B2", "C1", "C2"]
# 部位素质差分的无意识组只写 A、B1、C1：她一侧在各种无意识状态下的要求互相冲突，不写 B2、C2
#   （抽 B、C 段时她一侧照样有当时那种无意识差分的 B2、C2 可抽，不会空）
TRAIT_UNCONSCIOUS_SEGMENTS = ["A", "B1", "C1"]
TEXTS_PER_GROUP = 10


def group_segments(group) -> list:
    """某组要写的段：部位素质差分的无意识组只有 A、B1、C1，其余组五段都写

    参数:
        group: 档序号（int）或组名（str）
    返回:
        list: 段列表
    """
    if group in PART_TRAIT_GROUP and PART_TRAIT_GROUP[group][1] == "无意识":
        return TRAIT_UNCONSCIOUS_SEGMENTS
    return SEGMENT_LIST


# 服装差分（spec 的 cloth_split）：摸某一处身体的指令按这一处的穿戴拆成几种服装状态，全部文本源每种状态各写一份
#   （文件名在单元后缀之后加「@状态」，如 src/touch_legs@有服装.txt、src/touch_legs_无意识@无服装.txt）
#   拆分方式 -> {状态名: (前提列表, 本状态可用的服装占位符)}；各状态的前提互斥；状态的顺序即 cid 的顺序，不要调换
#   服装占位符只在它的状态里可用：其余状态里那一格是空的，占位符会落到「没穿袜子的双腿」这类兜底文本
CLOTH_SPLIT = {
    # 摸头：帽子格（多为发卡、发箍、头花、发绳，少数是帽子，另有防风面罩、眼部面具）
    "hat": {"有服装": (["t_wear_hat"], ["{TargetHatName}"]), "无服装": (["t_not_wear_hat"], [])},
    # 摸手：手套格（另有戒指、扇子、袖套、臂甲）
    "gloves": {"有服装": (["t_wear_gloves"], ["{TargetGloveName}"]), "无服装": (["t_not_wear_gloves"], [])},
    # 摸腿、摸脚：袜子格（长袜、连裤袜、短袜，另有腿环、护膝、绑腿带、战术腿带）；摸脚的指令在她穿着鞋时不能触发，鞋子不用分
    "socks": {"有服装": (["t_wear_socks"], ["{TargetSocName}"]), "无服装": (["t_not_wear_socks"], [])},
    # 摸脸：眼镜格与口饰格；两样都戴时归口饰（口饰挡住嘴，比眼镜影响的动作多），眼镜状态因此一定没戴口饰
    "face": {
        "口饰": (["t_wear_in_mouse"], ["{TargetMouthDecoName}"]),
        "眼镜": (["t_wear_glass", "t_not_wear_in_mouse"], ["{TargetGlassesName}"]),
        "无服装": (["t_not_wear_glass", "t_not_wear_in_mouse"], []),
    },
}
CLOTH_CID_STEP = 100000
# 服装前提 -> (服装部位cid, 是否穿着)：前提都按交互对象这一格穿没穿东西判断（handle_premise_cloth），verify_paperdoll 按它给测试干员穿脱
CLOTH_PREMISE_SLOT = {
    "t_wear_hat": (0, True),
    "t_not_wear_hat": (0, False),
    "t_wear_glass": (1, True),
    "t_not_wear_glass": (1, False),
    "t_wear_in_mouse": (4, True),
    "t_not_wear_in_mouse": (4, False),
    "t_wear_gloves": (7, True),
    "t_not_wear_gloves": (7, False),
    "t_wear_socks": (10, True),
    "t_not_wear_socks": (10, False),
}
assert all(premise in CLOTH_PREMISE_SLOT for states in CLOTH_SPLIT.values() for premises, _items in states.values() for premise in premises)
# 各 cid 段（最大为部位素质差分的 6000 + 组数*100，目前 42 组到 10109）都在一个 CLOTH_CID_STEP 之内，加上服装状态的偏移后不会撞号
assert 6000 + len(PART_TRAIT_LIST) * 100 <= CLOTH_CID_STEP


def cloth_states(spec: dict) -> list:
    """该指令的服装状态列表：spec 没有 cloth_split 时为 [""]（不拆，文件名不带「@状态」）

    参数:
        spec (dict): 该指令的 spec
    返回:
        list: 状态名列表
    """
    kind = spec.get("cloth_split", "")
    if not kind:
        return [""]
    if kind not in CLOTH_SPLIT:
        raise ValueError(f"spec 的 cloth_split 为 {kind}，只能是 {'、'.join(CLOTH_SPLIT)}")
    return list(CLOTH_SPLIT[kind])


def cloth_of(spec: dict, state: str):
    """某服装状态的 (状态序号, 前提列表, 服装占位符列表)；不拆的指令（state 为空）返回 None

    参数:
        spec (dict): 该指令的 spec
        state (str): 服装状态名
    返回:
        tuple | None: (状态序号, 前提列表, 服装占位符列表)
    """
    if not state:
        return None
    states = CLOTH_SPLIT[spec["cloth_split"]]
    premises, items = states[state]
    return list(states).index(state), premises, items


def state_suffix(state: str) -> str:
    """服装状态在文件名里的后缀：「@状态」，不拆时为空"""
    return f"@{state}" if state else ""


def src_name(behavior: str, suffix: str, state: str = "") -> str:
    """文本源文件名：行为id + 单元后缀 + 服装状态后缀，如 touch_legs_无意识@有服装.txt"""
    return f"{behavior}{suffix}{state_suffix(state)}.txt"


def split_target(target: str) -> tuple:
    """把命令行的「行为id」或「行为id@服装状态」拆成 (行为id, 服装状态)；没写状态时状态为空"""
    behavior, _sep, state = target.partition("@")
    return behavior, state


LINE_MAX = 90

# 默认禁用词（spec.allow_words 可豁免其中的词，spec.forbidden 可追加）：
#   H 不预设地点、家具、时段与光线；不写破处与初次（另有专门文本）；不写避孕套与否；不写射精与内射那一下（射精文本由射精流程另外输出）
#   不写脚、鞋、袜（用户不要这类描写；足交、袜子交、鞋子交在 spec 里豁免）；不预设她穿裙子
DEFAULT_FORBIDDEN = [
    "床", "墙", "桌", "椅", "沙发", "办公", "早安", "晚安", "清晨", "深夜", "夜晚", "夜色", "晨光", "月光", "阳光",
    # 有意识差分第 1 批混进过 2 句「今晚」（2026-11-28）
    "今晚", "今夜", "整夜", "一整晚",
    # 枕头与天花板同样预设了床与室内（2026-11-28 去重改写时混进来过 8 句）；「枕着他的手臂」这类不含下列词的写法不受影响
    "枕头", "枕上", "软枕", "天花板",
    "初吻", "处女", "落红", "破瓜", "第一次", "初次",
    "避孕套", "套子", "无套", "生插", "内射",
    "射了", "射满", "灌满", "喷射", "射出来了", "射进了", "射在了", "射到了", "精液溅", "精液喷",
    "脚", "鞋", "袜", "裙",
]
# H 内外共用的猥亵指令（spec 的 non_h 为 true，如摸头、摸脸）另禁的词：非 H 时她只是被摸了一下，不写性器、插入、性交与高潮
#   （阴茎占位符同样不许用，见 check_text）；H 里的气氛照样可以写
NON_H_FORBIDDEN = ["肉棒", "阴茎", "性器", "小穴", "蜜穴", "肉穴", "插入", "抽插", "性交", "做爱", "高潮", "绝顶", "精液"]


def load_all_specs() -> dict:
    """读入 spec.json，返回 {行为id: spec 字典}

    返回:
        dict: 全部指令的 spec
    """
    with open(SPEC_FILE, encoding="utf-8") as f:
        return json.load(f)


def load_spec(behavior: str) -> dict:
    """读入某指令的 spec（spec.json 里该行为id的那一块），并叠加命令行 --add-extra / --add-forbidden 临时追加的项

    参数:
        behavior (str): 行为id
    返回:
        dict: 该指令生效的 spec；spec.json 里没有这个行为id时抛 KeyError
    """
    spec = load_all_specs()[behavior]
    # 只增不删：已在 spec 里的项不重复追加
    for key, values in (("extra", ADD_EXTRA), ("forbidden", ADD_FORBIDDEN)):
        spec[key] = spec.get(key, []) + [value for value in values if value not in spec.get(key, [])]
    return spec


def parse_text_file(path: str) -> dict:
    """解析文本源：`## <组> <段>` 开组，其后每行一条；返回 {(组, 段): [文本]}，组为档序号（int）或组名（str）"""
    groups = {}
    now_key = None
    with open(path, encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("## "):
                head = line[3:].split()
                assert len(head) == 2, (path, line)
                group_str, segment = head
                now_key = (int(group_str) if group_str.isdigit() else group_str, segment)
                assert now_key not in groups, (path, "组重复", now_key)
                groups[now_key] = []
                continue
            assert now_key is not None, (path, "组头之前有文本", line)
            groups[now_key].append(line)
    return groups


def placeholder_form(part: str, segment: str) -> str:
    """部位短词在某段的写法：A 段用长短词 {x}，B/C 段用短词 {x_s}"""
    return "{" + part + "}" if segment == "A" else "{" + part + "_s}"


def check_text(text: str, spec: dict, group, segment: str) -> list:
    """校验单条文本，返回问题列表；group 为档序号（int）或组名（str）"""
    errors = []
    penis = placeholder_form("penis", segment)
    main_list = [placeholder_form(part, segment) for part in spec.get("main", [])]
    extra_list = [placeholder_form(part, segment) for part in spec.get("extra", [])]
    item_list = list(spec.get("items", []))
    literal_list = list(spec.get("literals", []))
    if "," in text:
        errors.append("半角逗号")
    if len(text) > LINE_MAX:
        errors.append(f"过长{len(text)}")
    # H 内外共用的猥亵指令（spec 的 non_h 为 true）不写阴茎：非 H 时她只是被摸了一下
    non_h_flag = bool(spec.get("non_h", False))
    allowed = {"{Name}", "{TargetName}"} | ({penis} if not non_h_flag else set()) | set(main_list) | set(extra_list) | set(item_list)
    for placeholder in re.findall(r"\{[^{}]*\}", text):
        if placeholder not in allowed:
            errors.append(f"占位符{placeholder}不在本段允许范围")
    stripped = re.sub(r"\{[^{}]*\}", "", text)
    if "{" in stripped or "}" in stripped:
        errors.append("括号不配对")
    # 各段的主语：B1 博士主导、C1 博士的感受要有 {Name}；其余段要有 {TargetName}
    subject = "{Name}" if segment in ("B1", "C1") else "{TargetName}"
    if subject not in text:
        errors.append(f"缺{subject}")
    # 本指令的部位：主部位短词、服装占位符或字面部位词，至少出现其一
    part_flag = any(p in text for p in main_list + item_list) or any(word in stripped for word in literal_list)
    penis_flag = penis in text
    if segment.startswith("C"):
        if non_h_flag and not part_flag:
            errors.append(f"缺本指令部位（{'、'.join(main_list + item_list + literal_list)}）")
        elif not part_flag and not penis_flag:
            errors.append(f"缺{penis}与本指令部位")
    else:
        if not part_flag:
            errors.append(f"缺本指令部位（{'、'.join(main_list + item_list + literal_list)}）")
        if spec.get("penis_required", True) and not penis_flag:
            errors.append(f"缺{penis}")
    # 只有宠物·奴隶档与监禁(宠物或奴隶)称主人
    if group not in MASTER_GROUPS and "主人" in text:
        errors.append("非宠物·奴隶档称主人")
    allow_words = set(spec.get("allow_words", []))
    forbidden_words = [w for w in DEFAULT_FORBIDDEN if w not in allow_words] + list(spec.get("forbidden", []))
    if non_h_flag:
        forbidden_words += [w for w in NON_H_FORBIDDEN if w not in allow_words]
    for word in forbidden_words:
        if word in stripped:
            errors.append(f"禁用词{word}")
    # 有意识差分不许在部位占位符前加形容（短词本身已是「形容词+名词」，叠起来成了「湿热的湿润小嘴」）；
    #   已有的五档与无意识差分里有少量这种写法（约 0.25%）且已被认可，规则只管新写的有意识差分
    if group in CONSCIOUS_PREMISE or group in TIERED_VARIANT_PREMISE or group in PART_TRAIT_PREMISE:
        # 分档体控差分是新写的，另查发抖、僵直、半张这类状态形容（有意识差分已写完的 97 个指令不受影响）；
        #   部位素质差分再加查大小、粗细、长短这类尺寸形容（「丰满的{breast_s}」：尺寸放到占位符后面写）
        if group in PART_TRAIT_PREMISE:
            pattern = MODIFIER_BEFORE_PART_TRAIT
        elif group in TIERED_VARIANT_PREMISE:
            pattern = MODIFIER_BEFORE_PART_STRICT
        else:
            pattern = MODIFIER_BEFORE_PART
        match = pattern.search(text)
        if match:
            errors.append(f"部位占位符前加了修饰语（{match.group(0)}），改成「{{x_s}}被……」「{{x_s}}里……」之类，把形容放到别处")
    return errors


# 部位占位符前的常见形容（湿热的{mouth_s}、被撑开的{mouth}、紧绷的{vagina_s} 等）
MODIFIER_BEFORE_PART = re.compile(r"(湿|热|烫|紧|硬|软|滑|嫩|肿|敞|撑开|撑满|透|胀|绷|红|惊)的\{(?!Name\}|TargetName\})[a-z_]+\}")
# 分档体控差分另查的状态形容（发抖的{hands_s}、僵直的{mouth_s}、半张的{mouth_s}、低垂的{face_s}、陶醉的{face_s} 等）
MODIFIER_BEFORE_PART_STRICT = re.compile(r"(湿|热|烫|紧|硬|软|滑|嫩|肿|敞|撑开|撑满|透|胀|绷|红|惊|抖|颤|僵|直|垂|张|拒|醉|闭|白)的\{(?!Name\}|TargetName\})[a-z_]+\}")
# 部位素质差分另查的尺寸形容（丰满的{breast_s}、小巧的{feet_s}、粗大的{penis_s}、隆起的{womb}、平坦的{breast}、
#   沉甸甸的{breast_s}、高耸的{breast}、雪团般的{breast_s}、傲人的{breast} 等）；只看「的」前面一个字，查不全，其余靠自查与评审
#   「X人的」不按单字查（会误伤「两人的」），只查傲人、骇人、惊人三个词
MODIFIER_BEFORE_PART_TRAIT = re.compile(
    r"(湿|热|烫|紧|硬|软|滑|嫩|肿|敞|撑开|撑满|透|胀|绷|红|惊|抖|颤|僵|直|垂|张|拒|醉|闭|白"
    r"|大|小|巧|丰|满|圆|翘|平|坦|细|粗|长|短|厚|肥|硕|鼓|起|沉|胖|瘦|润|实|挺"
    r"|甸|耸|隆|壮|腴|皙|珑|伟|狞|般|称|感|盈|致|傲人|骇人|惊人)的\{(?!Name\}|TargetName\})[a-z_]+\}"
)

# 范例（帽子交）只供学结构与语气，不许照搬句子：去掉占位符后与范例任一句的相似度达到该值即判为照搬
REFERENCE_BEHAVIOR = "hat_job"
SIMILARITY_LIMIT = 0.75
_reference_cache = []


# 有意识差分的范例（用户认可的试点成品）：其他指令的有意识差分句子与它们的有意识差分句子相似度达到 SIMILARITY_LIMIT 即判为照搬
CONSCIOUS_REFERENCE_BEHAVIORS = ["blowjob", "normal_sex"]
_conscious_reference_cache = []


def conscious_reference_lines() -> list:
    """读入有意识差分范例的全部句子，返回 [(行为id, 去掉占位符的正文)]，只读一次"""
    if not _conscious_reference_cache:
        for behavior in CONSCIOUS_REFERENCE_BEHAVIORS:
            for suffix in CONSCIOUS_SUFFIXES:
                path = os.path.join(SRC_DIR, f"{behavior}{suffix}.txt")
                if os.path.exists(path):
                    for texts in parse_text_file(path).values():
                        _conscious_reference_cache.extend((behavior, strip_placeholders(text)) for text in texts)
    return _conscious_reference_cache


def strip_placeholders(text: str) -> str:
    """去掉占位符，只留正文用于比较相似度"""
    return re.sub(r"\{[^{}]*\}", "", text)


def reference_lines() -> list:
    """读入范例的全部文本（去掉占位符），只读一次"""
    if not _reference_cache:
        for file_name in (f"{REFERENCE_BEHAVIOR}.txt", f"{REFERENCE_BEHAVIOR}_无意识.txt"):
            path = os.path.join(SRC_DIR, file_name)
            if os.path.exists(path):
                for texts in parse_text_file(path).values():
                    _reference_cache.extend(strip_placeholders(text) for text in texts)
    return _reference_cache


def copied_from_reference(text: str) -> str:
    """返回与之过于相似的范例句（去掉占位符后的正文），没有则为空串"""
    import difflib

    body = strip_placeholders(text)
    matcher = difflib.SequenceMatcher(autojunk=False)
    matcher.set_seq2(body)
    for reference in reference_lines():
        matcher.set_seq1(reference)
        if matcher.real_quick_ratio() >= SIMILARITY_LIMIT and matcher.quick_ratio() >= SIMILARITY_LIMIT and matcher.ratio() >= SIMILARITY_LIMIT:
            return reference
    return ""


def group_name(group) -> str:
    """组在报错里的叫法：五档写成「第 N 档」，其余照组名"""
    return f"第 {group} 档" if isinstance(group, int) else f"{group}组"


def similar_body(text: str, bodies: list) -> tuple:
    """在 bodies（[(组, 去掉占位符的正文)]）里找与 text 相似度达到 SIMILARITY_LIMIT 的第一句

    参数:
        text (str): 待查的原句
        bodies (list): 比较对象
    返回:
        tuple: (组, 正文)；没有时为 (None, "")
    """
    import difflib

    matcher = difflib.SequenceMatcher(autojunk=False)
    matcher.set_seq2(strip_placeholders(text))
    for group, body in bodies:
        matcher.set_seq1(body)
        if matcher.real_quick_ratio() >= SIMILARITY_LIMIT and matcher.quick_ratio() >= SIMILARITY_LIMIT and matcher.ratio() >= SIMILARITY_LIMIT:
            return group, body
    return None, ""


def has_conscious(behavior: str) -> bool:
    """该指令是否已写了有意识差分（任一服装状态的四个文件里有任意一个存在就算；缺的那几个由校验报出，各状态要写齐同样的单元）"""
    states = cloth_states(load_all_specs()[behavior])
    return any(os.path.exists(os.path.join(SRC_DIR, src_name(behavior, suffix, state))) for suffix in CONSCIOUS_SUFFIXES for state in states)


def has_tiered(spec: dict) -> bool:
    """该指令的木头人与逆推是否按攻略程度分五档：spec 的 tiered_variants 为 true 时是
    （旧指令的 spec 没有这一项，仍是不分档的 8 种无意识差分；新指令的 spec 块要写上 "tiered_variants": true）

    参数:
        spec (dict): 该指令的 spec
    返回:
        bool: 是否分五档
    """
    return bool(spec.get("tiered_variants", False))


def has_part_traits(spec: dict) -> bool:
    """该指令是否写部位素质差分：spec 的 part_traits 为 true 时是（旧指令的 spec 没有这一项）

    参数:
        spec (dict): 该指令的 spec
    返回:
        bool: 是否写部位素质差分
    """
    return bool(spec.get("part_traits", False))


def part_trait_names(spec: dict) -> list:
    """该指令要写的部位素质：与主部位相关的各类素质，按 PART_TRAIT_CATEGORY 的顺序

    参数:
        spec (dict): 该指令的 spec
    返回:
        list: 素质名列表（spec 没开 part_traits 时也照规则算，由调用方决定用不用）
    """
    return [trait for category, traits in PART_TRAIT_CATEGORY.items() if PART_TRAIT_CATEGORY_RULE[category](spec) for trait in traits]


def part_trait_groups(spec: dict) -> list:
    """该指令要写的部位素质差分组：每种相关素质的有意识、无意识两组，按 PART_TRAIT_LIST 的顺序

    参数:
        spec (dict): 该指令的 spec
    返回:
        list: 组名列表，如 ["巨乳(有意识)", "巨乳(无意识)", ...]
    """
    traits = set(part_trait_names(spec))
    return [group for group, (trait, _mind) in PART_TRAIT_GROUP.items() if trait in traits]


def part_trait_docs(spec: dict) -> list:
    """该指令要写的部位素质及其前提文档，返回 [(素质名, 文档路径)]（路径相对仓库根目录）；每种素质各写有意识、无意识两组

    参数:
        spec (dict): 该指令的 spec
    返回:
        list: [(素质名, 文档路径)]
    """
    base_dir = ".github/skills/text_generation_for_instruction_code_generation/身体部位前提"
    return [(trait, f"{base_dir}/{PART_TRAIT_DOC_DIR[category]}/{trait}.md") for category, traits in PART_TRAIT_CATEGORY.items() if PART_TRAIT_CATEGORY_RULE[category](spec) for trait in traits]


def file_groups(suffix: str, spec: dict) -> list:
    """某个文本源应有的组：木头人与逆推分五档时，_无意识 里不再有不分档的这两种；_部位 只有与本指令主部位相关的素质

    参数:
        suffix (str): 文本源后缀
        spec (dict): 该指令的 spec（看 tiered_variants 与主部位）
    返回:
        list: 组列表
    """
    if suffix == "_无意识" and has_tiered(spec):
        return [group for group in FILE_GROUPS[suffix] if group not in TIERED_VARIANT_BASE]
    if suffix in TRAIT_SUFFIXES:
        return part_trait_groups(spec)
    return FILE_GROUPS[suffix]


def load_behavior(behavior: str, pack: str = "", state: str = "") -> tuple:
    """读入并校验某指令（某一种服装状态）的文本源；返回 (spec, {(组, 段): [文本]}, 问题列表, 是否有有意识差分)

    参数:
        behavior (str): 行为id
        pack (str): 只校验一个文本单元：base（五档与通用、无意识差分两个文件）、
            有意识差分的一个文件（场合 / 露出 / 隐奸 / 监禁）、分五档的体控差分的一个文件（木头人 / 逆推）
            或部位素质差分（部位）；为空时校验全部文本源。
            各单元由不同的写作代理同时写，各自只查自己那一份，免得被别人还没写完的文件报错
        state (str): 服装状态（spec 有 cloth_split 时必填，读带「@状态」的那一套文件；各状态互斥、不同池，分开校验）；不拆的指令为空
    返回:
        tuple: (spec, groups, errors, conscious_flag)；groups 含读入的全部组（包括只用来比较的五档与通用）
    """
    spec = load_spec(behavior)
    errors = []
    groups = {}
    states = cloth_states(spec)
    if state not in states:
        # 拆了服装状态的指令要带状态读，不拆的指令不能带状态
        expect = "、".join(f"{behavior}@{s}" for s in states) if states != [""] else behavior
        return spec, groups, [(behavior, "服装状态不对", f"{state or '（未写）'}，应为 {expect}")], has_conscious(behavior)
    cloth = cloth_of(spec, state)
    # 本状态的服装占位符算作本指令可用的服装占位符（check_text 按 spec 的 items 放行，也算本指令部位）
    if cloth:
        spec = dict(spec, items=list(spec.get("items", [])) + [item for item in cloth[2] if item not in spec.get("items", [])])
    conscious_flag = has_conscious(behavior)
    tiered_flag = has_tiered(spec)
    trait_flag = has_part_traits(spec)
    # 要校验的文件；只查某个差分文件时，另外读入五档与通用作比较（有意识差分、部位素质差分与它们清醒时同池抽取，分档体控差分与五档按同一套攻略程度分档）
    #   分五档的指令不带 --pack 校验时，_木头人 与 _逆推 必须都在；开了部位素质差分的指令同理必须有 _部位（旧指令的有意识差分仍按文件是否存在决定查不查）
    if pack == "base":
        check_suffixes = list(BASE_SUFFIXES)
    elif pack:
        check_suffixes = ["_" + pack]
    else:
        check_suffixes = BASE_SUFFIXES + (CONSCIOUS_SUFFIXES if conscious_flag else []) + (TIERED_SUFFIXES if tiered_flag else []) + (TRAIT_SUFFIXES if trait_flag else [])
    if "_" + pack in TIERED_SUFFIXES and not tiered_flag:
        errors.append((behavior, "spec 没有 \"tiered_variants\": true，这个指令的木头人与逆推不分档，写在 _无意识 里", pack))
    if "_" + pack in TRAIT_SUFFIXES and not trait_flag:
        errors.append((behavior, "spec 没有 \"part_traits\": true，这个指令不写部位素质差分", pack))
    if trait_flag and not part_trait_groups(spec):
        errors.append((behavior, "spec 开了 \"part_traits\": true，但主部位里没有臀（anal）、腿、胸、子宫、脚，也不要求阴茎，没有可写的部位素质差分", ""))
    load_suffixes = list(dict.fromkeys(check_suffixes + [""]))
    # 部位素质差分的有意识组与常规、各种方式、监禁的有意识差分同池，无意识组与各无意识差分、分档体控差分同池：
    #   只查 _部位 时也把已写好的这些文件读进来作比较（缺了不报）
    if any(suffix in TRAIT_SUFFIXES for suffix in check_suffixes):
        load_suffixes = list(dict.fromkeys(load_suffixes + TRAIT_POOL_SUFFIXES + TRAIT_POOL_UNCONSCIOUS_SUFFIXES))
    key_suffix = {}
    for suffix in load_suffixes:
        file_name = src_name(behavior, suffix, state)
        path = os.path.join(SRC_DIR, file_name)
        # 拆了服装状态的指令只读带「@状态」的文件：不带状态的同名文件多半是写错了文件名，不报就会被静默忽略
        if state and suffix in check_suffixes and os.path.exists(os.path.join(SRC_DIR, src_name(behavior, suffix))):
            errors.append((behavior, "拆了服装状态的指令不用不带状态的文本源，内容要写进带「@状态」的文件", src_name(behavior, suffix)))
        if not os.path.exists(path):
            if suffix in check_suffixes:
                errors.append((behavior, "缺文本源", file_name))
            continue
        for key, texts in parse_text_file(path).items():
            if key in groups:
                errors.append((behavior, "两个文本源里组重复", key))
            groups[key] = texts
            key_suffix[key] = suffix
    check_group_list = [group for suffix in check_suffixes for group in file_groups(suffix, spec)]
    expect_keys = {(group, segment) for group in check_group_list for segment in group_segments(group)}
    checked_keys = {key for key, suffix in key_suffix.items() if suffix in check_suffixes}
    missing = sorted(expect_keys - checked_keys, key=str)
    # 写在错的文件里的组（例如把浴室写进了露出那份）也算不认识
    extra = sorted(checked_keys - expect_keys, key=str)
    if missing:
        errors.append((behavior, "缺组", missing))
    if extra:
        errors.append((behavior, "多出不认识的组", extra))
    for segment in SEGMENT_LIST:
        tier_bodies = [(tier, strip_placeholders(text)) for tier in range(5) for text in groups.get((tier, segment), [])]
        general_bodies = [(GENERAL_GROUP, strip_placeholders(text)) for text in groups.get((GENERAL_GROUP, segment), [])]
        # 通用组与五档在清醒时同池抽取：同一段里通用句与任一档的句子不能骨架雷同
        if "" in check_suffixes:
            for text in groups.get((GENERAL_GROUP, segment), []):
                tier, body = similar_body(text, tier_bodies)
                if body:
                    errors.append((behavior, (GENERAL_GROUP, segment), [f"通用句与第 {tier} 档的句子过于相似（{body}），两者清醒时同池抽取，请换一种写法"], text))
        for suffix in check_suffixes:
            if suffix not in CONSCIOUS_SUFFIXES and suffix not in TIERED_SUFFIXES and suffix not in TRAIT_SUFFIXES:
                continue
            for group in FILE_GROUPS[suffix]:
                # 有意识差分与五档、通用清醒时同池抽取（监禁替换的是五档，但也不该与五档的句子雷同）
                # 部位素质差分的有意识组同样与五档、通用、有意识差分同池抽取，不许在五档的句子上套几个尺寸的词；
                #   无意识组与无意识差分、分档体控差分同池，也不许套用五档的句子
                # 分档体控差分不与五档同池，但按同一套攻略程度分档，不许在五档的句子上套几个体控的词
                # 同一个文件里的其他组同理：句子骨架要换着写（分档体控差分的五档之间、同一类素质的各组之间、
                #   同一种素质的有意识与无意识两组之间要写出差别）
                sibling_bodies = [(other, strip_placeholders(text)) for other in FILE_GROUPS[suffix] if other != group for text in groups.get((other, segment), [])]
                general_flag = suffix in CONSCIOUS_SUFFIXES or group in TRAIT_CONSCIOUS_GROUPS
                compare_bodies = tier_bodies + (general_bodies if general_flag else []) + sibling_bodies
                if suffix in TRAIT_SUFFIXES:
                    pool = TRAIT_POOL_CONSCIOUS if group in TRAIT_CONSCIOUS_GROUPS else TRAIT_POOL_UNCONSCIOUS
                    compare_bodies += [(other, strip_placeholders(text)) for other in pool for text in groups.get((other, segment), [])]
                if suffix in CONSCIOUS_SUFFIXES:
                    hint = "写出本组的方式特有的内容"
                elif suffix in TRAIT_SUFFIXES:
                    hint = "写出本组的素质特有的内容"
                else:
                    hint = "写出本组的体控状态与这一档特有的心态"
                for text in groups.get((group, segment), []):
                    other, body = similar_body(text, compare_bodies)
                    if body:
                        errors.append((behavior, (group, segment), [f"与{group_name(other)}的句子过于相似（{body}），请换一种写法，{hint}"], text))
    # 只用来比较的组先登记进 seen，被校验的句子与它们完全相同时报重复
    seen = {text for key, texts in groups.items() if key not in checked_keys for text in texts}
    for key, texts in groups.items():
        if key not in checked_keys:
            continue
        if len(texts) != TEXTS_PER_GROUP:
            errors.append((behavior, key, f"条数{len(texts)}，应为{TEXTS_PER_GROUP}"))
        for text in texts:
            problem = check_text(text, spec, key[0], key[1]) if key in expect_keys else []
            if text in seen:
                problem.append("与本指令其他条重复")
            if behavior != REFERENCE_BEHAVIOR:
                reference = copied_from_reference(text)
                if reference:
                    problem.append(f"与范例帽子交的句子过于相似（{reference}），照搬了句子骨架，请换一种写法")
            # 有意识差分另查是否照搬了有意识差分范例（试点成品）
            if key[0] in CONSCIOUS_PREMISE and behavior not in CONSCIOUS_REFERENCE_BEHAVIORS:
                reference_behavior, reference = similar_body(text, conscious_reference_lines())
                if reference:
                    problem.append(f"与有意识差分范例 {reference_behavior} 的句子过于相似（{reference}），照搬了句子骨架，请按本指令的动作换一种写法")
            seen.add(text)
            if problem:
                errors.append((behavior, key, problem, text))
    return spec, groups, errors, conscious_flag


def group_cid_premise(group, index: int, conscious_flag: bool = False, trait_flag: bool = False, cloth=None) -> tuple:
    """取某组某条的 cid 数值与前提

    参数:
        group: 档序号（int）或组名（str）
        index (int): 组内序号
        conscious_flag (bool): 该指令是否写了有意识差分；是时五档加上「对方没被监禁」（被监禁时由监禁差分替换五档），
            并用固定权重保持五档原有的权重
        trait_flag (bool): 该指令是否写了部位素质差分；是时无意识差分与分档体控差分加上固定权重 UNCONSCIOUS_WEIGHT，
            与部位素质的无意识组（权重 1）混抽时部位素质合计约占 1/5
        cloth (tuple | None): 服装状态 cloth_of 的返回值 (状态序号, 前提列表, 服装占位符列表)；不拆的指令为 None
    返回:
        tuple: (cid 数值, 前提)
    """
    cid, premise = base_cid_premise(group, index, conscious_flag, trait_flag)
    if cloth is None:
        return cid, premise
    state_index, cloth_premises, _items = cloth
    # 原本按前提个数计权重的行（纸娃娃按「每个通过的前提记 1」求和）补上等值的固定权重，加进来的服装前提才不会把它抬高
    weight_part = "" if "CVP_A2_Weight|0_E_" in premise else f"&{fixed_weight(len(premise.split('&')))}"
    return cid + CLOTH_CID_STEP * (state_index + 1), f"{premise}&{'&'.join(cloth_premises)}{weight_part}"


def base_cid_premise(group, index: int, conscious_flag: bool = False, trait_flag: bool = False) -> tuple:
    """取某组某条不计服装状态时的 cid 数值与前提（参数见 group_cid_premise）"""
    if isinstance(group, int):
        if conscious_flag:
            return 1000 + group * 100 + index, f"{TIER_PREMISE[group]}&t_unconscious_flag_0&t_imprisonment_0&{fixed_weight(TIER_WEIGHT[group])}"
        return 1000 + group * 100 + index, f"{TIER_PREMISE[group]}&t_unconscious_flag_0"
    if group == GENERAL_GROUP:
        return 1500 + index, f"t_unconscious_flag_0"
    # 写了部位素质差分时无意识一侧的差分统一加的固定权重
    unconscious_weight = f"&{fixed_weight(UNCONSCIOUS_WEIGHT)}" if trait_flag else ""
    if group in VARIANT_PREMISE:
        return 2000 + VARIANT_LIST.index(group) * 100 + index, f"{VARIANT_PREMISE[group]}{unconscious_weight}"
    if group in TIERED_VARIANT_PREMISE:
        return 5000 + TIERED_VARIANT_LIST.index(group) * 100 + index, f"{TIERED_VARIANT_PREMISE[group]}{unconscious_weight}"
    if group in PART_TRAIT_PREMISE:
        return 6000 + PART_TRAIT_LIST.index(group) * 100 + index, PART_TRAIT_PREMISE[group]
    return 3000 + CONSCIOUS_LIST.index(group) * 100 + index, CONSCIOUS_PREMISE[group]


def build_csv(type_id: str, rows: list, conscious_flag: bool = False, trait_flag: bool = False) -> str:
    """拼出整份 CSV 文本；rows 为 [(组, 序号, 文本)] 或 [(组, 序号, 文本, 服装状态 cloth_of)]，各组之间空一行；
    conscious_flag、trait_flag 与服装状态见 group_cid_premise"""
    out = HEADER
    last_group = None
    for row in rows:
        group, index, text = row[:3]
        cloth = row[3] if len(row) > 3 else None
        # 换组或换服装状态时空一行
        group_key = (group, cloth[0] if cloth else None)
        if group_key != last_group:
            out += "\r\n"
            last_group = group_key
        cid, premise = group_cid_premise(group, index, conscious_flag, trait_flag, cloth)
        out += f"{cid},{type_id},0,{premise},{text}\r\n"
    return out


if __name__ == "__main__":
    # 命令行的目标：行为id，或「行为id@服装状态」（只查这一种服装状态）
    target_list = [arg for arg in sys.argv[2:] if not arg.startswith("--")]
    if "--all" in sys.argv:
        # 有文本源的指令：不拆的看 src/<行为id>.txt，拆了服装状态的看任一状态的 src/<行为id>@<状态>.txt
        target_list = sorted(
            behavior
            for behavior, spec in load_all_specs().items()
            if any(os.path.exists(os.path.join(SRC_DIR, src_name(behavior, "", state))) for state in cloth_states(spec))
        )
    # 临时追加的规则只对单个行为有意义，混在多个行为或 --all 里容易把一个指令的豁免带给别的指令
    if (ADD_EXTRA or ADD_FORBIDDEN) and len(target_list) != 1:
        print("--add-extra / --add-forbidden 只能配合单个行为id使用")
        sys.exit(1)
    # 只看规则：打印所列行为生效的 spec 块（含临时追加项）后退出
    if "--show-spec" in sys.argv:
        for target in target_list:
            behavior, _state = split_target(target)
            spec = load_spec(behavior)
            print(json.dumps({behavior: spec}, ensure_ascii=False, indent=2))
            # 服装差分：每个文本单元按服装状态各写一份，列出各状态的前提、可用的服装占位符与文件名
            if spec.get("cloth_split"):
                print(f"{behavior} 拆服装状态（cloth_split={spec['cloth_split']}，写作指南 3.6）：下面每个文本单元按以下 {len(cloth_states(spec))} 种状态各写一份，文件名在单元后缀之后加「@状态」")
                for state in cloth_states(spec):
                    _index, premises, items = cloth_of(spec, state)
                    print(f"  {state}：前提 {'&'.join(premises)}；可用服装占位符 {'、'.join(items) or '无'}；如 src/{src_name(behavior, '', state)}、src/{src_name(behavior, '_无意识', state)}；校验目标写 {behavior}@{state}")
            # 部位素质差分要写哪几组由主部位推出来，spec 里看不到，这里直接列出
            if has_part_traits(spec):
                trait_files = "、".join(f"src/{src_name(behavior, '_部位', state)}" for state in cloth_states(spec))
                print(f"{behavior} 的部位素质差分（{trait_files}）要写这 {len(part_trait_names(spec))} 种素质，每种分有意识、无意识两组，共 {len(part_trait_groups(spec))} 组：")
                for trait, doc in part_trait_docs(spec):
                    print(f"  {trait}(有意识)、{trait}(无意识)：{doc}")
        sys.exit(0)
    # 只校验某一个文本单元（写作代理用）；不能用来生成 CSV
    pack = next((arg[len("--pack=") :] for arg in sys.argv if arg.startswith("--pack=")), "")
    pack_list = ["base"] + [suffix[1:] for suffix in CONSCIOUS_SUFFIXES + TIERED_SUFFIXES + TRAIT_SUFFIXES]
    if pack and (pack not in pack_list or not CHECK_ONLY or len(target_list) != 1):
        print(f"--pack 只能配合 --check 与单个行为id使用，取值为 {'、'.join(pack_list)}")
        sys.exit(1)
    # 只查一种服装状态也只能校验：生成 CSV 要把全部状态拼进同一份文件，漏一种就会把它从游戏里删掉
    if any(split_target(target)[1] for target in target_list) and not CHECK_ONLY:
        print("「行为id@服装状态」只能配合 --check 使用；生成 CSV 时只写行为id，全部服装状态一起生成")
        sys.exit(1)
    all_errors = []
    outputs = {}
    for target in target_list:
        behavior, only_state = split_target(target)
        spec = load_spec(behavior)
        try:
            state_list = [only_state] if only_state else cloth_states(spec)
        except ValueError as error:
            all_errors.append((behavior, str(error)))
            print(behavior, "问题 1 处")
            continue
        rows_by_segment = {segment: [] for segment in SEGMENT_LIST}
        conscious_flag = False
        for state in state_list:
            _spec, groups, errors, conscious_flag = load_behavior(behavior, pack, state)
            all_errors += errors
            if pack == "base":
                counted_groups = FILE_GROUPS[""] + FILE_GROUPS["_无意识"]
            else:
                counted_groups = file_groups("_" + pack, spec) if pack else GROUP_LIST
            counts = {segment: sum(len(groups.get((group, segment), [])) for group in counted_groups) for segment in SEGMENT_LIST}
            print(f"{behavior}{state_suffix(state)}", counts, f"问题 {len(errors)} 处")
            # 先算好全部内容，全部校验通过后再写文件；各服装状态依次拼进同一份 CSV
            cloth = cloth_of(spec, state) if state in cloth_states(spec) else None
            for segment in SEGMENT_LIST:
                rows_by_segment[segment] += [(group, i, text, cloth) for group in GROUP_LIST for i, text in enumerate(groups.get((group, segment), []))]
        for segment in SEGMENT_LIST:
            rel_path = f"action_{segment}/{spec['dir']}/{behavior}_{segment}.csv"
            outputs[rel_path] = build_csv(f"action_part_{behavior}_{segment[0]}", rows_by_segment[segment], conscious_flag, has_part_traits(spec))
    for error in all_errors[:200]:
        print(error)
    if len(all_errors) > 200:
        print(f"……另有 {len(all_errors) - 200} 处未列出")
    print(f"问题 {len(all_errors)} 处")
    if all_errors:
        sys.exit(1)
    if CHECK_ONLY:
        sys.exit(0)
    for rel_path, content in outputs.items():
        path = os.path.join(ROOT, "data", "talk_common", rel_path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(content)
        print(rel_path)
