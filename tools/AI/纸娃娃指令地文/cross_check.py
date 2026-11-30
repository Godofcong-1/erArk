# -*- coding: UTF-8 -*-
"""跨指令雷同检查：同组同段里，不同指令的两句去掉占位符后相似度 >= 0.75 即算雷同（只读，不改文件）

用法（仓库根目录）:
    .conda/python.exe tools/AI/纸娃娃指令地文/cross_check.py <行为id>        只查这个指令的句子与其他指令的雷同（去重子代理用）
        拆了服装状态的指令（spec 的 cloth_split）可以写「行为id@服装状态」只查这一种状态，只写行为id时查它的全部状态
    .conda/python.exe tools/AI/纸娃娃指令地文/cross_check.py --plan <输出.json> [--split]
        全部指令两两比较，按「每对只改一句」分好工写成 JSON（主代理用）
        --split：再把分工拆成 dedup_plan/<行为id>.json（每个去重子代理读自己那份，先清空旧文件），
                 并写出 dedup_plan/_tasks.json（paperdoll-dedup 工作流的 args.tasks）

同池抽取的只有同一指令内的文本；跨指令雷同不影响游戏逻辑，但玩家换着用相近的指令（同体位换插入部位等）时会读到几乎一样的句子
先用字二元组的 Jaccard 粗筛，再用与 gen_paperdoll 相同的 difflib 比较精算
免改（与它们雷同时只改对方）的是用户认可过的范例：帽子交的 base（五档、通用、无意识差分），口交与正常位的有意识差分
"""
import difflib
import json
import os
import sys
from collections import defaultdict

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
_argv = sys.argv
sys.argv = [_argv[0], ".", "--check"]
import gen_paperdoll as g  # noqa: E402

sys.argv = _argv

LIMIT = g.SIMILARITY_LIMIT
# 粗筛门槛：二元组 Jaccard 低于它的句对 difflib 相似度不可能到 0.75 附近（实测留有余量）
JACCARD_LIMIT = 0.45
# 去重分工拆分后的输出目录（被 gitignore）
PLAN_DIR = os.path.join(HERE, "dedup_plan")


def is_protected(behavior: str, group) -> bool:
    """判断某指令某组的句子是不是用户认可过的范例、不参与改写分工

    参数:
        behavior (str): 行为id
        group (int | str): 组名（五档为 0~4，其余为组名字符串）
    返回:
        bool: True 表示免改
    """
    # 有意识差分的范例是口交与正常位（试点，2026-11-28 用户认可）；帽子交的有意识差分是批量写的，不算范例
    if group in g.CONSCIOUS_PREMISE:
        return g.split_target(behavior)[0] in g.CONSCIOUS_REFERENCE_BEHAVIORS
    # base（五档、通用、无意识差分）的范例是帽子交
    return g.split_target(behavior)[0] == g.REFERENCE_BEHAVIOR


def group_file(behavior: str, group) -> str:
    """某指令（或「行为id@服装状态」）某组所在的文本源文件名

    参数:
        behavior (str): 行为id，拆了服装状态的指令为「行为id@服装状态」
        group (int | str): 组名
    返回:
        str: 文件名，如 handjob_露出.txt、touch_legs_无意识@有服装.txt
    """
    suffix = next(suffix for suffix, groups in g.FILE_GROUPS.items() if group in groups)
    base, state = g.split_target(behavior)
    return g.src_name(base, suffix, state)


def all_behaviors() -> list:
    """列出已有文本源的全部指令；拆了服装状态的指令每种状态算一个（「行为id@服装状态」），各状态互斥、不同池，彼此不比"""
    result = set()
    for name in os.listdir(g.SRC_DIR):
        if not name.endswith(".txt"):
            continue
        # 文件名 = 行为id + 单元后缀 + 「@服装状态」：去掉状态后缀再去掉单元后缀（_无意识、_场合 等），剩下的就是指令
        stem, _sep, state = name[:-4].partition("@")
        for suffix in sorted((s for s in g.FILE_GROUPS if s), key=len, reverse=True):
            if stem.endswith(suffix):
                stem = stem[: -len(suffix)]
                break
        result.add(stem + g.state_suffix(state))
    return sorted(result)


def load_lines(behavior: str) -> dict:
    """读入某指令（或「行为id@服装状态」）的全部句子：{(组, 段): [(原句, 正文, 二元组集合)]}"""
    result = {}
    base, state = g.split_target(behavior)
    for file_name in (g.src_name(base, suffix, state) for suffix in g.FILE_GROUPS):
        path = os.path.join(g.SRC_DIR, file_name)
        if not os.path.exists(path):
            continue
        for key, texts in g.parse_text_file(path).items():
            lines = []
            for text in texts:
                body = g.strip_placeholders(text)
                lines.append((text, body, {body[i : i + 2] for i in range(len(body) - 1)}))
            result[key] = lines
    return result


def similar(body_a: str, grams_a: set, body_b: str, grams_b: set, matcher: difflib.SequenceMatcher) -> float:
    """两句的相似度；粗筛不过时返回 0（matcher 的 seq2 须已设为 body_a）"""
    union = len(grams_a | grams_b)
    if not union or len(grams_a & grams_b) / union < JACCARD_LIMIT:
        return 0.0
    matcher.set_seq1(body_b)
    if matcher.quick_ratio() < LIMIT:
        return 0.0
    return matcher.ratio()


