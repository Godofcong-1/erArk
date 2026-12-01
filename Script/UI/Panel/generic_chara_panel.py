from typing import List, Dict, Callable, Any, Optional
from types import FunctionType
import unicodedata
from Script.Core import cache_control, game_type, get_text, flow_handle
from Script.Design import attr_calculation, handle_premise
from Script.UI.Moudle import draw
from Script.Config import game_config, normal_config

cache: game_type.Cache = cache_control.cache
_: FunctionType = get_text._
line_feed = draw.NormalDraw()
line_feed.text = "\n"
line_feed.width = 1
window_width: int = normal_config.config_normal.text_width

def get_display_width(text: str) -> int:
    """辅助函数：计算中英文混合字符串的显示宽度"""
    return sum(2 if unicodedata.east_asian_width(char) in {"F", "W"} else 1 for char in text)

# ==========================================
# 1. 核心配置类别 (Core Definitions)
# ==========================================

class ColumnDef:
    """定义一个栏位该如何呈现"""
    def __init__(
        self,
        header: str,
        width: int,
        render_func: Callable[[int, Optional[bool]], List[draw.NormalDraw]],
        ability_id: Optional[int] = None,
        sort_key_func: Optional[Callable[[int], Any]] = None,
    ):
        self.header = header
        self.width = width
        # render_func 接收 (npc_id, is_selected) -> 回传绘制对象列表 (避免颜色污染)
        self.render_func = render_func
        self.ability_id = ability_id
        self.sort_key_func = sort_key_func

class FilterDef:
    """定义筛选器"""
    def __init__(self, name: str, options: List[str], filter_func: Callable[[int, int], bool]):
        self.name = name
        self.options = options
        # filter_func 接收 (npc_id, selected_option_index) -> 回传是否保留该角色
        self.filter_func = filter_func

class SorterDef:
    """定义排序器"""
    def __init__(self, name: str, sort_key_func: Callable[[int], Any], reverse: bool = False):
        self.name = name
        self.sort_key_func = sort_key_func
        self.reverse = reverse


class CategoryDef:
    """定义可开关的分类优先级，按配置顺序参与组合排序"""

    def __init__(self, name: str, sort_key_func: Callable[[int], Any], default_enabled: bool = False):
        self.name = name
        self.sort_key_func = sort_key_func
        self.default_enabled = default_enabled


class ToggleDef:
    """定义其他可开关选项"""

    def __init__(
        self,
        name: str,
        default_enabled: bool = False,
        show_state: bool = False,
        on_toggle: Optional[Callable[[bool], None]] = None,
    ):
        self.name = name
        self.default_enabled = default_enabled
        self.show_state = show_state
        self.on_toggle = on_toggle


class StatusDef:
    """定义每次重绘时更新的状态项，回调返回显示文本与是否满足条件"""

    def __init__(
        self,
        label: str,
        render_func: Callable[[], Optional[tuple[str, Optional[bool]]]],
        width: int = 0,
        left_align_row: bool = False,
    ):
        self.label = label
        self.render_func = render_func
        self.width = width
        self.left_align_row = left_align_row


class GenericPanelConfig:
    """面板整体设定档"""
    def __init__(
        self,
        title: str,
        mode: str, # "SINGLE" (单选) 或 "MULTI" (多选)
        columns: List[ColumnDef],
        filters: List[FilterDef],
        sorters: List[SorterDef],
        data_pool: List[int],
        max_select: int = 0,  # MULTI 模式下最大可选数量，0为无限制
        description: str = "",
        empty_message: str = "",
        status_rows: Optional[List[List[StatusDef]]] = None,
        categories: Optional[List[CategoryDef]] = None,
        other_toggles: Optional[List[ToggleDef]] = None,
    ):
        self.title = title
        self.mode = mode
        self.columns = columns
        self.filters = filters
        self.sorters = sorters
        self.data_pool = data_pool
        self.max_select = max_select
        self.description = description
        self.empty_message = empty_message
        self.status_rows = status_rows or []
        self.categories = categories or []
        self.other_toggles = other_toggles or []

