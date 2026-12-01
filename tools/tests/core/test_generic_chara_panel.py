# -*- coding: UTF-8 -*-
"""验证通用选人面板的确认、取消、人数上限与无效输入行为"""
from _bootstrap import *
from Script.UI.Panel import generic_chara_panel
from Script.System.Field_Commission_System import field_commission_panel
from Script.UI.Panel import resource_exchange_panel

section("通用选人面板返回值")
first = make_character(981001, "选人测试甲")
second = make_character(981002, "选人测试乙")


def build_panel(mode="MULTI", data_pool=None, max_select=0):
    """建立只用于测试交互逻辑的最小选人面板"""

    def render_name(character_id, is_selected):
        name_draw = draw.NormalDraw()
        name_draw.text = str(character_id)
        return [name_draw]

    config = generic_chara_panel.GenericPanelConfig(
        title="测试选人",
        mode=mode,
        columns=[generic_chara_panel.ColumnDef("角色", 8, render_name)],
        filters=[],
        sorters=[generic_chara_panel.SorterDef("编号", lambda character_id: character_id)],
        data_pool=list(data_pool if data_pool is not None else [first.cid, second.cid]),
        max_select=max_select,
        empty_message="没有可选角色",
    )
    return generic_chara_panel.GenericCharacterListPanel(config)


def run_selection(panel, choices):
    """用预设输入执行一次面板交互"""
    original_askfor_all = flow_handle.askfor_all
    scripted_choices = iter(choices)
    flow_handle.askfor_all = lambda return_list: next(scripted_choices)
    try:
        return panel.draw_and_get_result()
    finally:
        flow_handle.askfor_all = original_askfor_all


check("单选返回所选角色列表", run_selection(build_panel("SINGLE"), [f"select_{first.cid}"]) == [first.cid])
check("取消返回 None 而非空列表", run_selection(build_panel(), ["back"]) is None)

panel = build_panel(max_select=1)
panel.selected_ids = [first.cid]
result = run_selection(panel, [f"select_{second.cid}", "confirm"])
check("达到人数上限后不能再加入角色", result == [first.cid], result)

panel = build_panel()
panel.selected_ids = [first.cid]
result = run_selection(panel, [f"select_{first.cid}", "confirm"])
check("确认零人是有效空列表", result == [])

panel = build_panel()
status_snapshots = []
panel.config.status_rows = [
    [
        generic_chara_panel.StatusDef(
            "人数",
            lambda: (
                f"{len(panel.selected_ids)}/2",
                len(panel.selected_ids) >= 2,
            ),
            width=12,
        )
    ]
]
original_normal_draw = draw.NormalDraw.draw


def record_status_draw(self, *args, **kwargs):
    if self.text.lstrip().startswith("人数："):
        status_snapshots.append((self.text.strip(), self.style))
    original_normal_draw(self, *args, **kwargs)


draw.NormalDraw.draw = record_status_draw
try:
    result = run_selection(
        panel,
        [f"select_{first.cid}", f"select_{second.cid}", "confirm"],
    )
finally:
    draw.NormalDraw.draw = original_normal_draw
check(
    "状态列每次重绘刷新数值并依是否达标着色",
    result == [first.cid, second.cid]
    and [status.split("：")[1] for status, _style in status_snapshots] == ["0/2", "1/2", "2/2"]
    and [style for _status, style in status_snapshots] == ["red", "red", "spring_green"],
    status_snapshots,
)

def make_column_draw(text, style="standard"):
    """建立栏位测试用绘制对象"""
    cell_draw = draw.NormalDraw()
    cell_draw.text = text
    cell_draw.style = style
    return cell_draw


parsed_columns = generic_chara_panel.ColumnBuilder.parse(
    ["名字", "@工作技能"],
    ability_value_factory=lambda ability_id: lambda _character_id: 6,
)
parsed_skill_columns = [column for column in parsed_columns if column.ability_id is not None]
check(
    "技能宏解析保留能力编号并使用外部数值工厂",
    len(parsed_skill_columns) == sum(1 for ability in game_config.config_ability.values() if ability.ability_type == 4)
    and all(column.render_func(first.cid, None)[1].text.strip() == "6" for column in parsed_skill_columns),
)