def scan(targets: list, data: dict) -> list:
    """比较 targets 中每个指令与其他全部指令；返回 [(相似度, (组, 段), 指令a, 原句a, 指令b, 原句b)]，每对只出现一次"""
    hits = []
    behaviors = sorted(data)
    target_set = set(targets)
    for a in targets:
        for key, lines_a in data[a].items():
            for text_a, body_a, grams_a in lines_a:
                matcher = difflib.SequenceMatcher(autojunk=False)
                matcher.set_seq2(body_a)
                for b in behaviors:
                    # 两边都在 targets 里时只按字典序算一次；同一指令的不同服装状态互斥、不同池，不算跨指令雷同
                    if b == a or (b in target_set and b < a) or g.split_target(b)[0] == g.split_target(a)[0]:
                        continue
                    for text_b, body_b, grams_b in data[b].get(key, []):
                        ratio = similar(body_a, grams_a, body_b, grams_b, matcher)
                        if ratio >= LIMIT:
                            hits.append((round(ratio, 3), key, a, text_a, b, text_b))
    hits.sort(key=lambda h: -h[0])
    return hits


def make_plan(hits: list) -> tuple:
    """每对只改一句：按相似度从高到低贪心覆盖，改涉及雷同更多的那个指令（打散重灾区），范例不改

    参数:
        hits (list): scan 的结果
    返回:
        tuple: (分工列表 [{behavior, items}], 两边都是范例、无人可改的句对数)
    """
    load = defaultdict(int)
    for _r, _key, a, _ta, b, _tb in hits:
        load[a] += 1
        load[b] += 1
    marked = set()
    partners = defaultdict(list)
    for r, key, a, ta, b, tb in hits:
        partners[(a, key, ta)].append({"behavior": b, "line": tb, "ratio": r})
        partners[(b, key, tb)].append({"behavior": a, "line": ta, "ratio": r})
    both_protected = 0
    for r, key, a, ta, b, tb in hits:
        if (a, key, ta) in marked or (b, key, tb) in marked:
            continue
        a_protected = is_protected(a, key[0])
        b_protected = is_protected(b, key[0])
        # 两边都是范例时谁都不改，只计数报告
        if a_protected and b_protected:
            both_protected += 1
            continue
        if a_protected:
            side = (b, key, tb)
        elif b_protected:
            side = (a, key, ta)
        else:
            side = (a, key, ta) if (load[a], a) >= (load[b], b) else (b, key, tb)
        marked.add(side)
    tasks = defaultdict(list)
    for behavior, key, text in sorted(marked, key=lambda m: (m[0], str(m[1][0]), m[1][1], m[2])):
        tasks[behavior].append(
            {"group": str(key[0]), "segment": key[1], "file": group_file(behavior, key[0]), "line": text, "others": partners[(behavior, key, text)]}
        )
    return [{"behavior": b, "items": items} for b, items in sorted(tasks.items())], both_protected


def split_plan(plan: list) -> str:
    """把分工拆成 dedup_plan/<行为id>.json，并写出工作流参数 dedup_plan/_tasks.json（先清空目录里旧的 json）

    参数:
        plan (list): make_plan 的分工列表
    返回:
        str: _tasks.json 的路径
    """
    os.makedirs(PLAN_DIR, exist_ok=True)
    # 清掉上一轮的分工，免得子代理读到已经改完的旧清单
    for name in os.listdir(PLAN_DIR):
        if name.endswith(".json"):
            os.remove(os.path.join(PLAN_DIR, name))
    specs = g.load_all_specs()
    tasks = []
    for entry in plan:
        with open(os.path.join(PLAN_DIR, f"{entry['behavior']}.json"), "w", encoding="utf-8") as f:
            json.dump(entry["items"], f, ensure_ascii=False, indent=1)
        # 拆了服装状态的指令每种状态一个任务，名字带上状态，如「摸腿(有服装)」
        base, state = g.split_target(entry["behavior"])
        name = specs[base]["name"] + (f"({state})" if state else "")
        tasks.append({"behavior": entry["behavior"], "name": name, "count": len(entry["items"])})
    tasks_path = os.path.join(PLAN_DIR, "_tasks.json")
    with open(tasks_path, "w", encoding="utf-8") as f:
        json.dump({"tasks": tasks}, f, ensure_ascii=False, indent=1)
    return tasks_path


if __name__ == "__main__":
    data = {b: load_lines(b) for b in all_behaviors()}
    if len(sys.argv) >= 3 and sys.argv[1] == "--plan":
        hits = scan(sorted(data), data)
        plan, both_protected = make_plan(hits)
        with open(sys.argv[2], "w", encoding="utf-8") as f:
            json.dump(plan, f, ensure_ascii=False, indent=1)
        print(f"雷同句对 {len(hits)}；需改写 {sum(len(t['items']) for t in plan)} 句，分到 {len(plan)} 个指令")
        if both_protected:
            print(f"另有 {both_protected} 对两边都是范例，未分工")
        if "--split" in sys.argv:
            print(f"已拆分到 {PLAN_DIR}，工作流参数：{split_plan(plan)}")
        sys.exit(0)
    behavior = sys.argv[1]
    # 拆了服装状态的指令在 data 里只有「行为id@状态」：只写行为id时把它的每种状态都查一遍
    targets = [behavior] if behavior in data else [key for key in data if g.split_target(key)[0] == behavior]
    if not targets:
        print(f"{behavior} 没有文本源（拆了服装状态的指令写「行为id@状态」或只写行为id）")
        sys.exit(1)
    hits = scan(targets, data)
    for r, key, a, ta, b, tb in hits:
        print(f"{r}\t{key[0]} {key[1]}\t{ta}\n\t\t与 {b}：{tb}")
    print(f"雷同 {len(hits)} 处")
    sys.exit(1 if hits else 0)