# ==========================================
# 2. 建构器与内建资料库 (Builders & Presets)
# ==========================================

class CommonFilters:
    """内建常用的通用筛选器集合"""
    @staticmethod
    def work_filter() -> FilterDef:
        return FilterDef(
            _("工作"), [_("不限"), _("有"), _("无")],
            lambda npc_id, opt: True if opt == 0 else (handle_premise.handle_have_work(npc_id) == (opt == 1))
        )

    @staticmethod
    def fall_filter() -> FilterDef:
        def check_fall(npc_id, opt):
            if opt == 0: return True
            # 获取陷落状态，包含隶属为负数的判定
            level = attr_calculation.get_character_fall_level(npc_id, True)
            is_love = (level > 0)
            is_obey = (level < 0)
            if opt == 1: return not (is_love or is_obey)
            if opt == 2: return (is_love or is_obey)
            if opt == 3: return is_love
            if opt == 4: return is_obey
            return True
        return FilterDef(_("陷落"), [_("不限"), _("无"), _("有"), _("爱情"), _("隶属")], check_fall)

    @staticmethod
    def visitor_filter() -> FilterDef:
        return FilterDef(
            _("访客"), [_("不限"), _("是"), _("否")],
            lambda npc_id, opt: True if opt == 0 else (handle_premise.handle_self_visitor_flag_1(npc_id) == (opt == 1))
        )

    @staticmethod
    def daughter_filter() -> FilterDef:
        return FilterDef(
            _("女儿"), [_("不限"), _("是"), _("否")],
            lambda npc_id, opt: True if opt == 0 else (handle_premise.handle_self_is_player_daughter(npc_id) == (opt == 1))
        )

    @staticmethod
    def collection_filter() -> FilterDef:
        return FilterDef(
            _("收藏"), [_("不限"), _("是"), _("否")],
            lambda npc_id, opt: True if opt == 0 else (handle_premise.handle_find_self_is_favorite(npc_id) == (opt == 1))
        )


class CommonCategories:
    """内建常用的通用分类优先级集合"""

    @staticmethod
    def selected_priority(selected_ids: List[int], default_enabled: bool = True) -> CategoryDef:
        """输入：已选角色 ID 列表与默认开关状态；输出：已选优先分类；功能：让当前已选角色排在前面。"""
        return CategoryDef(
            _("已选优先"),
            lambda npc_id: 0 if npc_id in selected_ids else 1,
            default_enabled,
        )

    @staticmethod
    def favorite_priority(default_enabled: bool = False) -> CategoryDef:
        """输入：默认开关状态；输出：收藏优先分类；功能：让收藏角色排在前面。"""
        return CategoryDef(
            _("收藏优先"),
            lambda npc_id: 0 if cache.character_data[npc_id].chara_setting.get(2, 0) == 1 else 1,
            default_enabled,
        )

    @staticmethod
    def work_category(default_enabled: bool = False) -> CategoryDef:
        """输入：默认开关状态；输出：工作分类；功能：按角色当前工作类型分组。"""
        return CategoryDef(
            _("工作分类"),
            lambda npc_id: cache.character_data[npc_id].work.work_type,
            default_enabled,
        )


class CommonSorters:
    """内建常用的通用排序器集合"""

    @staticmethod
    def default_id() -> SorterDef:
        """输入：无；输出：默认 ID 排序器；功能：按角色 ID 升序排列。"""
        return SorterDef(_("默认ID"), lambda npc_id: npc_id)

    @staticmethod
    def from_columns(columns: List[ColumnDef]) -> List[SorterDef]:
        """输入：栏位列表；输出：栏位排序器列表；功能：为声明了排序键的栏位生成排序器。"""
        return [
            SorterDef(column.header, column.sort_key_func)
            for column in columns
            if column.sort_key_func is not None
        ]