dynamic_selected_ids = [first.cid]
selected_category = generic_chara_panel.CommonCategories.selected_priority(dynamic_selected_ids)
dynamic_selected_ids[:] = [second.cid]
check(
    "通用已选优先分类读取动态名单且默认开启",
    selected_category.default_enabled
    and selected_category.sort_key_func(second.cid) < selected_category.sort_key_func(first.cid),
)

original_favorites = [character.chara_setting.get(2, 0) for character in (first, second)]
first.chara_setting[2] = 1
second.chara_setting[2] = 0
favorite_category = generic_chara_panel.CommonCategories.favorite_priority()
first_original_work = first.work.work_type
second_original_work = second.work.work_type
first.work.work_type = -10
second.work.work_type = -9
work_category = generic_chara_panel.CommonCategories.work_category(default_enabled=True)
common_sorters = generic_chara_panel.CommonSorters.from_columns(parsed_columns)
check(
    "通用收藏优先、工作分类與栏位排序预设",
    not favorite_category.default_enabled
    and favorite_category.sort_key_func(first.cid) < favorite_category.sort_key_func(second.cid)
    and work_category.default_enabled
    and work_category.sort_key_func(first.cid) == -10
    and work_category.sort_key_func(second.cid) == -9
    and len(common_sorters) == len(parsed_skill_columns)
    and [sorter.name for sorter in common_sorters] == [column.header for column in parsed_skill_columns]
    and generic_chara_panel.CommonSorters.default_id().sort_key_func(first.cid) == first.cid,
)
first.work.work_type = first_original_work
second.work.work_type = second_original_work
for character, favorite_value in zip((first, second), original_favorites):
    character.chara_setting[2] = favorite_value

original_equipment_damaged = generic_chara_panel.handle_premise.handle_self_equipment_damaged_ge_2
original_equipment_maintenance = generic_chara_panel.handle_premise.handle_self_equipment_maintenance_ge_2
equipment_column = generic_chara_panel.ColumnBuilder.build_equipment_col()
try:
    generic_chara_panel.handle_premise.handle_self_equipment_damaged_ge_2 = lambda _npc_id: False
    generic_chara_panel.handle_premise.handle_self_equipment_maintenance_ge_2 = lambda _npc_id: False
    normal_equipment = equipment_column.render_func(first.cid, None)[0]
    generic_chara_panel.handle_premise.handle_self_equipment_maintenance_ge_2 = lambda _npc_id: True
    perfect_equipment = equipment_column.render_func(first.cid, None)[0]
    generic_chara_panel.handle_premise.handle_self_equipment_damaged_ge_2 = lambda _npc_id: True
    damaged_equipment = equipment_column.render_func(first.cid, None)[0]
finally:
    generic_chara_panel.handle_premise.handle_self_equipment_damaged_ge_2 = original_equipment_damaged
    generic_chara_panel.handle_premise.handle_self_equipment_maintenance_ge_2 = original_equipment_maintenance
work_column = generic_chara_panel.ColumnBuilder.build_work_col()
parsed_common_columns = generic_chara_panel.ColumnBuilder.parse(["装备", "当前工作"])
check(
    "装备与当前工作常用栏位及解析宏",
    equipment_column.width == 6
    and normal_equipment.text == _("正常")
    and normal_equipment.style == "standard"
    and perfect_equipment.text == _("完美")
    and perfect_equipment.style == "spring_green"
    and damaged_equipment.text == _("损坏")
    and damaged_equipment.style == "red"
    and work_column.width == 16
    and work_column.render_func(first.cid, None)[0].text == game_config.config_work_type[first_original_work].name
    and [column.header for column in parsed_common_columns] == [_("装备"), _("当前工作")],
)


