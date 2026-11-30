# -*- coding: UTF-8 -*-
"""从已入库的纸娃娃地文 CSV 反推文本源 src/<行为id>*.txt（src 目录被 gitignore，换机器或挪仓库时会丢）

用法（仓库根目录）:
    .conda\\python.exe tools/AI/纸娃娃指令地文/restore_src.py [行为id...] [--force]
    不写行为id时处理 spec.json 里全部已有 CSV 的指令；文本源已存在时默认跳过，--force 覆盖
还原后用 gen_paperdoll 的同一套拼装函数在内存里重新生成 CSV，与磁盘上的 CSV 逐字节比对，不一致就报错且不写文件
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# 仓库根从脚本位置推出（tools/AI/纸娃娃指令地文 往上三层），不依赖从哪个目录运行
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
FORCE = "--force" in sys.argv
_argv = sys.argv
sys.argv = [_argv[0], ROOT, "--check"]
import gen_paperdoll as g  # noqa: E402

sys.argv = _argv


def cid_to_group(cid: int, spec: dict):
    """把 cid 数值还原成 (组, 序号, 服装状态)；组为档序号（int）或组名（str），不拆服装状态的指令状态为空

    参数:
        cid (int): CSV 里的 cid 数值
        spec (dict): 该指令的 spec（看 cloth_split）
    返回:
        tuple: (组, 序号, 服装状态)；认不出时抛 ValueError
    """
    # 服装状态按 cid 的偏移区分：状态序号 = cid // CLOTH_CID_STEP - 1
    state = ""
    if cid >= g.CLOTH_CID_STEP:
        states = g.cloth_states(spec)
        state_index = cid // g.CLOTH_CID_STEP - 1
        if states == [""] or state_index >= len(states):
            raise ValueError(f"认不出的 cid {cid}（spec 的 cloth_split 没有这个服装状态）")
        state = states[state_index]
        cid %= g.CLOTH_CID_STEP
    for group in g.GROUP_LIST:
        for index in range(g.TEXTS_PER_GROUP):
            if g.base_cid_premise(group, index)[0] == cid:
                return group, index, state
    raise ValueError(f"认不出的 cid {cid}")


def read_csv_rows(path: str) -> list:
    """读一份纸娃娃 CSV 的数据行，返回 [(cid, 前提, 正文)]（跳过 5 行表头与空行）

    参数:
        path (str): CSV 路径
    返回:
        list: 数据行
    """
    rows = []
    with open(path, encoding="utf-8", newline="") as f:
        lines = f.read().split("\r\n")
    for line in lines[5:]:
        if not line:
            continue
        # 正文里没有半角逗号（gen_paperdoll 会查），按前 4 个逗号切开即可
        cid, _type_id, _adv_id, premise, text = line.split(",", 4)
        rows.append((int(cid), premise, text))
    return rows


def restore_one(behavior: str) -> str:
    """还原一个指令的文本源，返回结果说明

    参数:
        behavior (str): 行为id
    返回:
        str: 结果说明
    """
    spec = g.load_spec(behavior)
    groups = {}
    disk_csv = {}
    for segment in g.SEGMENT_LIST:
        rel_path = f"action_{segment}/{spec['dir']}/{behavior}_{segment}.csv"
        path = os.path.join(ROOT, "data", "talk_common", rel_path)
        if not os.path.exists(path):
            return f"{behavior}: 缺 {rel_path}，跳过"
        with open(path, encoding="utf-8", newline="") as f:
            disk_csv[rel_path] = f.read()
        for cid, premise, text in read_csv_rows(path):
            group, index, state = cid_to_group(cid, spec)
            cloth = g.cloth_of(spec, state)
            # 前提也要对得上，防止 cid 规则变过（五档在写了有意识差分时多两个前提、无意识差分在写了部位素质差分时多一个固定权重，各种写法都认）
            if premise not in {g.group_cid_premise(group, index, flag, trait_flag, cloth)[1] for flag in (False, True) for trait_flag in (False, True)}:
                raise ValueError(f"{behavior} {segment} cid {cid} 前提不符：{premise}")
            groups.setdefault((group, segment, state), {})[index] = text
    # 在内存里重新拼出 CSV，与磁盘逐字节比对（有有意识差分的组时，五档按加了监禁前提的写法拼）
    conscious_flag = any(group in g.CONSCIOUS_PREMISE for group, _segment, _state in groups)
    # 有部位素质差分的组时，无意识差分与分档体控差分按加了固定权重的写法拼
    trait_flag = any(group in g.PART_TRAIT_PREMISE for group, _segment, _state in groups)
    # 服装状态按 spec 的顺序依次拼进同一份 CSV（与 gen_paperdoll 生成时相同）
    state_list = g.cloth_states(spec)
    for segment in g.SEGMENT_LIST:
        rows = [
            (group, i, groups[(group, segment, state)][i], g.cloth_of(spec, state))
            for state in state_list
            for group in g.GROUP_LIST
            if (group, segment, state) in groups
            for i in sorted(groups[(group, segment, state)])
        ]
        rel_path = f"action_{segment}/{spec['dir']}/{behavior}_{segment}.csv"
        if g.build_csv(f"action_part_{behavior}_{segment[0]}", rows, conscious_flag, trait_flag) != disk_csv[rel_path]:
            raise ValueError(f"{behavior} {segment} 往返不一致")
    # 按文件拆开：每种服装状态各一套；五档与通用一份，无意识差分一份，其余文件组（如有）各一份
    written = 0
    for state in state_list:
        for file_suffix, group_list in g.FILE_GROUPS.items():
            present = [group for group in group_list if any((group, segment, state) in groups for segment in g.SEGMENT_LIST)]
            if not present:
                continue
            path = os.path.join(g.SRC_DIR, g.src_name(behavior, file_suffix, state))
            if os.path.exists(path) and not FORCE:
                continue
            out = []
            for group in present:
                # 只写这一组有的段（部位素质差分的无意识组没有 B2、C2）
                for segment in g.group_segments(group):
                    out.append(f"## {group} {segment}")
                    texts = groups.get((group, segment, state), {})
                    out += [texts[i] for i in sorted(texts)]
                    out.append("")
            os.makedirs(g.SRC_DIR, exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(out))
            written += 1
    return f"{behavior}: 已还原 {written} 个文本源" if written else f"{behavior}: 往返一致，文本源都已存在，未改动（--force 覆盖）"


if __name__ == "__main__":
    behavior_list = [arg for arg in sys.argv[1:] if not arg.startswith("--")] or sorted(g.load_all_specs())
    error_count = 0
    for behavior in behavior_list:
        try:
            print(restore_one(behavior))
        except ValueError as error:
            error_count += 1
            print(f"{behavior}: 失败 {error}")
    print(f"共 {len(behavior_list)} 个，失败 {error_count} 个")
    sys.exit(1 if error_count else 0)