class ColumnBuilder:
    """用于解析与建构栏位"""
    ABILITY_TYPE_MACROS = {"工作技能": 4, "基础属性": 3}
    
    @staticmethod
    def build_name_col(width: int = 24) -> ColumnDef:
        """预设的第一行：必定是名字按钮"""
        def render(npc_id: int, is_selected: Optional[bool]) -> List[draw.NormalDraw]:
            chara = cache.character_data[npc_id]
            id_str = str(chara.adv).rjust(4, '0')
            is_collected = handle_premise.handle_find_self_is_favorite(npc_id)
            star_str = "⭐" if is_collected else "  "

            # 勾选框逻辑
            prefix = f"[√]" if is_selected else ("   " if is_selected is not None else "")
            name_str = f"{prefix}[{id_str}]{star_str}{chara.name}"

            # 补齐空格
            pad_len = max(0, width - get_display_width(name_str))
            name_draw = draw.NormalDraw()
            name_draw.text = name_str + (" " * pad_len)
            return [name_draw]
        return ColumnDef(_("   干员"), width, render)

    @staticmethod
    def build_ability_col(
        ability_id: int,
        header_name: str,
        value_func: Optional[Callable[[int], int]] = None,
    ) -> ColumnDef:
        """动态生成能力栏位：格式 A  6 且保证颜色分离"""
        width = max(get_display_width(header_name), 6)

        def get_value(npc_id: int) -> int:
            return value_func(npc_id) if value_func else cache.character_data[npc_id].ability.get(ability_id, 0)

        def render(npc_id: int, is_selected: Optional[bool]) -> List[draw.NormalDraw]:
            val = get_value(npc_id)
            rank = attr_calculation.judge_grade(val)
            rank_color = f"level{rank.lower()}"

            draws = []
            
            # 1. 绘制带有颜色的 RANK 字母
            rank_draw = draw.NormalDraw()
            rank_draw.text = rank.ljust(2)
            rank_draw.style = rank_color
            draws.append(rank_draw)

            # 2. 数值保持固定起始列，保护竖杠不被染色
            val_str = f" {val}".rjust(3, " ")
            content_len = get_display_width(rank_draw.text) + get_display_width(val_str)
            padding = " " * max(0, width - content_len)

            val_draw = draw.NormalDraw()
            val_draw.text = f"{val_str}{padding}"
            draws.append(val_draw)
            
            return draws
        return ColumnDef(header_name, width, render, ability_id, get_value)

    @staticmethod
    def build_equipment_col(width: int = 6) -> ColumnDef:
        """输入：栏位宽度；输出：装备状态栏位；功能：显示干员装备状态与对应颜色。"""
        def render(npc_id: int, _is_selected: Optional[bool]) -> List[draw.NormalDraw]:
            equipment_draw = draw.NormalDraw()
            equipment_draw.text = _("正常")
            if handle_premise.handle_self_equipment_damaged_ge_2(npc_id):
                equipment_draw.text = _("损坏")
                equipment_draw.style = "red"
            elif handle_premise.handle_self_equipment_maintenance_ge_2(npc_id):
                equipment_draw.text = _("完美")
                equipment_draw.style = "spring_green"
            return [equipment_draw]

        return ColumnDef(_("装备"), width, render)

    @staticmethod
    def build_work_col(width: int = 16) -> ColumnDef:
        """输入：栏位宽度；输出：当前工作栏位；功能：显示干员当前工作的名称。"""
        def render(npc_id: int, _is_selected: Optional[bool]) -> List[draw.NormalDraw]:
            work_draw = draw.NormalDraw()
            work_type_id = cache.character_data[npc_id].work.work_type
            work_draw.text = game_config.config_work_type[work_type_id].name
            return [work_draw]

        return ColumnDef(_("当前工作"), width, render)

    @classmethod
    def parse(
        cls,
        format_list: List[str],
        ability_value_factory: Optional[Callable[[int], Callable[[int], int]]] = None,
    ) -> List[ColumnDef]:
        """解析栏位宏，并可为能力栏注入按角色计算数值的工厂函数。"""
        columns = []
        for fmt_str in format_list:
            if fmt_str == "名字":
                columns.append(cls.build_name_col())
            elif fmt_str == "装备":
                columns.append(cls.build_equipment_col())
            elif fmt_str == "当前工作":
                columns.append(cls.build_work_col())
            elif fmt_str.startswith("@"):
                # 宏展开，直接解包整包的资料
                macro_type = fmt_str[1:]
                target_type = cls.ABILITY_TYPE_MACROS.get(macro_type, -1)
                
                if target_type != -1:
                    for ab_id, ab_data in game_config.config_ability.items():
                        if ab_data.ability_type == target_type:
                            col_name = ab_data.name.replace(_("技能"), "").replace(_("能力"), "")
                            value_func = ability_value_factory(ab_id) if ability_value_factory else None
                            columns.append(cls.build_ability_col(ab_id, col_name, value_func))
        return columns