column_panel = generic_chara_panel.GenericCharacterListPanel(
    generic_chara_panel.GenericPanelConfig(
        title="欄寬測試",
        mode="SINGLE",
        columns=[
            generic_chara_panel.ColumnDef("角色", 4, lambda cid, _selected: [make_column_draw(str(cid))]),
            generic_chara_panel.ColumnDef(
                "技能",
                2,
                lambda _cid, _selected: [
                    make_column_draw("EX", "level-ex"),
                    make_column_draw(" 8"),
                ],
            ),
            generic_chara_panel.ColumnDef(
                "尾欄",
                4,
                lambda _cid, _selected: [make_column_draw("尾")],
            ),
        ],
        filters=[],
        sorters=[],
        data_pool=[first.cid],
    )
)
header_rows = []
original_normal_draw = draw.NormalDraw.draw


def record_header_draw(self, *args, **kwargs):
    if self.text.startswith("  ") and "技能" in self.text:
        header_rows.append(self.text)
    original_normal_draw(self, *args, **kwargs)


draw.NormalDraw.draw = record_header_draw
try:
    run_selection(column_panel, ["back"])
finally:
    draw.NormalDraw.draw = original_normal_draw
header_columns = header_rows[0].rstrip("\n").split("|")
check(
    "EX 技能值會擴展固定欄寬且表頭與欄位同寬",
    generic_chara_panel.get_display_width(header_columns[1]) == 4,
    header_rows,
)

page_controls = []
original_center_draw = draw.CenterDraw.draw


def record_page_control_draw(self, *args, **kwargs):
    if "上一页" in self.text or "下一页" in self.text or "页]" in self.text:
        page_controls.append((self.text, self.width))
    original_center_draw(self, *args, **kwargs)


draw.CenterDraw.draw = record_page_control_draw
try:
    run_selection(build_panel("SINGLE"), ["back"])
finally:
    draw.CenterDraw.draw = original_center_draw
