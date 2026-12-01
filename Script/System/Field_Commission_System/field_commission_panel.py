from typing import List, Optional
from types import FunctionType
from Script.Core import cache_control, game_type, get_text, flow_handle, constant
from Script.UI.Moudle import draw, panel
from Script.Config import game_config, normal_config
from Script.Design import game_time, attr_calculation, talk, handle_premise

from Script.System.Field_Commission_System.field_commission_function import get_commission_demand_and_reward, process_commission_text

cache: game_type.Cache = cache_control.cache
""" 游戏缓存数据 """
_: FunctionType = get_text._
""" 翻译api """
line_feed = draw.NormalDraw()
""" 换行绘制对象 """
line_feed.text = "\n"
line_feed.width = 1
window_width: int = normal_config.config_normal.text_width
""" 窗体宽度 """


class Field_Commission_Panel:
    """
    用于显示外勤委托界面面板对象
    Keyword arguments:
    width -- 绘制宽度
    """

    def __init__(self, width: int):
        """初始化绘制对象"""
        self.width: int = width
        """ 绘制的最大宽度 """
        self.now_panel = _("常规外勤")
        """ 当前绘制的页面 """
        self.draw_list: List[draw.NormalDraw] = []
        """ 绘制的文本列表 """
        self.send_npc_list = []
        """ 派遣人员列表 """
        self.send_vehicle_dict = {}
        """ 派遣载具字典 """

    def draw(self):
        """绘制对象"""

        title_text = _("外勤委托")
        commission_type_list = [_("常规外勤"), _("特殊外勤")]
        commission_type_list_len = int(self.width / len(commission_type_list))
        self.handle_panel = panel.PageHandlePanel([], CommissionDraw, 20, 1, self.width)

        title_draw = draw.TitleLineDraw(title_text, self.width)
        while 1:
            return_list = []
            title_draw.draw()

            # 绘制面板类型切换
            for commission_type in commission_type_list:
                if commission_type == self.now_panel:
                    now_draw = draw.CenterDraw()
                    now_draw.text = f"[{commission_type}]"
                    now_draw.style = "onbutton"
                    now_draw.width = commission_type_list_len
                    now_draw.draw()
                else:
                    now_draw = draw.CenterButton(
                        f"[{commission_type}]",
                        f"\n{commission_type}",
                        commission_type_list_len,
                        cmd_func=self.change_panel,
                        args=(commission_type,),
                    )
                    now_draw.draw()
                    return_list.append(now_draw.return_text)
            line_feed.draw()
            line = draw.LineDraw("+", self.width)
            line.draw()

            # 设施信息
            now_level = cache.rhodes_island.facility_level[14]
            facility_info_text = ""
            facility_info_text += _("○通用委托无论在哪里都可以接到，地区委托则需要罗德岛移动到对应地区时才可接到，能接到的委托等级与机库的等级有关\n")
            facility_info_text += _("○常规外勤委托可以多次反复完成，特殊外勤只能完成一次\n")
            facility_info_text += _("○罗德岛的移动：控制中枢-指挥室-导航，购买载具：机库-格纳库-管理载具\n")
            facility_info_text += _("○当前机库等级：{0}，最高可接到{1}级的委托\n").format(now_level, now_level + 1)

            facility_info_draw = draw.NormalDraw()
            facility_info_draw.text = facility_info_text
            facility_info_draw.draw()
            line = draw.LineDraw("+", self.width)
            line.draw()

            # 绘制提示信息
            info_text_list = [_("委托等级"), _("委托类型"), _("委托名称"), _("派遣人数与耗时天数"), _("需求类型"), _("奖励类型")]
            info_draw_len = int(self.width / len(info_text_list))
            for info_text in info_text_list:
                info_draw = draw.CenterDraw()
                info_draw.text = attr_calculation.pad_display_width(info_text, info_draw_len, "center")
                info_draw.width = info_draw_len
                info_draw.draw()
            line_feed.draw()
            line = draw.LineDraw("~", self.width)
            line.draw()

            # 获取当前国家的委托列表
            now_country_id = cache.rhodes_island.current_location[0]
            if now_country_id in game_config.config_commission_id_by_country:
                now_country_commision_list = game_config.config_commission_id_by_country[now_country_id]
            else:
                now_country_commision_list = []
            common_commision_list = game_config.config_commission_id_by_country[-1]
            # 根据委托的等级对委托列表进行排序
            now_country_commision_list.sort(key=lambda x: game_config.config_commission[x].level)
            common_commision_list.sort(key=lambda x: game_config.config_commission[x].level)
            all_commision_list = now_country_commision_list + common_commision_list

            # 绘制委托信息
            final_commision_list = []
            for commision_id in all_commision_list:
                commision_data = game_config.config_commission[commision_id]
                # 跳过非当前面板的委托
                if self.now_panel == _("常规外勤") and commision_data.special != 0:
                    continue
                if self.now_panel == _("特殊外勤") and commision_data.special == 0:
                    continue
                # 以下为非debug模式下会进行的跳过判断
                if not cache.debug_mode:
                    # 跳过未满足前置委托的委托
                    if commision_data.related_id != -1 and commision_data.related_id not in cache.rhodes_island.finished_field_commissions_set:
                        continue
                    # 特殊外勤只能接受一次
                    if commision_data.special != 0 and commision_id in cache.rhodes_island.finished_field_commissions_set:
                        continue
                    # 跳过已经关闭的委托
                    if commision_id in cache.rhodes_island.shut_down_field_commissions_set:
                        continue
                    # 跳过等级大于设施等级+1的委托
                    if commision_data.level > cache.rhodes_island.facility_level[14] + 1:
                        continue
                    # 跳过含有角色出场且还没有招募到该角色的角色类委托
                    # 委托类型（type）是翻译列，载入时已翻译，所以用翻译后的「角色」去比；需求（demand）不翻译，直接看原文前缀
                    if "c_" in commision_data.demand and commision_data.type == _("角色"):
                        chara_adv = int(commision_data.demand.split("_")[1])
                        for character_id in cache.npc_id_got:
                            if cache.character_data[character_id].adv == chara_adv:
                                break
                        else:
                            continue
                # 如果满足条件，则加入最终委托列表
                final_commision_list.append(commision_id)

            # 遍历最终委托列表，绘制委托信息
            self.handle_panel.text_list = final_commision_list
            self.handle_panel.update()
            self.handle_panel.draw()
            return_list.extend(self.handle_panel.return_list)

            line_feed.draw()
            back_draw = draw.CenterButton(_("[返回]"), _("返回"), window_width)
            back_draw.draw()
            return_list.append(back_draw.return_text)
            yrn = flow_handle.askfor_all(return_list)
            if yrn == back_draw.return_text:
                cache.now_panel_id = constant.Panel.IN_SCENE
                break

    def change_panel(self, building_type: str):
        """
        切换当前面板显示
        Keyword arguments:
        building_type -- 要切换的面板类型
        """

        self.now_panel = building_type