# ==========================================
# 3. 泛用面板本体 (The Generic Panel Engine)
# ==========================================

class GenericCharacterListPanel:
    def __init__(self, config: GenericPanelConfig):
        """输入：GenericPanelConfig；输出：无；功能：初始化面板状态并验证配置。"""
        if config.mode not in {"SINGLE", "MULTI"}:
            raise ValueError(f"不支持的选人模式：{config.mode}")
        if not config.columns:
            raise ValueError("通用选人面板至少需要一个可点击的角色栏位")
        if config.max_select < 0:
            raise ValueError("最大可选人数不能小于 0")
        if any(not filter_def.options for filter_def in config.filters):
            raise ValueError("筛选器选项不能为空")
        if any(status.width < 0 for row in config.status_rows for status in row):
            raise ValueError("状态项宽度不能小于 0")

        self.config = config
        self.current_page = 0
        # 记录每个筛选器当前选中的 index
        self.filter_states = {idx: 0 for idx in range(len(config.filters))}
        self.current_sorter_idx = 0
        self.sorter_reverse_states = [sorter.reverse for sorter in config.sorters]
        self.category_states = [category.default_enabled for category in config.categories]
        self.other_toggle_states = [toggle.default_enabled for toggle in config.other_toggles]
        self.selected_ids = []

    def draw_and_get_result(self) -> Optional[List[int]]:
        """输入：无；输出：所选角色 ID 列表，取消时为 None；功能：绘制面板并处理选择。"""
        while True:
            title_draw = draw.TitleLineDraw(self.config.title, window_width)
            title_draw.draw()
            line_feed.draw()
            return_list = []

            # --- 1. 绘制顶部筛选区 ---
            if self.config.filters:
                filter_label = draw.NormalDraw()
                filter_label.text = _(" 筛选: ")
                filter_label.draw()

                for f_idx, f_def in enumerate(self.config.filters):
                    opt_idx = self.filter_states[f_idx]
                    opt_name = f_def.options[opt_idx]
                    btn_text = _("[{0}:{1}] ").format(f_def.name, opt_name)
                    btn_width = get_display_width(btn_text)
                    btn = draw.LeftButton(
                        btn_text, f"filter_{f_idx}", btn_width,
                        normal_style="gold_enrod" if opt_idx != 0 else "standard"
                    )
                    btn.draw()
                    return_list.append(btn.return_text)
                line_feed.draw()

            # --- 2. 绘制分类优先级开关 ---
            if self.config.categories:
                category_label = draw.NormalDraw()
                category_label.text = _(" 分类: ")
                category_label.draw()
                for category_idx, category in enumerate(self.config.categories):
                    btn_text = _("[{0}] ").format(category.name)
                    btn = draw.LeftButton(
                        btn_text,
                        f"category_{category_idx}",
                        get_display_width(btn_text),
                        normal_style="gold_enrod" if self.category_states[category_idx] else "standard",
                    )
                    btn.draw()
                    return_list.append(btn.return_text)
                line_feed.draw()

            # --- 3. 绘制排序区 ---
            if self.config.sorters:
                sort_label = draw.NormalDraw()
                sort_label.text = _(" 排序: ")
                sort_label.draw()

                for s_idx, s_def in enumerate(self.config.sorters):
                    arrow = "↓" if self.sorter_reverse_states[s_idx] else "↑"
                    btn_text = _("[{0} {1}] ").format(s_def.name, arrow if self.current_sorter_idx == s_idx else "")
                    btn_width = get_display_width(btn_text)
                    btn = draw.LeftButton(
                        btn_text, f"sorter_{s_idx}", btn_width,
                        normal_style="gold_enrod" if self.current_sorter_idx == s_idx else "standard"
                    )
                    btn.draw()
                    return_list.append(btn.return_text)
                line_feed.draw()

            # --- 4. 绘制其他选项开关 ---
            if self.config.other_toggles:
                other_label = draw.NormalDraw()
                other_label.text = _(" 其他: ")
                other_label.draw()
                for toggle_idx, toggle in enumerate(self.config.other_toggles):
                    toggle_text = ""
                    if toggle.show_state:
                        state_text = _("开") if self.other_toggle_states[toggle_idx] else _("关")
                        toggle_text = _("[{0}:{1}] ").format(toggle.name, state_text)
                    else:
                        toggle_text = _("[{0}] ").format(toggle.name)
                    btn = draw.LeftButton(
                        toggle_text,
                        f"other_{toggle_idx}",
                        get_display_width(toggle_text),
                        normal_style="gold_enrod" if self.other_toggle_states[toggle_idx] else "standard",
                    )
                    btn.draw()
                    return_list.append(btn.return_text)
                line_feed.draw()
                
            line_feed.draw()

            # --- 5. 资料流处理 (过滤与组合排序) ---
            filtered_pool = []
            for npc_id in self.config.data_pool:
                passed = True
                for f_idx, f_def in enumerate(self.config.filters):
                    opt_idx = self.filter_states[f_idx]
                    if not f_def.filter_func(npc_id, opt_idx):
                        passed = False
                        break
                if passed:
                    filtered_pool.append(npc_id)

            active_categories = [
                category
                for category_idx, category in enumerate(self.config.categories)
                if self.category_states[category_idx]
            ]
            active_sorter = self.config.sorters[self.current_sorter_idx] if self.config.sorters else None
            if active_sorter:
                filtered_pool.sort(
                    key=active_sorter.sort_key_func,
                    reverse=self.sorter_reverse_states[self.current_sorter_idx],
                )
            for category in reversed(active_categories):
                filtered_pool.sort(key=category.sort_key_func)

            # --- 6. 分页计算 ---
            items_per_page = 20
            total_pages = max(1, (len(filtered_pool) + items_per_page - 1) // items_per_page)
            if self.current_page >= total_pages: self.current_page = total_pages - 1
            if self.current_page < 0: self.current_page = 0

            start_idx = self.current_page * items_per_page
            end_idx = min(start_idx + items_per_page, len(filtered_pool))
            page_data = filtered_pool[start_idx:end_idx]

            # 根据当前页实际内容扩展栏宽，保证等级 EX、较长名称与表头使用同一列宽。
            rendered_rows = []
            column_widths = [max(col.width, get_display_width(col.header)) for col in self.config.columns]
            for npc_id in page_data:
                is_selected = (npc_id in self.selected_ids) if self.config.mode == "MULTI" else None
                rendered_columns = [col.render_func(npc_id, is_selected) for col in self.config.columns]
                for col_idx, column_draws in enumerate(rendered_columns):
                    rendered_width = sum(get_display_width(column_draw.text) for column_draw in column_draws)
                    column_widths[col_idx] = max(column_widths[col_idx], rendered_width)
                rendered_rows.append((npc_id, is_selected, rendered_columns))

            table_width = 2 + sum(width + 1 for width in column_widths)

            # 说明、动态状态与表头统一使用资料表格的总宽度。
            if self.config.description:
                description_draw = draw.NormalDraw()
                description_draw.text = f" {self.config.description}"
                description_draw.width = table_width
                description_draw.draw()
                line_feed.draw()

            for status_row in self.config.status_rows:
                status_values = []
                for status in status_row:
                    status_value = status.render_func()
                    if status_value is None:
                        continue
                    value_text, is_satisfied = status_value
                    status_text = f"{status.label}：{value_text}" if status.label else value_text
                    status_width = max(status.width, get_display_width(status_text))
                    status_values.append((status_text, is_satisfied, status_width))

                if not status_values:
                    continue
                left_align_row = any(status.left_align_row for status in status_row)
                spacer_width = 1 if left_align_row else 2
                row_width = 1 + max(0, len(status_values) - 1) * spacer_width + sum(value[2] for value in status_values)
                remaining_width = 0 if left_align_row else max(0, table_width - row_width)
                extra_width, extra_width_remainder = divmod(remaining_width, len(status_values)) if status_values else (0, 0)
                for status_idx, (status_text, is_satisfied, status_width) in enumerate(status_values):
                    status_width += extra_width + (1 if status_idx < extra_width_remainder else 0)
                    status_draw = draw.NormalDraw()
                    status_draw.text = (" " if status_idx == 0 else "") + attr_calculation.pad_display_width(
                        status_text,
                        status_width,
                    )
                    if is_satisfied is None:
                        status_draw.style = "standard"
                    else:
                        status_draw.style = "spring_green" if is_satisfied else "red"
                    status_draw.draw()
                    if status_idx < len(status_values) - 1:
                        spacer_draw = draw.NormalDraw()
                        spacer_draw.text = " " * spacer_width
                        spacer_draw.draw()
                line_feed.draw()

            line = draw.LineDraw("-", window_width)
            line.draw()

            header_text = "  " + "".join(
                f"{attr_calculation.pad_display_width(column.header, column_width)}|"
                for column, column_width in zip(self.config.columns, column_widths)
            )
            header_draw = draw.NormalDraw()
            header_draw.text = header_text + "\n"
            header_draw.width = table_width
            header_draw.draw()

            if not filtered_pool and self.config.empty_message:
                empty_draw = draw.NormalDraw()
                empty_draw.text = self.config.empty_message
                empty_draw.width = table_width
                empty_draw.draw()

            # --- 7. 绘制角色资料列 ---
            for npc_id, is_selected, rendered_columns in rendered_rows:
                space = draw.NormalDraw()
                space.text = "  "
                space.draw()

                for col_idx, (col, draws) in enumerate(zip(self.config.columns, rendered_columns)):
                    
                    # 只有第一列（通常是名字）我们把它做成可点击按钮
                    if col_idx == 0:
                        btn_text = "".join([d.text for d in draws])
                        btn_style = "gold_enrod" if is_selected else "standard"
                        btn = draw.LeftButton(btn_text, f"select_{npc_id}", column_widths[col_idx], normal_style=btn_style)
                        btn.draw()
                        return_list.append(btn.return_text)
                    else:
                        # 其它能力值列纯粹打印，颜色隔离确保绝对不染到分隔符
                        for d in draws:
                            d.draw()
                        padding_width = column_widths[col_idx] - sum(get_display_width(d.text) for d in draws)
                        if padding_width:
                            padding_draw = draw.NormalDraw()
                            padding_draw.text = " " * padding_width
                            padding_draw.draw()

                    # 独立画分隔符
                    bar = draw.NormalDraw()
                    bar.text = "|"
                    bar.draw()
                line_feed.draw()

            # 补齐空行
            for empty_idx in range(items_per_page - len(page_data)):
                line_feed.draw()

            # --- 8. 绘制底部控制区 ---
            line_feed.draw()
            line = draw.LineDraw("-", window_width)
            line.draw()

            # 分页控制分成三个等宽区域，使按钮与页数整体居中。
            page_control_width = max(1, window_width // 3)
            if self.current_page > 0:
                btn = draw.CenterButton(_("[上一页]"), "page_prev", page_control_width)
                btn.draw()
                return_list.append(btn.return_text)
            else:
                btn = draw.CenterDraw()
                btn.text = _("[上一页]")
                btn.style = "deep_gray"
                btn.width = page_control_width
                btn.draw()

            info = draw.CenterDraw()
            info.text = _("  [{0}/{1}页]  ").format(self.current_page + 1, total_pages)
            info.width = page_control_width
            info.draw()

            if self.current_page < total_pages - 1:
                btn = draw.CenterButton(_("[下一页]"), "page_next", page_control_width)
                btn.draw()
                return_list.append(btn.return_text)
            else:
                btn = draw.CenterDraw()
                btn.text = _("[下一页]")
                btn.style = "deep_gray"
                btn.width = page_control_width
                btn.draw()
            line_feed.draw()
            line_feed.draw()

            # 确认 / 返回按钮
            if self.config.mode == "MULTI":
                sel_count = len(self.selected_ids)
                max_sel = self.config.max_select
                btn_text = _("[确认选择 ({0}/{1})]").format(sel_count, max_sel if max_sel else "∞")
                confirm_btn = draw.CenterButton(btn_text, "confirm", window_width // 2, normal_style="spring_green" if sel_count > 0 else "standard")
                confirm_btn.draw()
                return_list.append(confirm_btn.return_text)

                back_btn = draw.CenterButton(_("[返回]"), "back", window_width // 2)
                back_btn.draw()
                return_list.append(back_btn.return_text)
            else:
                back_btn = draw.CenterButton(_("[返回]"), "back", window_width)
                back_btn.draw()
                return_list.append(back_btn.return_text)

            # --- 9. 事件处理中心 ---
            yrn = flow_handle.askfor_all(return_list)

            if yrn not in return_list:
                raise ValueError(f"通用选人面板收到无效选项：{yrn!r}")

            if yrn == "back":
                return None
            elif yrn == "confirm":
                if self.config.max_select and len(self.selected_ids) > self.config.max_select:
                    continue
                return self.selected_ids.copy()
            elif yrn == "page_prev":
                self.current_page -= 1
            elif yrn == "page_next":
                self.current_page += 1
            elif type(yrn) == str and yrn.startswith("filter_"):
                f_idx = int(yrn.split("_")[1])
                f_def = self.config.filters[f_idx]
                self.filter_states[f_idx] = (self.filter_states[f_idx] + 1) % len(f_def.options)
                self.current_page = 0
            elif type(yrn) == str and yrn.startswith("category_"):
                category_idx = int(yrn.split("_")[1])
                self.category_states[category_idx] = not self.category_states[category_idx]
                self.current_page = 0
            elif type(yrn) == str and yrn.startswith("other_"):
                toggle_idx = int(yrn.split("_")[1])
                self.other_toggle_states[toggle_idx] = not self.other_toggle_states[toggle_idx]
                toggle = self.config.other_toggles[toggle_idx]
                if toggle.on_toggle:
                    toggle.on_toggle(self.other_toggle_states[toggle_idx])
            elif type(yrn) == str and yrn.startswith("sorter_"):
                s_idx = int(yrn.split("_")[1])
                # 重复点击排序器，反转排序方向
                if self.current_sorter_idx == s_idx:
                    self.sorter_reverse_states[s_idx] = not self.sorter_reverse_states[s_idx]
                else:
                    self.current_sorter_idx = s_idx
                self.current_page = 0
            elif type(yrn) == str and yrn.startswith("select_"):
                npc_id = int(yrn.split("_")[1])
                if self.config.mode == "SINGLE":
                    return [npc_id]
                else:
                    if npc_id in self.selected_ids:
                        self.selected_ids.remove(npc_id)
                    else:
                        if self.config.max_select == 0 or len(self.selected_ids) < self.config.max_select:
                            self.selected_ids.append(npc_id)