check(
    "页数与翻页控件使用相等宽度的三个居中区域",
    len(page_controls) == 3
    and all(width == normal_config.config_normal.text_width // 3 for _text, width in page_controls),
    page_controls,
)

section("通用分类开关与能力栏")
category_panel = build_panel()
favorite_state_original = [
    character.chara_setting.get(2, 0)
    for character in (first, second)
]
first.chara_setting[2] = 1
second.chara_setting[2] = 0
category_panel.config.categories = [
    generic_chara_panel.CategoryDef(
        "已选优先",
        lambda character_id: 0 if character_id == second.cid else 1,
        default_enabled=True,
    ),
    generic_chara_panel.CategoryDef(
        "收藏优先",
        lambda character_id: 0 if cache.character_data[character_id].chara_setting.get(2, 0) == 1 else 1,
        default_enabled=True,
    ),
]
category_panel.category_states = [category.default_enabled for category in category_panel.config.categories]
category_panel.selected_ids = [second.cid]
category_order = []
original_askfor_all = flow_handle.askfor_all


def capture_category_order(return_list):
    category_order.extend(
        int(item.split("_")[1])
        for item in return_list
        if isinstance(item, str) and item.startswith("select_")
    )
    return "back"


flow_handle.askfor_all = capture_category_order
try:
    category_result = category_panel.draw_and_get_result()
finally:
    flow_handle.askfor_all = original_askfor_all
check(
    "分类开关按配置优先级组合排序",
    category_result is None and category_order == [second.cid, first.cid],
    category_order,
)
for character, previous_setting in zip((first, second), favorite_state_original):
    character.chara_setting[2] = previous_setting

unsorted_panel = build_panel("SINGLE", data_pool=[second.cid, first.cid])
unsorted_panel.config.sorters = []
unsorted_order = []


def capture_unsorted_order(return_list):
    unsorted_order.extend(
        int(item.split("_")[1])
        for item in return_list
        if isinstance(item, str) and item.startswith("select_")
    )
    return "back"


flow_handle.askfor_all = capture_unsorted_order
try:
    unsorted_result = unsorted_panel.draw_and_get_result()
finally:
    flow_handle.askfor_all = original_askfor_all
check(
    "未配置分类与排序时保留调用端提供的数据顺序",
    unsorted_result is None and unsorted_order == [second.cid, first.cid],
    unsorted_order,
)

toggle_changes = []
toggle_panel = build_panel("SINGLE", data_pool=[])
toggle_panel.config.other_toggles = [
    generic_chara_panel.ToggleDef(
        "装备加成",
        default_enabled=True,
        show_state=True,
        on_toggle=toggle_changes.append,
    )
]
toggle_panel.other_toggle_states = [toggle.default_enabled for toggle in toggle_panel.config.other_toggles]
toggle_result = run_selection(toggle_panel, ["other_0", "back"])
check(
    "其他开关使用默认状态并在切换时通知调用端",
    toggle_result is None and toggle_changes == [False] and toggle_panel.other_toggle_states == [False],
    (toggle_changes, toggle_panel.other_toggle_states),
)

layout_panel = generic_chara_panel.GenericCharacterListPanel(
    generic_chara_panel.GenericPanelConfig(
        title="布局测试",
        mode="SINGLE",
        columns=[generic_chara_panel.ColumnDef("角色", 8, lambda _cid, _selected: [make_column_draw("角色")])],
        filters=[generic_chara_panel.FilterDef("筛选项", ["不限"], lambda _cid, _option: True)],
        categories=[generic_chara_panel.CategoryDef("分类项", lambda _cid: 0)],
        sorters=[generic_chara_panel.SorterDef("排序项", lambda cid: cid)],
        other_toggles=[generic_chara_panel.ToggleDef("其他项")],
        data_pool=[],
        description="说明行",
        status_rows=[
            [
                generic_chara_panel.StatusDef("", lambda: ("需求⭕:", True), left_align_row=True),
                generic_chara_panel.StatusDef("", lambda: ("[A/B]", False)),
                generic_chara_panel.StatusDef("", lambda: ("[C/D]", True)),
            ]
        ],
    )
)
layout_events = []
original_normal_draw = draw.NormalDraw.draw
original_left_button_draw = draw.LeftButton.draw


def record_layout_normal_draw(self, *args, **kwargs):
    layout_events.append(self.text)
    original_normal_draw(self, *args, **kwargs)


def record_layout_button_draw(self, *args, **kwargs):
    layout_events.append(self.text)
    original_left_button_draw(self, *args, **kwargs)


draw.NormalDraw.draw = record_layout_normal_draw
draw.LeftButton.draw = record_layout_button_draw
try:
    layout_result = run_selection(layout_panel, ["back"])
finally:
    draw.NormalDraw.draw = original_normal_draw
    draw.LeftButton.draw = original_left_button_draw
layout_text = "".join(layout_events)
layout_markers = [
    layout_text.index("筛选项"),
    layout_text.index("分类项"),
    layout_text.index("排序项"),
    layout_text.index("其他项"),
    layout_text.index("说明行"),
    layout_text.index("需求⭕:"),
    layout_text.index("角色"),
]
check(
    "选人面板按筛选、分类、排序、其他、说明、需求、内容顺序排列且需求紧凑左对齐",
    layout_result is None and layout_markers == sorted(layout_markers) and " 需求⭕: [A/B] [C/D]" in layout_text,
    layout_events,
)

ability_id_for_alignment = next(iter(game_config.config_ability))
first_ability_original = first.ability[ability_id_for_alignment]
second_ability_original = second.ability[ability_id_for_alignment]
first.ability[ability_id_for_alignment] = 1
second.ability[ability_id_for_alignment] = 2
original_judge_grade = generic_chara_panel.attr_calculation.judge_grade
generic_chara_panel.attr_calculation.judge_grade = lambda value: "EX" if value == 2 else "S"
try:
    ability_column = generic_chara_panel.ColumnBuilder.build_ability_col(ability_id_for_alignment, "技能")
    s_text = "".join(cell.text for cell in ability_column.render_func(first.cid, None))
    ex_text = "".join(cell.text for cell in ability_column.render_func(second.cid, None))
finally:
    generic_chara_panel.attr_calculation.judge_grade = original_judge_grade
    first.ability[ability_id_for_alignment] = first_ability_original
    second.ability[ability_id_for_alignment] = second_ability_original
check(
    "EX 与单字母技能评级的数值起始位置一致",
    s_text.index("1") == ex_text.index("2"),
    (s_text, ex_text),
)

drawn_text.clear()
result = run_selection(build_panel(data_pool=[]), ["back"])
check("无候选人时仍能返回且显示提示", result is None and any("没有可选角色" in text for text in drawn_text))

panel = build_panel()
original_askfor_all = flow_handle.askfor_all
flow_handle.askfor_all = lambda return_list: ""
try:
    try:
        panel.draw_and_get_result()
        invalid_response_rejected = False
    except ValueError:
        invalid_response_rejected = True
finally:
    flow_handle.askfor_all = original_askfor_all
check("空或无效输入明确报错，不会无限重绘", invalid_response_rejected)

section("外勤委托与交易员管理接入")
from Script.Design import basement

enable_clickable_buttons()
original_update_work_people = basement.update_work_people
original_trade_operators = cache.rhodes_island.trade_operator_ids_list.copy()
trade_type = "测试资源类型"
original_main_trader = cache.rhodes_island.resource_type_main_trader.get(trade_type)
original_generic_draw = generic_chara_panel.GenericCharacterListPanel.draw_and_get_result
basement.update_work_people = lambda: None
cache.rhodes_island.trade_operator_ids_list = [first.cid]
trade_configs = []
trade_panel_states = []

def capture_trade_config(panel):
    """记录交易员选择面板配置并继续运行原面板。"""
    trade_configs.append(panel.config)
    trade_panel_states.append(
        (panel.current_sorter_idx, panel.filter_states.copy(), panel.category_states.copy())
    )
    return original_generic_draw(panel)


generic_chara_panel.GenericCharacterListPanel.draw_and_get_result = capture_trade_config
try:
    trade_panel = resource_exchange_panel.Resource_Exchange_Line_Panel(80)
    trade_error = run_panel(
        lambda: trade_panel.assign_main_trader(trade_type),
        [f"select_{first.cid}"],
    )
    check(
        "交易员单选后只打开一次并正确任命",
        trade_error is None
        and len(trade_configs) == 1
        and trade_configs[0].mode == "SINGLE"
        and cache.rhodes_island.resource_type_main_trader.get(trade_type) == first.cid,
        repr(trade_error),
    )
    trade_config = trade_configs[0] if trade_configs else None
    trade_state = trade_panel_states[0] if trade_panel_states else None
    check(
        "交易员面板启用指定筛选与收藏分类，ID排序为默认",
        trade_config is not None
        and [filter_def.name for filter_def in trade_config.filters] == [_("陷落"), _("女儿"), _("收藏")]
        and [category.name for category in trade_config.categories] == [_("收藏优先")]
        and not trade_config.categories[0].default_enabled
        and [sorter.name for sorter in trade_config.sorters][0] == _("默认ID")
        and trade_state == (0, {0: 0, 1: 0, 2: 0}, [False]),
    )
    trade_bonus_column = trade_configs[0].columns[-1] if trade_configs else None
    expected_trade_bonus = f"+{first.ability.get(40, 0) * resource_exchange_panel.TRADE_MAIN_RATE * 100:.1f}%"
    check(
        "交易员选择面板显示主交易加成",
        trade_bonus_column is not None and trade_bonus_column.render_func(first.cid, None)[0].text == expected_trade_bonus,
        expected_trade_bonus,
    )
finally:
    generic_chara_panel.GenericCharacterListPanel.draw_and_get_result = original_generic_draw
    basement.update_work_people = original_update_work_people
    cache.rhodes_island.trade_operator_ids_list = original_trade_operators
    if original_main_trader is None:
        cache.rhodes_island.resource_type_main_trader.pop(trade_type, None)
    else:
        cache.rhodes_island.resource_type_main_trader[trade_type] = original_main_trader

commission_id = -981001
original_commission = game_config.config_commission.get(commission_id)
commission_ability_id = next(iter(game_config.config_ability))
commission_ability_name = game_config.config_ability[commission_ability_id].name
commissioned_skill_id = next(
    ability_id
    for ability_id, ability_data in game_config.config_ability.items()
    if ability_data.ability_type == 4
)
original_commissioned_skill_value = first.ability[commissioned_skill_id]
original_ability_value = first.ability[commission_ability_id]
first.ability[commissioned_skill_id] = 1
first.ability[commission_ability_id] = 1
game_config.config_commission[commission_id] = type(
    "CommissionFixture",
    (),
    {"people": 1, "demand": f"a_{commission_ability_id}_1"},
)()
commission_panel = field_commission_panel.CommissionDraw.__new__(field_commission_panel.CommissionDraw)
commission_panel.send_npc_list = []
commission_panel.lead_chara_id = 0
premise_overrides = {
    "handle_self_visitor_flag_1": False,
    "handle_is_assistant": False,
    "handle_work_is_warden": False,
    "handle_normal_2": True,
    "handle_normal_7": True,
    "handle_self_equipment_damaged_ge_3": False,
    "handle_self_equipment_damaged_ge_2": False,
    "handle_self_equipment_maintenance_ge_2": False,
}
original_premises = {name: getattr(field_commission_panel.handle_premise, name) for name in premise_overrides}
for premise_name, premise_result in premise_overrides.items():
    setattr(
        field_commission_panel.handle_premise,
        premise_name,
        lambda *args, result=premise_result: result,
    )
try:
    commission_demand_statuses = []
    commission_leader_statuses = []
    commission_summary_statuses = []
    commission_description_lines = []
    commission_configs = []
    original_normal_draw = draw.NormalDraw.draw
    original_generic_draw = generic_chara_panel.GenericCharacterListPanel.draw_and_get_result

    def record_commission_demand_status(self, *args, **kwargs):
        if commission_ability_name in self.text and "/1" in self.text:
            commission_demand_statuses.append((self.text.strip(), self.style))
        if "需求⭕:" in self.text or "需求❌:" in self.text:
            commission_summary_statuses.append((self.text, self.style))
        if "选人测试甲" in self.text or pl.name in self.text:
            commission_leader_statuses.append(self.text)
        if "特殊职位" in self.text:
            commission_description_lines.append(self.text)
        original_normal_draw(self, *args, **kwargs)

    def capture_commission_config(self):
        commission_configs.append(self.config)
        return original_generic_draw(self)

    draw.NormalDraw.draw = record_commission_demand_status
    generic_chara_panel.GenericCharacterListPanel.draw_and_get_result = capture_commission_config
    commission_error = run_panel(
        lambda: commission_panel.adjust_send_npc(commission_id),
        [f"select_{first.cid}", "confirm"],
    )
    generic_chara_panel.GenericCharacterListPanel.draw_and_get_result = original_generic_draw
    check(
        "外勤面板确认后更新派遣名单与队长",
        commission_error is None and commission_panel.send_npc_list == [first.cid] and commission_panel.lead_chara_id == first.cid,
        repr(commission_error),
    )
    check(
        "外勤技能需求随选人即时更新并着色",
        len(commission_demand_statuses) >= 2
        and "0/1" in commission_demand_statuses[0][0]
        and commission_demand_statuses[0][1] == "red"
        and "1/1" in commission_demand_statuses[-1][0]
        and commission_demand_statuses[-1][1] == "spring_green",
        commission_demand_statuses,
    )
    check(
        "尚未选人时不把博士显示为队长，选人后队长信息实时出现",
        len(commission_leader_statuses) == 1
        and "选人测试甲" in commission_leader_statuses[0]
        and pl.name not in commission_leader_statuses[0]
        and commission_leader_statuses[0].startswith(" "),
        commission_leader_statuses,
    )
    check(
        "需求总标记按全部条件切换图示与颜色",
        len(commission_summary_statuses) == 2
        and commission_summary_statuses[0][0].startswith(" 需求❌:")
        and commission_summary_statuses[0][1] == "red"
        and commission_summary_statuses[1][0].startswith(" 需求⭕:")
        and commission_summary_statuses[1][1] == "spring_green",
        commission_summary_statuses,
    )
    check(
        "说明行开头留一个空格与需求、队长行对齐",
        len(commission_description_lines) >= 1 and commission_description_lines[0].startswith(" "),
        commission_description_lines,
    )
    commissioned_skill_name = game_config.config_ability[commissioned_skill_id].name.replace(_("技能"), "")
    commissioned_skill_column = next(column for column in commission_configs[0].columns if column.header == commissioned_skill_name)
    commissioned_skill_sorter = next(sorter for sorter in commission_configs[0].sorters if sorter.name == commissioned_skill_name)
    equipment_toggle = commission_configs[0].other_toggles[0]
    check(
        "外勤面板使用通用栏位、分类与排序预设",
        [column.header for column in commission_configs[0].columns][-2:] == [_("装备"), _("当前工作")]
        and [category.name for category in commission_configs[0].categories]
        == [_("已选优先"), _("收藏优先"), _("工作分类")]
        and commission_configs[0].sorters[0].name == _("默认ID")
        and len(commission_configs[0].sorters) == len(commission_configs[0].columns) - 2,
    )
    maintenance_premise = field_commission_panel.handle_premise.handle_self_equipment_maintenance_ge_2
    field_commission_panel.handle_premise.handle_self_equipment_maintenance_ge_2 = lambda *args: True
    try:
        equipment_values_with_bonus = (
            commissioned_skill_column.render_func(first.cid, None)[1].text.strip(),
            commissioned_skill_sorter.sort_key_func(first.cid),
        )
        if equipment_toggle.on_toggle:
            equipment_toggle.on_toggle(False)
        equipment_values_without_bonus = (
            commissioned_skill_column.render_func(first.cid, None)[1].text.strip(),
            commissioned_skill_sorter.sort_key_func(first.cid),
        )
        if equipment_toggle.on_toggle:
            equipment_toggle.on_toggle(True)
    finally:
        field_commission_panel.handle_premise.handle_self_equipment_maintenance_ge_2 = maintenance_premise
    check(
        "外勤装备加成开关默认开启，并同步影响技能显示与排序",
        equipment_toggle.default_enabled
        and equipment_values_with_bonus == ("2", 2)
        and equipment_values_without_bonus == ("1", 1),
        (equipment_toggle.default_enabled, equipment_values_with_bonus, equipment_values_without_bonus),
    )
    draw.NormalDraw.draw = original_normal_draw
    commission_error = run_panel(
        lambda: commission_panel.adjust_send_npc(commission_id),
        ["back"],
    )
    check(
        "外勤面板取消时保留原派遣名单",
        commission_error is None and commission_panel.send_npc_list == [first.cid] and commission_panel.lead_chara_id == first.cid,
        repr(commission_error),
    )
    commission_error = run_panel(
        lambda: commission_panel.adjust_send_npc(commission_id),
        [f"select_{first.cid}", "confirm"],
    )
    check(
        "外勤面板确认空名单时清空队伍与队长",
        commission_error is None and not commission_panel.send_npc_list and commission_panel.lead_chara_id == 0,
        repr(commission_error),
    )
finally:
    draw.NormalDraw.draw = original_normal_draw
    generic_chara_panel.GenericCharacterListPanel.draw_and_get_result = original_generic_draw
    first.ability[commissioned_skill_id] = original_commissioned_skill_value
    first.ability[commission_ability_id] = original_ability_value
    for premise_name, premise_func in original_premises.items():
        setattr(field_commission_panel.handle_premise, premise_name, premise_func)
    if original_commission is None:
        game_config.config_commission.pop(commission_id, None)
    else:
        game_config.config_commission[commission_id] = original_commission

remove_character(first.cid)
remove_character(second.cid)
finish()
