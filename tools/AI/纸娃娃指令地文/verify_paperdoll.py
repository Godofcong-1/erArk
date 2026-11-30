# -*- coding: UTF-8 -*-
"""在无头游戏里核对 H 指令纸娃娃地文：五档 + 通用、各无意识差分、各有意识差分、部位素质差分各自只在对应状态命中、权重桶符合设计，整段展开无残留占位符

用法（buildconfig 之后，在仓库根目录运行）:
    .conda\\python.exe tools/AI/纸娃娃指令地文/verify_paperdoll.py <行为id>... [--samples]
    --all       核对 spec.json 里全部已生成 CSV 的行为
    --samples   每个行为每组打印一段展开样本
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.getcwd(), "tools", "tests"))
from headless_base import *  # noqa: F401,F403
import headless_base  # 下划线开头的场景登记函数不随 * 导入
from Script.Design import talk
from Script.System.Education_System import education_constant

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.argv = [sys.argv[0], os.getcwd()] + sys.argv[1:]
import gen_paperdoll  # noqa: E402

SHOW_SAMPLES = "--samples" in sys.argv
behavior_list = [arg for arg in sys.argv[2:] if not arg.startswith("--")]
if "--all" in sys.argv:
    behavior_list = sorted(game_config.config_talk_common_action_part_type_set & set(gen_paperdoll.load_all_specs()))

npc = make_character(1, "测试干员")
player = cache.character_data[0]
player.target_character_id = 1
player.position = list(npc.position)
# 尾交、蹭角、蹭耳朵需要的素质（兽尾 / 兽角 / 兽耳）
for talent_id in (111, 112, 113):
    npc.talent[talent_id] = 1
# 每个服装部位穿上一件（取模板里该部位第一件不叫「无」的衣物），服装占位符才不会落到兜底文本
for cloth_id, cloth_data in sorted(game_config.config_clothing_tem.items()):
    if cloth_data.clothing_type not in npc.cloth.cloth_wear or not npc.cloth.cloth_wear[cloth_data.clothing_type]:
        if cloth_data.name != "无":
            npc.cloth.cloth_wear[cloth_data.clothing_type] = [cloth_id]
# 默认穿戴的备份：服装差分（spec 的 cloth_split）按状态穿脱某一格，核对完一种状态再还原
DEFAULT_CLOTH = {slot: list(cloth_list) for slot, cloth_list in npc.cloth.cloth_wear.items()}
# 正在核对的服装状态（gen_paperdoll.cloth_of 的返回值）；不拆的指令为 None。expect_cids 按它给 cid 加上状态的偏移
current_cloth = None


def set_cloth_state(spec, state):
    """按服装状态给测试干员穿脱对应的服装部位（穿上时用默认那件），并记下当前状态；state 为空时只还原默认穿戴

    参数:
        spec (dict): 该指令的 spec
        state (str): 服装状态名，空串表示不拆
    """
    global current_cloth
    for slot, cloth_list in DEFAULT_CLOTH.items():
        npc.cloth.cloth_wear[slot] = list(cloth_list)
    current_cloth = gen_paperdoll.cloth_of(spec, state)
    if current_cloth is None:
        return
    for premise in current_cloth[1]:
        slot, worn = gen_paperdoll.CLOTH_PREMISE_SLOT[premise]
        check(f"服装部位 {slot} 有可穿的衣物（{premise}）", not worn or bool(DEFAULT_CLOTH.get(slot)))
        npc.cloth.cloth_wear[slot] = list(DEFAULT_CLOTH.get(slot, [])) if worn else []

TIER_CASES = [(None, 0), (201, 1), (202, 1), (203, 2), (204, 2), (211, 3), (212, 3), (213, 4), (214, 4)]
FALL_TALENTS = [201, 202, 203, 204, 211, 212, 213, 214]
TIER_NAME = ["未陷落", "思慕·恋慕", "恋人·爱侣", "屈从·驯服", "宠物·奴隶"]
# 无意识差分: (unconscious_h, 是否装睡, 体控模式)
VARIANT_STATE = {
    "睡奸": (1, False, ""),
    "装睡": (1, True, ""),
    "醉酒": (2, False, ""),
    "时停": (3, False, ""),
    "平然": (4, False, ""),
    "空气": (5, False, ""),
    "木头人": (6, False, "blockhead"),
    "逆推": (6, False, "active_h"),
}
SEGMENT_FILES = {"A": ["A"], "B": ["B1", "B2"], "C": ["C1", "C2"]}
# 有意识差分里 13 种「方式」的状态（常规与监禁另外处理）：每项为设置函数，参数 on 为 True 时开启、False 时还原
MODE_STATE = {
    "对方主动H": lambda on: setattr(npc.h_state, "npc_active_h", on),
    "爱情旅馆": lambda on: setattr(player.h_state, "h_in_love_hotel", on),
    "浴室": lambda on: setattr(player.h_state, "h_in_bathroom", on),
    "群交(低露出)": lambda on: set_group_sex(on, 0),
    "群交(高露出)": lambda on: set_group_sex(on, 5),
    "无人室内露出": lambda on: set_exhibitionism(1 if on else 0),
    "无人室外露出": lambda on: set_exhibitionism(2 if on else 0),
    "人前露出": lambda on: set_exhibitionism(3 if on else 0),
    "无意识人前露出": lambda on: set_exhibitionism(4 if on else 0),
    "双不隐奸": lambda on: set_hidden(1 if on else 0),
    "女隐奸": lambda on: set_hidden(2 if on else 0),
    "男隐奸": lambda on: set_hidden(3 if on else 0),
    "双隐奸": lambda on: set_hidden(4 if on else 0),
}
# 监禁差分与五档的对应：监禁时替换五档
PRISON_GROUP = ["监禁(陌生)", "监禁(思慕或恋慕)", "监禁(恋人或爱侣)", "监禁(屈从或驯服)", "监禁(宠物或奴隶)"]
assert sorted(list(MODE_STATE) + PRISON_GROUP + ["常规"]) == sorted(gen_paperdoll.CONSCIOUS_LIST)
# 隐奸前提要求场景里有一个不在隐奸中的清醒旁人（隐奸开始时玩家与交互对象都会标上同一个模式，见 hidden_sex_panel）
bystander = make_character(2, "旁观干员", position=npc.position)
headless_base._scene_list_add(headless_base.scene_str(player.position), 0)


def trait_state(premise):
    """把部位素质的前提拆成 (种类, 值)：CVP_A2_T|<素质id>_E_1 为交互对象的素质，jj_<n> 为玩家的阴茎大小"""
    if premise.startswith("jj_"):
        return "jj", int(premise[3:])
    assert premise.startswith("CVP_A2_T|") and premise.endswith("_E_1"), premise
    return "talent", int(premise[len("CVP_A2_T|") : -len("_E_1")])


# 部位素质差分：组名 -> (种类, 值)。独立于 gen_paperdoll 硬编码（对照 data/csv/Talent.csv 与 JJ.csv），
#   免得 gen 里把素质 id 写错时，核对照着错的 id 开关、照样通过
TRAIT_STATE = {
    "小臀": ("talent", 126),
    "普臀": ("talent", 127),
    "巨臀": ("talent", 128),
    "细腿": ("talent", 129),
    "肉腿": ("talent", 130),
    "绝壁": ("talent", 121),
    "贫乳": ("talent", 122),
    "普乳": ("talent", 123),
    "巨乳": ("talent", 124),
    "爆乳": ("talent", 125),
    "泌乳": ("talent", 27),
    "未初潮": ("talent", 6),
    "刚受精怀孕": ("talent", 20),
    "妊娠中期": ("talent", 21),
    "育儿期": ("talent", 24),
    "小足": ("talent", 131),
    "长足": ("talent", 132),
    "短小": ("jj", 0),
    "普通": ("jj", 1),
    "粗大": ("jj", 2),
    "巨根": ("jj", 3),
}
TRAIT_TALENTS = [value for kind, value in TRAIT_STATE.values() if kind == "talent"]
# 让所有阴茎素质前提都不成立的阴茎大小（jj_0～jj_3 都不等于它）
NO_JJ_SIZE = -1


def set_trait(trait, on):
    """开关一种部位素质：素质类设交互对象的素质，阴茎类设玩家的阴茎大小（关闭时设成哪一档都不是）"""
    kind, value = TRAIT_STATE[trait]
    if kind == "talent":
        npc.talent[value] = 1 if on else 0
    else:
        player.pl_ability.jj_size = value if on else NO_JJ_SIZE


def clear_traits():
    """关掉全部部位素质（测试干员默认带着绝壁素质，玩家默认阴茎大小为普通）"""
    for talent_id in TRAIT_TALENTS:
        npc.talent[talent_id] = 0
    player.pl_ability.jj_size = NO_JJ_SIZE


def set_group_sex(on, exhibition_ability):
    """开关群交模式，并设交互对象的露出能力（群交低露出 / 高露出以 4 为界）"""
    cache.group_sex_mode = on
    npc.ability[34] = exhibition_ability if on else 0


def set_exhibitionism(mode):
    """设置玩家与交互对象的露出模式（游戏里两人同时标上）"""
    player.sp_flag.exhibitionism_sex_mode = mode
    npc.sp_flag.exhibitionism_sex_mode = mode


def set_hidden(mode):
    """设置玩家与交互对象的隐奸模式（游戏里两人同时标上）"""
    player.sp_flag.hidden_sex_mode = mode
    npc.sp_flag.hidden_sex_mode = mode


def set_fall(talent_id):
    """只保留指定的一个陷落素质"""
    for tid in FALL_TALENTS:
        npc.talent[tid] = 0
    if talent_id:
        npc.talent[talent_id] = 1


def set_variant(unconscious_h, pretend_sleep, hypnosis_mode):
    """设置交互对象的无意识状态"""
    npc.sp_flag.unconscious_h = unconscious_h
    npc.h_state.pretend_sleep = pretend_sleep
    npc.hypnosis.blockhead = hypnosis_mode == "blockhead"
    npc.hypnosis.active_h = hypnosis_mode == "active_h"


def hit_weights(behavior, part):
    """以玩家为主体求某段候选，返回 {命中的cid: 权重}"""
    with talk.player_target_as(1):
        data, _cache = talk.get_talk_common_weight_data(game_config.config_talk_common_cid_list_by_part[behavior][part], {})
    return {c: weight for weight, cids in data.items() for c in cids}


def hit_cids(behavior, part):
    """以玩家为主体求某段候选，返回命中的cid集合"""
    return set(hit_weights(behavior, part))


def group_weight(behavior, part, group, weights):
    """某组在某段命中的权重集合（正常应只有一个值）"""
    return {weights[cid] for cid in expect_cids(behavior, part, [group]) if cid in weights}


def check_conscious(behavior, conscious_flag, samples):
    """核对有意识差分：常规、13 种方式、5 种监禁各自只在对应状态命中，并且权重桶符合设计

    参数:
        behavior (str): 行为id
        conscious_flag (bool): 该指令是否写了有意识差分；没写时只核对监禁状态下五档照常命中（旧行为不变）
        samples (list): 展开样本 [(状态名, 文本)]，原地追加
    """
    set_variant(0, False, "")
    if not conscious_flag:
        npc.sp_flag.imprisonment = 1
        set_fall(None)
        check(f"{behavior} 没有有意识差分时监禁照常出五档", hit_cids(behavior, "A") == expect_cids(behavior, "A", [0, gen_paperdoll.GENERAL_GROUP]))
        npc.sp_flag.imprisonment = 0
        return
    # 13 种方式：生效时命中本档 + 通用 + 该方式（常规不命中），方式的权重固定为 MODE_WEIGHT
    for name, setter in MODE_STATE.items():
        setter(True)
        for talent_id, tier in ((None, 0), (201, 1), (213, 4)):
            set_fall(talent_id)
            for part in ("A", "B", "C"):
                weights = hit_weights(behavior, part)
                check(f"{behavior} {name} 档{tier} {part}段", set(weights) == expect_cids(behavior, part, [tier, gen_paperdoll.GENERAL_GROUP, name]), sorted(weights)[:3])
                check(f"{behavior} {name} 档{tier} {part}段 权重", group_weight(behavior, part, name, weights) == {gen_paperdoll.MODE_WEIGHT}, group_weight(behavior, part, name, weights))
        for _ in range(3):
            text = expand(behavior)
            check(f"{behavior} {name} 整段展开", "{" not in text and "}" not in text and len([x for x in text.split("\n") if x]) == 3, repr(text))
        samples.append((name, text))
        setter(False)
    # 监禁：五档不出，命中通用 + 对应的监禁差分，权重与五档原来相同
    npc.sp_flag.imprisonment = 1
    for talent_id, tier in TIER_CASES:
        set_fall(talent_id)
        name = PRISON_GROUP[tier]
        for part in ("A", "B", "C"):
            weights = hit_weights(behavior, part)
            check(f"{behavior} 监禁 素质{talent_id} {part}段", set(weights) == expect_cids(behavior, part, [name, gen_paperdoll.GENERAL_GROUP]), sorted(weights)[:3])
            check(f"{behavior} {name} {part}段 权重", group_weight(behavior, part, name, weights) == {gen_paperdoll.TIER_WEIGHT[tier]}, group_weight(behavior, part, name, weights))
        for _ in range(3):
            text = expand(behavior)
            check(f"{behavior} {name} 整段展开", "{" not in text and "}" not in text and len([x for x in text.split("\n") if x]) == 3, repr(text))
        samples.append((name, text))
    npc.sp_flag.imprisonment = 0
    # 无意识状态下有意识差分一律不出（各方式开着时也一样）
    set_fall(None)
    for name in ("睡奸", "平然"):
        set_variant(*VARIANT_STATE[name])
        set_hidden(4)
        check(f"{behavior} {name}+双隐奸 只出无意识差分", hit_cids(behavior, "B") == expect_cids(behavior, "B", [name]))
        set_hidden(0)
    set_variant(0, False, "")


def check_part_traits(behavior, conscious_flag, samples):
    """核对部位素质差分：每种素质的有意识组只在她清醒时、无意识组只在任意一种无意识状态下命中，且只在该素质开着时命中，权重固定

    参数:
        behavior (str): 行为id
        conscious_flag (bool): 该指令是否写了有意识差分（私下独处时另外命中常规，被监禁时由监禁差分替换五档）
        samples (list): 展开样本 [(状态名, 文本)]，原地追加
    """
    set_variant(0, False, "")
    clear_traits()
    spec = gen_paperdoll.load_spec(behavior)
    tiered_flag = gen_paperdoll.has_tiered(spec)
    private_groups = [gen_paperdoll.GENERAL_GROUP] + (["常规"] if conscious_flag else [])
    for trait in gen_paperdoll.part_trait_names(spec):
        conscious_group = f"{trait}(有意识)"
        unconscious_group = f"{trait}(无意识)"
        set_trait(trait, True)
        # 有意识组：未陷落、思慕或恋慕、恋人或爱侣三档私下独处时都与本档、通用同时命中，权重固定为 TRAIT_WEIGHT
        for talent_id, tier in ((None, 0), (201, 1), (203, 2)):
            set_fall(talent_id)
            for part in ("A", "B", "C"):
                weights = hit_weights(behavior, part)
                expect = expect_cids(behavior, part, [tier] + private_groups + [conscious_group])
                check(f"{behavior} {conscious_group} 档{tier} {part}段", set(weights) == expect, sorted(set(weights) ^ expect)[:3])
                check(f"{behavior} {conscious_group} 档{tier} {part}段 权重", group_weight(behavior, part, conscious_group, weights) == {gen_paperdoll.TRAIT_WEIGHT}, group_weight(behavior, part, conscious_group, weights))
            for _ in range(3):
                text = expand(behavior)
                check(f"{behavior} {conscious_group} 档{tier} 整段展开", "{" not in text and "}" not in text and len([x for x in text.split("\n") if x]) == 3, repr(text))
        samples.append((conscious_group, text))
        set_fall(None)
        if conscious_flag:
            # 有意识差分的方式开着时照样命中（与方式、本档、通用混抽）
            MODE_STATE["浴室"](True)
            hit = hit_cids(behavior, "B")
            expect = expect_cids(behavior, "B", [0, gen_paperdoll.GENERAL_GROUP, "浴室", conscious_group])
            check(f"{behavior} {conscious_group} 浴室时命中", hit == expect, sorted(hit ^ expect)[:3])
            MODE_STATE["浴室"](False)
            # 被监禁时照样命中（与监禁差分、通用混抽）
            npc.sp_flag.imprisonment = 1
            hit = hit_cids(behavior, "B")
            expect = expect_cids(behavior, "B", [PRISON_GROUP[0], gen_paperdoll.GENERAL_GROUP, conscious_group])
            check(f"{behavior} {conscious_group} 监禁时命中", hit == expect, sorted(hit ^ expect)[:3])
            npc.sp_flag.imprisonment = 0
        # 无意识组：任意一种无意识状态下都与该状态的差分同时命中，差分固定权重 UNCONSCIOUS_WEIGHT、部位素质固定权重 TRAIT_WEIGHT；有意识组不出
        for name, state in VARIANT_STATE.items():
            set_variant(*state)
            variant_group = f"{name}({gen_paperdoll.TIER_GROUP_NAME[0]})" if tiered_flag and name in gen_paperdoll.TIERED_VARIANT_BASE else name
            for part in ("A", "B", "C"):
                weights = hit_weights(behavior, part)
                expect = expect_cids(behavior, part, [variant_group, unconscious_group])
                check(f"{behavior} {unconscious_group} {name} {part}段", set(weights) == expect, sorted(set(weights) ^ expect)[:3])
                check(f"{behavior} {unconscious_group} {name} {part}段 差分权重", group_weight(behavior, part, variant_group, weights) == {gen_paperdoll.UNCONSCIOUS_WEIGHT}, group_weight(behavior, part, variant_group, weights))
                check(f"{behavior} {unconscious_group} {name} {part}段 权重", group_weight(behavior, part, unconscious_group, weights) == {gen_paperdoll.TRAIT_WEIGHT}, group_weight(behavior, part, unconscious_group, weights))
            text = expand(behavior)
            check(f"{behavior} {unconscious_group} {name} 整段展开", "{" not in text and "}" not in text and len([x for x in text.split("\n") if x]) == 3, repr(text))
        samples.append((unconscious_group, text))
        # 没有对应无意识差分的状态（心控）只出部位素质的无意识组
        set_variant(7, False, "")
        hit = hit_cids(behavior, "B")
        expect = expect_cids(behavior, "B", [unconscious_group])
        check(f"{behavior} {unconscious_group} 心控时只出无意识组", hit == expect, sorted(hit ^ expect)[:3])
        set_variant(0, False, "")
        set_trait(trait, False)
    clear_traits()


def expect_cids(behavior, part, group_list):
    """若干组在某段应命中的cid集合（只算该组写了的段：部位素质差分的无意识组没有 B2、C2；拆了服装状态的指令按当前状态加 cid 偏移）"""
    result = set()
    for group in group_list:
        cid_value, _premise = gen_paperdoll.group_cid_premise(group, 0, cloth=current_cloth)
        for suffix in SEGMENT_FILES[part]:
            if suffix not in gen_paperdoll.group_segments(group):
                continue
            result |= {f"{behavior}_{suffix}{cid_value + i}" for i in range(gen_paperdoll.TEXTS_PER_GROUP)}
    return result


def expand(behavior):
    """以玩家为说话者整段展开一次"""
    return talk.code_text_to_draw_text("{" + behavior + "}", 0, True)


def check_behavior(behavior, samples):
    """核对一个指令（拆了服装状态时为当前这一种状态）的全部组：五档、无意识差分、有意识差分、部位素质差分

    参数:
        behavior (str): 行为id
        samples (list): 展开样本 [(状态名, 文本)]，原地追加
    """
    set_variant(0, False, "")
    # 写了部位素质差分的指令：核对五档等其余各组时先关掉全部部位素质，免得测试干员默认的绝壁、玩家默认的普通阴茎混进来
    trait_flag = gen_paperdoll.has_part_traits(gen_paperdoll.load_spec(behavior))
    if trait_flag:
        clear_traits()
    # 写了有意识差分的指令：私下独处时还会命中常规（权重 1，与通用同桶），五档权重不变
    conscious_flag = gen_paperdoll.has_conscious(behavior)
    private_groups = [gen_paperdoll.GENERAL_GROUP] + (["常规"] if conscious_flag else [])
    for talent_id, tier in TIER_CASES:
        set_fall(talent_id)
        for part in ("A", "B", "C"):
            weights = hit_weights(behavior, part)
            hit = set(weights)
            check(f"{behavior} 素质{talent_id} 档{tier} {part}段", hit == expect_cids(behavior, part, [tier] + private_groups), sorted(hit)[:3])
            check(f"{behavior} 档{tier} {part}段 五档权重", group_weight(behavior, part, tier, weights) == {gen_paperdoll.TIER_WEIGHT[tier]}, group_weight(behavior, part, tier, weights))
            if conscious_flag:
                check(f"{behavior} 档{tier} {part}段 常规权重", group_weight(behavior, part, "常规", weights) == {1}, group_weight(behavior, part, "常规", weights))
        for _ in range(5):
            text = expand(behavior)
            check(f"{behavior} 档{tier} 整段展开", "{" not in text and "}" not in text and len([x for x in text.split("\n") if x]) == 3, repr(text))
        samples.append((TIER_NAME[tier], text))
    # spec 有 tiered_variants 的指令：木头人与逆推按攻略程度分五档，各档只在对应的攻略程度命中
    tiered_flag = gen_paperdoll.has_tiered(gen_paperdoll.load_spec(behavior))
    for name, state in VARIANT_STATE.items():
        set_variant(*state)
        if tiered_flag and name in gen_paperdoll.TIERED_VARIANT_BASE:
            for talent_id, tier in TIER_CASES:
                set_fall(talent_id)
                group = f"{name}({gen_paperdoll.TIER_GROUP_NAME[tier]})"
                for part in ("A", "B", "C"):
                    hit = hit_cids(behavior, part)
                    check(f"{behavior} {group} 素质{talent_id} {part}段", hit == expect_cids(behavior, part, [group]), sorted(hit)[:3])
                for _ in range(3):
                    text = expand(behavior)
                    check(f"{behavior} {group} 整段展开", "{" not in text and "}" not in text and len([x for x in text.split("\n") if x]) == 3, repr(text))
                samples.append((group, text))
            continue
        # 未陷落与宠物档各查一次：无意识状态下五档与通用文本都不应混进来
        for talent_id in (None, 213):
            set_fall(talent_id)
            for part in ("A", "B", "C"):
                hit = hit_cids(behavior, part)
                check(f"{behavior} {name} 素质{talent_id} {part}段", hit == expect_cids(behavior, part, [name]), sorted(hit)[:3])
        for _ in range(5):
            text = expand(behavior)
            check(f"{behavior} {name} 整段展开", "{" not in text and "}" not in text and len([x for x in text.split("\n") if x]) == 3, repr(text))
        samples.append((name, text))
    check_conscious(behavior, conscious_flag, samples)
    if trait_flag:
        check_part_traits(behavior, conscious_flag, samples)
        # 还原测试干员与玩家的默认值，后面的旧指令照旧核对
        npc.talent[121] = 1
        player.pl_ability.jj_size = 1
    set_variant(0, False, "")
    set_fall(None)


cache.all_system_setting.draw_setting[20] = 2
for behavior in behavior_list:
    section(behavior)
    player.behavior.behavior_id = behavior
    check(f"{behavior} 已登记为动作类分段", behavior in game_config.config_talk_common_action_part_type_set)
    check(f"{behavior} 有ABC三段", sorted(game_config.config_talk_common_cid_list_by_part.get(behavior, {})) == ["A", "B", "C"])
    samples = []
    # 拆了服装状态的指令：每种状态把这一格穿上或脱下，各跑一遍完整核对；期望的 cid 只含本状态的，别的状态混进来就对不上
    spec = gen_paperdoll.load_spec(behavior)
    for state in gen_paperdoll.cloth_states(spec):
        if state:
            section(f"{behavior}@{state}")
        set_cloth_state(spec, state)
        state_samples = []
        check_behavior(behavior, state_samples)
        samples += [(f"{name}{gen_paperdoll.state_suffix(state)}", text) for name, text in state_samples]
    set_cloth_state(spec, "")
    if SHOW_SAMPLES:
        seen = set()
        for name, text in samples:
            if name not in seen:
                seen.add(name)
                print(f"\n【{behavior}·{name}】\n{text}")
finish()