class CommissionDraw:
    """
    用于绘制外勤委托的绘制对象
    Keyword arguments:
    width -- 绘制宽度
    """

    def __init__(self, commission_id: int, width: int, is_button: bool, num_button: bool, button_id: int):
        """初始化绘制对象"""
        self.commission_id: int = commission_id
        """ 委托编号 """
        self.width: int = width
        """ 绘制的最大宽度 """
        self.is_button: bool = is_button
        """ 是否为按钮 """
        self.num_button: bool = num_button
        """ 是否为数字按钮 """
        self.button_id: int = button_id
        """ 按钮编号 """
        self.draw_text: str = ""
        """ 绘制文本 """
        self.button_return: str = ""
        """ 按钮返回文本 """
        self.send_npc_list = []
        """ 派遣人员列表 """
        self.send_vehicle_dict = {}
        """ 派遣载具字典 """

        info_text_list = ["委托等级", "委托类型", "委托名称", "派遣人数与耗时天数", "需求类型", "奖励类型"]
        # 修正文本宽度
        text_width = int((self.width - 1) / (len(info_text_list)))

        commission_data = game_config.config_commission[self.commission_id]
        # 委托信息
        commission_name = commission_data.name
        
        # 未完成的委托前面加星号
        if self.commission_id not in cache.rhodes_island.finished_field_commissions_set:
            commission_name = "⭐" + commission_name
            
        if self.commission_id in cache.rhodes_island.ongoing_field_commissions:
            commission_name += _("（进行中）")
            
        commission_name = attr_calculation.pad_display_width(commission_name, text_width, "center")
        commission_level = attr_calculation.pad_display_width(str(commission_data.level), text_width, "center")
        commission_type = attr_calculation.pad_display_width(commission_data.type, text_width, "center")
        commission_people = str(commission_data.people) + _("人")
        commission_time = str(commission_data.time) + _("天")
        commission_people_and_time = attr_calculation.pad_display_width(f"{commission_people}  {commission_time}", text_width, "center")
        demand_return_list = get_commission_demand_and_reward(self.commission_id, self.send_npc_list)
        reward_return_list = get_commission_demand_and_reward(self.commission_id, self.send_npc_list, True)
        
        commission_demand = attr_calculation.pad_display_width(demand_return_list[1], text_width, "center")
        # 列表为了排版对齐，这里奖励仍显示简略版类型(如：材料、金钱)
        commision_reward = attr_calculation.pad_display_width(reward_return_list[1], text_width, "center")
        # 最终文本
        commision_text = f"{commission_level}{commission_type}{commission_name}{commission_people_and_time}{commission_demand}{commision_reward}"

        # 可以进行的，绘制为按钮
        if self.commission_id not in cache.rhodes_island.ongoing_field_commissions:
            commision_draw = draw.LeftButton(
                commision_text,
                "\n" + commission_data.name,  # 返回时不带星号
                self.width,
                cmd_func=self.commision_info,
                args=(self.commission_id,),
            )
            self.button_return = commision_draw.return_text
        # 正在进行的，绘制为灰色文字
        else:
            commision_draw = draw.NormalDraw()
            commision_draw.text = commision_text
            commision_draw.width = self.width
            commision_draw.style = "deep_gray"
        self.draw_text = commision_draw.text
        self.now_draw = commision_draw

    def draw(self):
        """绘制对象"""
        self.now_draw.draw()


    def commision_info(self, commision_id: int):
        """
        显示委托详细信息
        Keyword arguments:
        commision_id -- 委托编号
        """

        # 委托信息
        commision_data = game_config.config_commission[commision_id]
        commision_name = commision_data.name
        
        # 委托介绍的名称加星号
        if commision_id not in cache.rhodes_island.finished_field_commissions_set:
            commision_name = "⭐" + commision_name
            
        commision_level = str(commision_data.level)
        commision_people = str(commision_data.people) + _("人")
        commision_time = str(commision_data.time) + _("天")
        commision_capacity_int = (commision_data.time - 1) * commision_data.people
        
        # [修改] 改为获取并列出实际报酬的全文
        reward_return_list = get_commission_demand_and_reward(commision_id, self.send_npc_list, True)
        commision_reward = reward_return_list[2] # 索引2为包含具体数值的full_text
        
        commision_description = commision_data.description
        # 将\n替换为换行符
        if "\\n" in commision_description:
            commision_description = commision_description.replace("\\n", "\n      ")

        # --- 解析委托的动态需求 (能力与特定干员) ---
        required_ability = {}
        required_chars_adv = []
        try:
            if commision_data.demand and commision_data.demand != "无" and str(commision_data.demand) != "-1":
                for d in str(commision_data.demand).split("&"):
                    parts = d.split("_")
                    if parts[0] == "a" and len(parts) >= 3:
                        required_ability[int(parts[1])] = int(parts[2])
                    elif parts[0] == "c" and len(parts) >= 2:
                        required_chars_adv.append(int(parts[1]))
        except Exception:
            pass # 容错处理

        # 派遣人员与载具
        self.send_npc_list = []
        self.send_vehicle_dict = {}

        while 1:
            # 获取当前干员满足的其他需求情况 (底层自带结算，用于判断逻辑)
            demand_return_list = get_commission_demand_and_reward(commision_id, self.send_npc_list)
            deman_satify = demand_return_list[0]

            return_list = []
            line = draw.LineDraw("-", self.width)
            line.draw()

            # 绘制委托基础信息
            info_draw = draw.NormalDraw()
            info_draw.text = _("\n委托名称：{0}").format(commision_name)
            info_draw.text += _("\n委托等级：{0}").format(commision_level)
            info_draw.text += _("\n耗时天数：{0}").format(commision_time)
            info_draw.text += _("\n奖励：{0}").format(commision_reward)
            info_draw.text += _("\n介绍：{0}").format(commision_description)
            info_draw.width = self.width
            info_draw.draw()

            # 计算载具总运载量
            now_capacity = 0 # 当前运载量
            for vehicle_id in self.send_vehicle_dict:
                now_capacity += game_config.config_vehicle[vehicle_id].capacity * self.send_vehicle_dict[vehicle_id]

            # 判定各项是否满足
            people_sat = len(self.send_npc_list) >= commision_data.people
            cap_sat = now_capacity >= commision_capacity_int
            all_satisfy = people_sat and cap_sat and deman_satify

            # 绘制派遣人员与载具列表
            info_draw_2_text = _("\n\n派遣人员：")
            if not self.send_npc_list:
                info_draw_2_text += _(" 无")
            for chara_id in self.send_npc_list:
                chara_data = cache.character_data[chara_id]
                chara_name = chara_data.name
                info_draw_2_text += f"  {chara_name}"
            
            info_draw_2_text += _("\n\n派遣载具：")
            if not self.send_vehicle_dict:
                info_draw_2_text += _(" 无")
            for vehicle_id in self.send_vehicle_dict:
                vehicle_name = game_config.config_vehicle[vehicle_id].name
                info_draw_2_text += f"  {vehicle_name} * {self.send_vehicle_dict[vehicle_id]}"
            
            # [修改] 增加耗时计算展示 (并显示在派遣载具下方)
            now_speed = 9
            if not self.send_vehicle_dict:
                now_speed = 1
            else:
                for vehicle_id in self.send_vehicle_dict:
                    v_speed = game_config.config_vehicle[vehicle_id].speed
                    now_speed = min(now_speed, v_speed)
                    
            if now_speed > 1:
                c_time_min = commision_data.time * 1440
                c_time_min = int(c_time_min * (0.9 ** now_speed))
                calc_day = round(c_time_min / 1440, 1)
            else:
                calc_day = commision_data.time
                
            info_draw_2_text += _("\n  (当前队伍速度: {0} ，预计耗时计算: {1}天)").format(now_speed, calc_day)
            
            info_draw_2_text += _("\n\n需求满足情况：\n")
            info_draw_2 = draw.NormalDraw()
            info_draw_2.text = info_draw_2_text
            info_draw_2.width = self.width
            info_draw_2.draw()

            # 绘制各项需求的达成度 (带颜色与A/B格式)
            p_text = _("  人数：{0} / {1}").format(len(self.send_npc_list), commision_data.people)
            p_draw = draw.NormalDraw()
            p_draw.text = p_text.ljust(15)
            p_draw.style = "spring_green" if people_sat else "red"
            p_draw.draw()

            c_text = _("  运量：{0} / {1} [{2}(天-1) * {3}(人)]").format(now_capacity, commision_capacity_int, commision_data.time - 1, commision_data.people)
            c_draw = draw.NormalDraw()
            c_draw.text = c_text.ljust(35)
            c_draw.style = "spring_green" if cap_sat else "red"
            c_draw.draw()
            
            line_feed.draw()

            demand_label = draw.NormalDraw()
            demand_label.text = _("  其他需求：")
            demand_label.draw()
            
            # 使用底层原生函数动态解析每一个需求（包含金钱、能力、限定角色等所有类型）
            demand_str = str(commision_data.demand)
            if not demand_str or demand_str == "无" or demand_str == "-1":
                d = draw.NormalDraw()
                d.text = _("无")
                d.style = "spring_green"
                d.draw()
            else:
                for part in demand_str.split("&"):
                    _temp_type, t_full, t_sat = process_commission_text(part, False, False, self.send_npc_list, "", "", True)
                    d = draw.NormalDraw()
                    d.text = f"[{t_full.strip()}] "
                    d.style = "spring_green" if t_sat else "red"
                    d.draw()

            line_feed.draw()

            # --- 调整派遣人员按钮 (未满足条件变黄) ---
            line_feed.draw()
            btn_npc_style = "standard" if (people_sat and deman_satify) else "gold_enrod"
            adjust_NPC_button_draw = draw.CenterButton(
                _("【调整派遣人员】"),
                _("调整派遣人员"),
                int(self.width / 2),
                cmd_func=self.adjust_send_npc,
                args=(commision_id,),
                normal_style=btn_npc_style
            )
            adjust_NPC_button_draw.draw()
            return_list.append(adjust_NPC_button_draw.return_text)

            # --- 调整使用载具按钮 (未满足条件变黄) ---
            btn_veh_style = "standard" if cap_sat else "gold_enrod"
            adjust_vehicle_button_draw = draw.CenterButton(
                _("【调整使用载具】"),
                _("调整使用载具"),
                int(self.width / 2),
                cmd_func=self.adjust_send_vehicle,
                args=(commision_capacity_int,),
                normal_style=btn_veh_style
            )
            adjust_vehicle_button_draw.draw()
            return_list.append(adjust_vehicle_button_draw.return_text)
            
            line_feed.draw()
            line_feed.draw()
            line.draw()

            # --- 执行委托按钮 (满足变绿且可点，不满足变灰不可点，占满单行) ---
            if all_satisfy:
                yes_draw = draw.CenterButton(
                    _("[执行委托]"),
                    _("执行委托"),
                    self.width,
                    cmd_func=self.send_commision,
                    args=(commision_id,),
                    normal_style="spring_green"
                )
                yes_draw.draw()
                return_list.append(yes_draw.return_text)
            else:
                yes_draw = draw.CenterDraw()
                yes_draw.text = _("[执行委托]")
                yes_draw.style = "deep_gray"
                yes_draw.width = self.width
                yes_draw.draw()

            line_feed.draw()
            
            # --- 返回按钮 (占满单行) ---
            back_draw = draw.CenterButton(_("[返回]"), _("返回"), self.width)
            back_draw.draw()
            return_list.append(back_draw.return_text)
            
            yrn = flow_handle.askfor_all(return_list)
            
            if yrn == _("执行委托") or yrn == back_draw.return_text:
                break

    def adjust_send_npc(self, commision_id: int):
        """输入：委托编号 int；输出：无；功能：用通用选人面板调整派遣人员。"""

        from Script.UI.Panel import generic_chara_panel

        commision_data = game_config.config_commission[commision_id]
        commision_people = commision_data.people

        # 只允许当前满足出勤条件的干员作为新候选；已选人员仍保留在列表中，以便取消选择。
        eligible_ids = []
        for npc_id in cache.npc_id_got:
            if npc_id == 0 or npc_id not in cache.character_data:
                continue
            if handle_premise.handle_self_visitor_flag_1(npc_id):
                continue
            if handle_premise.handle_is_assistant(npc_id):
                continue
            if handle_premise.handle_work_is_warden(npc_id):
                continue
            if not handle_premise.handle_normal_2(npc_id):
                continue
            if not handle_premise.handle_normal_7(npc_id):
                continue
            if handle_premise.handle_self_equipment_damaged_ge_3(npc_id):
                continue
            eligible_ids.append(npc_id)

        # 委托限定角色在符合出勤条件时自动加入派遣名单。
        required_chars_adv = set()
        demand_text = str(commision_data.demand)
        if demand_text and demand_text not in {"无", "-1"}:
            for demand in demand_text.split("&"):
                parts = demand.split("_")
                if parts[0] == "c" and len(parts) >= 2:
                    try:
                        required_chars_adv.add(int(parts[1]))
                    except ValueError:
                        continue
        for npc_id in eligible_ids:
            if cache.character_data[npc_id].adv in required_chars_adv and npc_id not in self.send_npc_list:
                self.send_npc_list.append(npc_id)

        if not hasattr(self, "lead_chara_id"):
            self.lead_chara_id = 0
        if self.lead_chara_id == 0 and self.send_npc_list:
            self.lead_chara_id = next((npc_id for npc_id in self.send_npc_list if npc_id != 0), 0)

        # 装备加成开关默认开启，并与技能显示和技能排序共用同一状态。
        equipment_bonus_enabled = [True]

        # 计算与原选人界面一致的装备修正能力值。
        def get_effective_ability(npc_id: int, ability_id: int) -> int:
            value = cache.character_data[npc_id].ability.get(ability_id, 0)
            if equipment_bonus_enabled[0]:
                if handle_premise.handle_self_equipment_maintenance_ge_2(npc_id) and value < 8:
                    value += 1
                if handle_premise.handle_self_equipment_damaged_ge_2(npc_id) and value > 0:
                    value -= 1
            return value

        # 以通用宏解析角色与工作技能栏，并注入装备加成数值计算。
        columns = generic_chara_panel.ColumnBuilder.parse(
            ["名字", "@工作技能"],
            ability_value_factory=lambda ability_id: lambda npc_id: get_effective_ability(npc_id, ability_id),
        )
        skill_columns = [column for column in columns if column.ability_id is not None]

        def render_equipment(npc_id: int, is_selected: bool) -> List[draw.NormalDraw]:
            equipment_draw = draw.NormalDraw()
            equipment_draw.text = _("正常")
            if handle_premise.handle_self_equipment_damaged_ge_2(npc_id):
                equipment_draw.text = _("损坏")
                equipment_draw.style = "red"
            elif handle_premise.handle_self_equipment_maintenance_ge_2(npc_id):
                equipment_draw.text = _("完美")
                equipment_draw.style = "spring_green"
            return [equipment_draw]

        def render_work(npc_id: int, is_selected: bool) -> List[draw.NormalDraw]:
            work_draw = draw.NormalDraw()
            work_type_id = cache.character_data[npc_id].work.work_type
            work_draw.text = game_config.config_work_type[work_type_id].name
            return [work_draw]

        columns.append(generic_chara_panel.ColumnDef(_("装备"), 6, render_equipment))
        columns.append(generic_chara_panel.ColumnDef(_("当前工作"), 16, render_work))

        # 分类开关可组合启用，并按配置顺序决定优先级。
        selection_state = {"ids": self.send_npc_list.copy()}
        filters = [
            generic_chara_panel.CommonFilters.work_filter(),
            generic_chara_panel.CommonFilters.fall_filter(),
            generic_chara_panel.CommonFilters.daughter_filter(),
            generic_chara_panel.CommonFilters.collection_filter(),
        ]
        categories = [
            generic_chara_panel.CategoryDef(
                _("已选优先"),
                lambda npc_id: 0 if npc_id in selection_state["ids"] else 1,
                default_enabled=True,
            ),
            generic_chara_panel.CategoryDef(
                _("收藏优先"),
                lambda npc_id: 0 if cache.character_data[npc_id].chara_setting.get(2, 0) == 1 else 1,
            ),
            generic_chara_panel.CategoryDef(
                _("工作分类"),
                lambda npc_id: cache.character_data[npc_id].work.work_type,
            ),
        ]
        sorters = [
            generic_chara_panel.SorterDef(_("默认ID"), lambda npc_id: npc_id),
        ]
        for column in skill_columns:
            ability_id = column.ability_id
            if ability_id is not None:
                sorters.append(
                    generic_chara_panel.SorterDef(
                        column.header,
                        lambda npc_id, current_ability_id=ability_id: get_effective_ability(npc_id, current_ability_id),
                    )
                )
        other_toggles = [
            generic_chara_panel.ToggleDef(
                _("装备加成"),
                default_enabled=True,
                show_state=True,
                on_toggle=lambda enabled: equipment_bonus_enabled.__setitem__(0, enabled),
            )
        ]

        # 保留已选人员（即使其状态刚变为不可出勤），以便玩家可以在本界面移除。
        data_pool = sorted(set(eligible_ids).union(npc_id for npc_id in self.send_npc_list if npc_id in cache.character_data))

        def render_demand_status(demand: str) -> tuple[str, bool]:
            """输入：委托需求字符串；输出：显示文本与是否满足；功能：重新计算该需求的动态进度。"""
            _item_type, full_text, satisfied = process_commission_text(demand, False, False, selection_state["ids"], "", "", True)
            return full_text.strip(), satisfied

        def get_draft_leader_id() -> int:
            """输入：无；输出：当前队长角色 ID 或 0；功能：计算暂定名单下的队长。"""
            if self.lead_chara_id != 0 and self.lead_chara_id in selection_state["ids"]:
                return self.lead_chara_id
            return next((npc_id for npc_id in selection_state["ids"] if npc_id != 0), 0)

        def render_demand_status_row(demand: str) -> tuple[str, bool]:
            """输入：委托需求字符串；输出：带括号的进度与达标状态；功能：生成单项委托需求显示。"""
            text, satisfied = render_demand_status(demand)
            return f"[{text}]", satisfied

        def render_roster_status() -> Optional[tuple[str, Optional[bool]]]:
            """输入：无；输出：暂定队伍信息或无；功能：只在有选人时显示队长与队员。"""
            leader_id = get_draft_leader_id()
            if not leader_id or leader_id not in cache.character_data:
                return None
            member_names = [
                cache.character_data[npc_id].name
                for npc_id in selection_state["ids"]
                if npc_id != 0 and npc_id != leader_id and npc_id in cache.character_data
            ]
            members_text = " ".join(member_names) if member_names else _("无")
            return _("队长：{0}  队员：{1}").format(cache.character_data[leader_id].name, members_text), None

        def render_demand_summary() -> tuple[str, bool]:
            """输入：无；输出：需求总状态标签与是否全部满足；功能：汇总人数和委托条件并显示图标。"""
            all_satisfied = len(selection_state["ids"]) >= commision_people
            if demand_text and demand_text not in {"无", "-1"}:
                all_satisfied = all_satisfied and all(
                    render_demand_status(demand)[1]
                    for demand in demand_text.split("&")
                )
            status_icon = "⭕" if all_satisfied else "❌"
            return f"{_('需求')}{status_icon}:", all_satisfied

        status_rows = [
            [
                generic_chara_panel.StatusDef(
                    "",
                    render_demand_summary,
                    left_align_row=True,
                ),
                generic_chara_panel.StatusDef(
                    "",
                    lambda: (
                        f"[{_('派遣人数')} {len(selection_state['ids'])}/{commision_people}]",
                        len(selection_state["ids"]) >= commision_people,
                    ),
                ),
            ]
        ]
        if demand_text and demand_text not in {"无", "-1"}:
            status_rows[0].extend(
                generic_chara_panel.StatusDef(
                    "",
                    lambda current_demand=demand: render_demand_status_row(current_demand),
                )
                for demand in demand_text.split("&")
            )
        status_rows.append([generic_chara_panel.StatusDef("", render_roster_status)])

        config = generic_chara_panel.GenericPanelConfig(
            title=_("调整派遣人员"),
            mode="MULTI",
            columns=columns,
            filters=filters,
            sorters=sorters,
            categories=categories,
            other_toggles=other_toggles,
            data_pool=data_pool,
            max_select=commision_people,
            description=_("无意识、重伤、特殊职位等状态的干员无法出勤。"),
            empty_message=_("当前没有符合出勤条件的干员。"),
            status_rows=status_rows,
        )
        selector = generic_chara_panel.GenericCharacterListPanel(config)
        selector.selected_ids = selection_state["ids"]
        selected_ids = selector.draw_and_get_result()

        # 返回键只放弃本次调整；确认键可以将空列表作为有效的清空选择。
        if selected_ids is None:
            return
        self.send_npc_list = selected_ids
        if self.lead_chara_id not in self.send_npc_list:
            self.lead_chara_id = next((npc_id for npc_id in self.send_npc_list if npc_id != 0), 0)

    def add_this_vehicle(self, vehicle_id: int):
        """
        增加一辆载具
        Keyword arguments:
        vehicle_id -- 载具id
        """
        if vehicle_id not in self.send_vehicle_dict:
            self.send_vehicle_dict[vehicle_id] = 1
        else:
            self.send_vehicle_dict[vehicle_id] += 1
        # 最大不会超过可派遣数量
        vehicle_count = cache.rhodes_island.vehicles[vehicle_id][0] - cache.rhodes_island.vehicles[vehicle_id][1]
        if self.send_vehicle_dict[vehicle_id] > vehicle_count:
            self.send_vehicle_dict[vehicle_id] = vehicle_count

    def reduce_this_vehicle(self, vehicle_id: int):
        """
        减少一辆载具
        Keyword arguments:
        vehicle_id -- 载具id
        """
        if vehicle_id in self.send_vehicle_dict:
            self.send_vehicle_dict[vehicle_id] -= 1
            if self.send_vehicle_dict[vehicle_id] <= 0:
                self.send_vehicle_dict.pop(vehicle_id)

    def send_commision(self, commision_id: int):
        """
        派遣委托
        Keyword arguments:
        commision_id -- 委托编号
        """
        from Script.Design import second_behavior

        commision_data = game_config.config_commission[commision_id]
        commision_people = commision_data.people
        if len(self.send_npc_list) < commision_people:
            return

        # 结算队长
        if self.lead_chara_id:
            # 将队长的id调为列表的第一位
            self.send_npc_list.remove(self.lead_chara_id)
            self.send_npc_list.insert(0, self.lead_chara_id)
            # 二段行为
            second_behavior.character_get_second_behavior(self.lead_chara_id, "start_field_commission_as_leader")
            talk.must_show_talk_check(self.lead_chara_id)

        # 初步预估时间
        commision_time = int(commision_data.time)
        new_time = game_time.get_sub_date(day=commision_time)

        # 消耗资源
        get_commission_demand_and_reward(commision_id, self.send_npc_list, False, True)
        # 遍历派遣人员，设为派遣状态，并离线
        from Script.Settle import default
        for character_id in self.send_npc_list:
            cache.character_data[character_id].sp_flag.field_commission = commision_id
            handle_premise.settle_chara_unnormal_flag(character_id, 7)
            default.handle_chara_off_line(character_id, 1, change_data = game_type.CharacterStatusChange(), now_time = cache.game_time)
        # 结算派遣的载具
        now_vehicle_list = []
        for vehicle_id in self.send_vehicle_dict:
            cache.rhodes_island.vehicles[vehicle_id][1] += self.send_vehicle_dict[vehicle_id]
            for i in range(self.send_vehicle_dict[vehicle_id]):
                now_vehicle_list.append(vehicle_id)
        
        # 结算速度对时间的影响
        min_speed = 9
        # [修改] 修复没带载具时原版默认算作9速的bug
        if not now_vehicle_list:
            min_speed = 1
            
        for vehicle_id in now_vehicle_list:
            vehicle_speed = game_config.config_vehicle[vehicle_id].speed
            min_speed = min(min_speed, vehicle_speed)
            
        # 如果有实际速度加成，则减少时间
        if min_speed > 1:
            commision_time_by_min = commision_time * 1440
            # 每点速度则将总时间乘以0.9
            commision_time_by_min = int(commision_time_by_min * (0.9 ** min_speed))
            new_time_by_speed = game_time.get_sub_date(minute=commision_time_by_min)
            new_day = round(commision_time_by_min / 1440, 1)
        # 如果没有实际速度加成，则不减少时间
        else:
            new_time_by_speed = new_time
            new_day = commision_time

        # 添加到进行中的委托
        cache.rhodes_island.ongoing_field_commissions[commision_id] = [self.send_npc_list, new_time_by_speed, now_vehicle_list]

        # 绘制委托信息
        draw_text = ""
        draw_text += _("\n\n已派遣 ")
        for character_id in self.send_npc_list:
            character_data = cache.character_data[character_id]
            character_name = character_data.name
            draw_text += f"{character_name} "
        draw_text += _("执行委托：")
        commision_name = commision_data.name
        draw_text += commision_name
        draw_text += _("，耗时：")
        draw_text += str(new_day)
        draw_text += _("天，将在 ")
        new_time_text = game_time.get_date_until_day(new_time_by_speed)
        draw_text += new_time_text
        draw_text += _(" 返回\n\n")
        info_draw = draw.WaitDraw()
        info_draw.text = draw_text
        info_draw.style = "gold_enrod"
        info_draw.width = window_width
        info_draw.draw()

        # 清空派遣人员与载具
        self.send_npc_list = []
        self.send_vehicle_dict = {}


    def adjust_send_vehicle(self, commision_capacity_int: int):
        """
        调整派遣载具
        Keyword arguments:
        commision_capacity_int -- 需要的载具运量
        """
        
        # 辅助函数：计算中英文混合字符串的显示宽度
        def get_display_width(text: str) -> int:
            return sum(2 if ord(c) > 127 else 1 for c in text)

        while 1:
            return_list = []
            line = draw.LineDraw("-", self.width)
            line.draw()

            # 绘制可派遣载具
            info_draw_2 = draw.NormalDraw()
            info_draw_2.text = _("\n 可派遣载具：\n\n")
            info_draw_2.width = self.width
            info_draw_2.draw()

            for vehicle_cid in cache.rhodes_island.vehicles:
                # 如果没有可以派遣的载具，则不绘制
                vehicle_count = cache.rhodes_island.vehicles[vehicle_cid][0] - cache.rhodes_island.vehicles[vehicle_cid][1]
                if vehicle_count <= 0:
                    continue
                
                vehicle_data = game_config.config_vehicle[vehicle_cid]
                vehicle_speed = str(vehicle_data.speed).rjust(2)
                vehicle_capacity = str(vehicle_data.capacity).rjust(3)
                vehicle_special = vehicle_data.special
                
                now_choice_count = 0
                if vehicle_cid in self.send_vehicle_dict:
                    now_choice_count = self.send_vehicle_dict[vehicle_cid]

                # 排版载具信息
                base_str = f"[{str(vehicle_cid).rjust(2,'0')}]{vehicle_data.name}"
                base_str = attr_calculation.pad_display_width(base_str, 24, "center")

                speed_str = _("速度:{0}").format(vehicle_speed)
                speed_str = attr_calculation.pad_display_width(speed_str, 16, "center")

                capacity_str = _("运载:{0}").format(vehicle_capacity)
                capacity_str = attr_calculation.pad_display_width(capacity_str, 16, "center")

                special_str = _("特效:{0}").format(vehicle_special)
                special_str = attr_calculation.pad_display_width(special_str, 16, "center")
                
                count_str = _("选定: {0}/{1}").format(now_choice_count, vehicle_count)
                count_str = attr_calculation.pad_display_width(count_str, 16, "center")
                
                draw_text = f" {base_str} | {speed_str} | {capacity_str} | {special_str} | {count_str}"

                info_draw = draw.NormalDraw()
                info_draw.text = draw_text
                # 有选择的载具标为橘色
                info_draw.style = "gold_enrod" if now_choice_count > 0 else "standard"
                info_draw.draw()

                # 增加一辆
                button_draw_add = draw.CenterButton(
                    _("[+1]"),
                    f"\n{vehicle_cid}+1",
                    6,
                    cmd_func=self.add_this_vehicle,
                    args=vehicle_cid,
                )
                button_draw_add.draw()
                return_list.append(button_draw_add.return_text)
                
                # 加上小空格分隔按钮
                space_draw = draw.NormalDraw()
                space_draw.text = " "
                space_draw.draw()

                # 减少一辆
                button_draw_sub = draw.CenterButton(
                    _("[-1]"),
                    f"\n{vehicle_cid}-1",
                    6,
                    cmd_func=self.reduce_this_vehicle,
                    args=vehicle_cid,
                )
                button_draw_sub.draw()
                return_list.append(button_draw_sub.return_text)

                line_feed.draw()

            now_capacity = 0 # 当前运载量
            now_speed = 99 # 当前速度
            now_effect = [] # 当前效果

            # 遍历已选择的载具
            for vehicle_id in self.send_vehicle_dict:
                vehicle_data = game_config.config_vehicle[vehicle_id]
                now_capacity += vehicle_data.capacity * self.send_vehicle_dict[vehicle_id]
                now_speed = min(now_speed, vehicle_data.speed)
                if vehicle_data.special != _("无") and vehicle_data.special not in now_effect:
                    now_effect.append(vehicle_data.special)
            
            # 如果没有选择载具，速度算作1
            if now_speed == 99:
                now_speed = 1

            # 遍历效果，输出效果文本
            effect_text = ""
            for effect in now_effect:
                effect_text += f"{effect} "
            if not effect_text:
                effect_text = _("无")

            # 结合当前速度与基础时间，计算实际消耗天数
            commision_data = game_config.config_commission[self.commission_id]
            if now_speed > 1:
                c_time_min = commision_data.time * 1440
                c_time_min = int(c_time_min * (0.9 ** now_speed))
                calc_day = round(c_time_min / 1440, 1)
            else:
                calc_day = commision_data.time

            # 绘制当前载具的总信息
            line_feed.draw()
            
            info_draw_1 = draw.NormalDraw()
            info_draw_1.text = _("\n 当前总运载量 / 需求运载量：")
            info_draw_1.draw()
            
            # 运量不足标红，足够标绿
            info_draw_cap = draw.NormalDraw()
            info_draw_cap.text = f"{now_capacity} / {commision_capacity_int}\n"
            info_draw_cap.style = "spring_green" if now_capacity >= commision_capacity_int else "red"
            info_draw_cap.draw()
            
            info_draw_3 = draw.NormalDraw()
            info_draw_3.text = _(" 当前队伍速度：{0} (预计耗时计算: {1}天)\n").format(now_speed, calc_day)
            info_draw_3.text += _(" 附加特殊效果：{0}\n").format(effect_text)
            info_draw_3.draw()

            line_feed.draw()
            line_feed.draw()
            back_draw = draw.CenterButton(_("[返回]"), _("返回"), window_width)
            back_draw.draw()
            return_list.append(back_draw.return_text)
            yrn = flow_handle.askfor_all(return_list)
            if yrn == back_draw.return_text:
                break
