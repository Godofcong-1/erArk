from typing import Dict, List, Tuple, Optional
from types import FunctionType
from Script.Core import cache_control, game_type, get_text, flow_handle, constant
from Script.Design import attr_calculation
from Script.UI.Moudle import draw
from Script.Config import game_config, normal_config
import random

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
TRADE_MAIN_RATE: float = 0.005
""" 主交易员每级话术带来的价格百分比调整 """


def _ensure_trade_setting(res_id: int) -> Dict[str, int]:
    """确保指定id资源的自动交易配置存在"""

    settings = cache.rhodes_island.resource_type_auto_trade_setting.setdefault(
        res_id,
        {
            "buy_on": False,
            "buy_stock": 0,
            "buy_price_percent": 100,
            "sell_on": False,
            "sell_stock": 0,
            "sell_price_percent": 100,
        },
    )
    for key in ("buy_on", "buy_stock", "buy_price_percent", "sell_on", "sell_stock", "sell_price_percent"):
        settings.setdefault(key, 0)
    return settings

def _get_resource_type_key(resouce_id: int) -> str:
    """获取资源类型并保证相关字典已初始化"""

    resouce_data = game_config.config_resouce[resouce_id]
    res_type = resouce_data.type
    cache.rhodes_island.resource_type_main_trader.setdefault(res_type, 0)
    _ensure_trade_setting(resouce_id)
    return res_type

def get_trade_resource_types() -> List[str]:
    """获取所有可管理的资源类型列表"""

    res_types: List[str] = []
    seen_type: set = set()
    for res_id in game_config.config_resouce:
        if res_id == 0:
            continue
        res_type = game_config.config_resouce[res_id].type
        if res_type in seen_type:
            continue
        seen_type.add(res_type)
        cache.rhodes_island.resource_type_main_trader.setdefault(res_type, 0)
        _ensure_trade_setting(res_id)
        res_types.append(res_type)
    return res_types

def check_specialty_trade_allowed(resouce_id: int, buy_flag: bool) -> bool:
    """
    判断资源在当前所在地能否按指定方向交易（特产只能在产地买入、在其他地区卖出）
    输入:
        resouce_id(int) 资源ID
        buy_flag(bool) 买入(True)/卖出(False)
    输出: bool 能否交易，非特产资源恒为True
    功能: 统一特产的买卖地点限制，手动交易、自动交易与面板显示共用
    """
    resouce_data = game_config.config_resouce[resouce_id]
    # 非特产资源不受所在地限制
    if resouce_data.type != _("特产"):
        return True
    # 是否身处该特产的产地国家
    in_origin = resouce_data.specialty == cache.rhodes_island.current_location[0]
    # 产地只能买入，异地只能卖出
    return in_origin if buy_flag else not in_origin

def calculate_trade_multiplier(resouce_id: int, buy_flag: bool) -> Tuple[float, float, float]:
    """
    计算交易价格乘数及主副交易员加成\n
    输入: resouce_id(int) 资源ID, buy_flag(bool) 买入(True)/卖出(False)]\n
    输出: (float乘数, float主交易员加成, float副交易员加成)
    """

    TRADE_SUB_RATE: float = 0.001
    """ 副交易员每级话术带来的价格百分比调整 """
    MIN_BUY_MULTIPLIER: float = 0.5
    """ 交易员调整的买入价格下限（为基础价格的百分比） """
    MAX_SELL_MULTIPLIER: float = 2.0
    """ 交易员调整的卖出价格上限（为基础价格的百分比） """

    res_type = _get_resource_type_key(resouce_id)
    trade_ids = cache.rhodes_island.trade_operator_ids_list
    main_id = cache.rhodes_island.resource_type_main_trader.get(res_type, 0)
    main_bonus = 0.0
    sub_bonus = 0.0
    if main_id in trade_ids and main_id > 0:
        ability_lv = cache.character_data[main_id].ability.get(40, 0)
        main_bonus = ability_lv * TRADE_MAIN_RATE
    for chara_id in trade_ids:
        if chara_id == main_id or chara_id not in cache.character_data:
            continue
        ability_lv = cache.character_data[chara_id].ability.get(40, 0)
        sub_bonus += ability_lv * TRADE_SUB_RATE
    total_bonus = main_bonus + sub_bonus
    if buy_flag:
        multiplier = max(MIN_BUY_MULTIPLIER, 1 - total_bonus)
    else:
        multiplier = min(MAX_SELL_MULTIPLIER, 1 + total_bonus)
    return multiplier, main_bonus, sub_bonus

def _adjust_supply_demand_after_trade(resouce_id: int, quantity: int, buy_flag: bool) -> None:
    """依据交易数量调整供需系数"""

    if quantity <= 0:
        return
    cache.rhodes_island.supply_demand_dict.setdefault(resouce_id, 1)
    # 步数必须是整数，浮点数量（如旧存档的浮点库存）会让下面的 range() 报错
    steps = int(quantity // 50)
    if steps <= 0:
        return
    for _step in range(steps):
        cur_sd = cache.rhodes_island.supply_demand_dict[resouce_id]
        today_total = cache.rhodes_island.today_trade_resource_count.get(resouce_id, 0)
        if buy_flag:
            delta_sd = 0.001 * 10 * (1 / cur_sd)
            delta_sd *= 1 + (today_total / 1000)
            cache.rhodes_island.supply_demand_dict[resouce_id] = round(min(5.0, cur_sd + delta_sd), 4)
        else:
            delta_sd = 0.001 * 10 * cur_sd
            delta_sd /= 1 + (today_total / 1000)
            cache.rhodes_island.supply_demand_dict[resouce_id] = round(max(0.1, cur_sd - delta_sd), 4)

def perform_trade(resouce_id: int, quantity: int, buy_flag: bool) -> Optional[Dict[str, int]]:
    """执行具体交易结算，返回实际成交情况"""

    # 交易数量统一取整：旧存档的库存与龙门币可能是浮点数（2025-10 前榨乳存入冰箱的母乳未取整，经流水线传到乳制品），
    #    浮点数量会让供需调整的 range() 报错，并把浮点继续带进库存与龙门币
    quantity = int(quantity)
    # 数量为0或负数直接返回无效
    if quantity <= 0:
        return None
    # 特产只能在产地买入、在其他地区卖出，手动交易与自动交易都经过这里
    if not check_specialty_trade_allowed(resouce_id, buy_flag):
        return None
    price, _percent = get_resouce_price(resouce_id, buy_flag)
    # 价格为0或负数直接返回无效
    if price <= 0:
        return None
    # 初始化资源库存
    cache.rhodes_island.materials_resouce.setdefault(resouce_id, 0)
    cache.rhodes_island.materials_resouce.setdefault(1, 0)

    result_quantity = quantity
    # 买入操作
    if buy_flag:
        capacity_left = int(cache.rhodes_island.warehouse_capacity - cache.rhodes_island.materials_resouce[resouce_id])
        # 仓库已满无法购买
        if capacity_left <= 0:
            return None
        result_quantity = min(result_quantity, capacity_left)
        if price > 0:
            affordable = int(cache.rhodes_island.materials_resouce[1] // price)
            result_quantity = min(result_quantity, affordable)
        if result_quantity <= 0:
            return None
        total_price = price * result_quantity
        cache.rhodes_island.materials_resouce[resouce_id] += result_quantity
        cache.rhodes_island.materials_resouce[1] -= total_price
        _adjust_supply_demand_after_trade(resouce_id, result_quantity, True)
    # 卖出操作
    else:
        available = int(cache.rhodes_island.materials_resouce[resouce_id])
        result_quantity = min(result_quantity, available)
        # 无法卖出任何数量
        if result_quantity <= 0:
            return None
        total_price = price * result_quantity
        cache.rhodes_island.materials_resouce[resouce_id] -= result_quantity
        cache.rhodes_island.materials_resouce[1] += total_price
        _adjust_supply_demand_after_trade(resouce_id, result_quantity, False)

    cache.rhodes_island.today_trade_resource_count.setdefault(resouce_id, 0)
    cache.rhodes_island.today_trade_resource_count[resouce_id] += result_quantity

    return {
        "quantity": result_quantity,
        "price": price,
        "total_price": price * result_quantity,
    }

def auto_trade_resources() -> None:
    """根据自动交易设置执行买卖"""

    if not cache.rhodes_island.trade_operator_ids_list:
        return

    summary_lines: List[str] = []
    for res_type in get_trade_resource_types():
        # 跳过无效或货币类资源
        if res_type in {"无", "货币"}:
            continue
        main_id = cache.rhodes_island.resource_type_main_trader.get(res_type, 0)
        if not main_id:
            continue

        for resouce_id, resouce_data in game_config.config_resouce.items():
            if resouce_id == 0 or resouce_data.type != res_type:
                continue
            settings = _ensure_trade_setting(resouce_id)
            buy_on = settings.get("buy_on", False)
            buy_stock = settings.get("buy_stock", 0)
            buy_percent = settings.get("buy_price_percent", 0)
            sell_on = settings.get("sell_on", False)
            sell_stock = settings.get("sell_stock", 0)
            sell_percent = settings.get("sell_price_percent", 0)
            cache.rhodes_island.materials_resouce.setdefault(resouce_id, 0)

            # 自动卖出
            if (
                sell_on and
                sell_stock >= 0 and
                sell_percent > 0 and
                cache.rhodes_island.materials_resouce[resouce_id] > sell_stock
            ):
                price_now, percent_sell = get_resouce_price(resouce_id, False)
                if percent_sell + 100 >= sell_percent:
                    need_qty = cache.rhodes_island.materials_resouce[resouce_id] - sell_stock
                    trade_ret = perform_trade(resouce_id, need_qty, False)
                    if trade_ret:
                        summary_lines.append(
                            _("  · 自动卖出{0} x {1}，单价{2}，总计{3}").format(
                                _(resouce_data.name),
                                trade_ret["quantity"],
                                trade_ret["price"],
                                trade_ret["total_price"],
                            )
                        )

            # 自动买入
            if (
                buy_on and
                buy_stock > 0 and
                buy_percent > 0 and
                resouce_data.cant_buy == 0 and
                cache.rhodes_island.materials_resouce[resouce_id] < buy_stock
            ):
                price_now, percent_buy = get_resouce_price(resouce_id, True)
                if percent_buy + 100 <= buy_percent:
                    need_qty = buy_stock - cache.rhodes_island.materials_resouce[resouce_id]
                    trade_ret = perform_trade(resouce_id, need_qty, True)
                    if trade_ret:
                        summary_lines.append(
                            _("  · 自动买入{0} x {1}，单价{2}，总计{3}").format(
                                _(resouce_data.name),
                                trade_ret["quantity"],
                                trade_ret["price"],
                                trade_ret["total_price"],
                            )
                        )

    if summary_lines:
        info_draw = draw.WaitDraw()
        info_draw_text = "\n"
        info_draw_text += _("○贸易部结算：\n")
        info_draw_text += "\n".join(summary_lines) + "\n"
        info_draw.text = info_draw_text
        info_draw.draw()

def get_resouce_price(resouce_id: int, buy_or_sell_flag: bool, self_check: bool = True) -> Tuple[int, float]:
    """
    获取指定资源的交易价格及波动百分比
    输入:
        resouce_id(int) 资源ID
        buy_or_sell_flag(bool) 买入(True)/卖出(False)
        self_check(bool) 是否进行自检，默认为True
    输出: (int价格, float波动百分比)
    功能: 返回价格和供需波动百分比
    """
    resouce_data = game_config.config_resouce[resouce_id]
    base_price = resouce_data.price
    # 非本地特产的价格为1.5倍（在产地按常规买入价买入，运到其他地区按1.5倍卖出，赚取差价）
    if resouce_data.type == _("特产") and resouce_data.specialty != cache.rhodes_island.current_location[0]:
        base_price *= 1.5
    else:
        base_price = 1.1 * base_price if buy_or_sell_flag else 0.9 * base_price
    cache.rhodes_island.supply_demand_dict.setdefault(resouce_id, 1)
    # 供需影响
    supply_demand = cache.rhodes_island.supply_demand_dict[resouce_id]
    # 交易员影响
    multiplier, tem1, tem2 = calculate_trade_multiplier(resouce_id, buy_or_sell_flag)
    # 总影响
    final_adjustment = supply_demand * multiplier
    # 计算最终价格
    price = base_price * final_adjustment
    # 买入价格不能低于卖出价格，卖出价格不能高于买入价格
    # 只在当地能反向交易时才约束：特产在同一地点不会既能买又能卖，若仍约束，异地特产的卖出价会被封顶在当地无法使用的买入价上，交易员加成反而会压低卖价
    self_check = self_check and check_specialty_trade_allowed(resouce_id, not buy_or_sell_flag)
    if buy_or_sell_flag and self_check:
        sell_price = get_resouce_price(resouce_id, False, self_check=False)[0]
        price = max(price, sell_price)
        final_adjustment = max(final_adjustment, sell_price / base_price)
    elif not buy_or_sell_flag and self_check:
        buy_price = get_resouce_price(resouce_id, True, self_check=False)[0]
        price = min(price, buy_price)
        final_adjustment = min(final_adjustment, buy_price / base_price)
    # 计算波动百分比（相对基础价格）
    percent = (final_adjustment - 1) * 100
    return int(price), percent

def daily_supply_demand_fluctuation():
    """
    每日供需关系自然波动
    输入: 无
    输出: 无
    功能: 按当前供需系数，随机调整每种资源的供需，模拟经济学规律
    """
    # 供需字典初始化
    supply_demand_dict = cache.rhodes_island.supply_demand_dict
    for res_id in game_config.config_resouce:
        # 跳过货币类（如龙门币）
        if res_id == 1:
            continue
        # 今日买入卖出数量归零
        cache.rhodes_island.today_trade_resource_count[res_id] = 0
        # 当前供需系数
        cur = supply_demand_dict.get(res_id, 1)
        # 经济学规律：
        # 1. 越偏离1，回归趋势越强（均值回归）
        # 2. 随机波动幅度与偏离程度相关
        # 3. 保证供需系数不为负
        # 回归因子（越远离1，回归越强）
        revert = (1 - cur) * 0.05
        # 随机波动（基础±0.005，偏离越大波动越大）
        rand_fluct = random.uniform(-0.005, 0.005) + random.uniform(-abs(cur-1)*0.02, abs(cur-1)*0.02)
        # 总变化
        delta = revert + rand_fluct
        new_val = max(0.1, cur + delta)
        supply_demand_dict[res_id] = round(new_val, 4)

    # 供需波动后尝试执行自动交易
    auto_trade_resources()

class Resource_Exchange_Line_Panel:
    """
    用于资源交易的面板对象
    Keyword arguments:
    width -- 绘制宽度
    """

    def __init__(self, width: int):
        """初始化绘制对象"""
        self.width: int = width
        """ 绘制的最大宽度 """
        self.now_panel = _("资源交易")
        """ 当前绘制的页面 """
        self.draw_list: List[draw.NormalDraw] = []
        """ 绘制的文本列表 """
        self.show_resource_type_dict: Dict = {_("材料"): False, _("药剂"): False, _("乳制品"): False, _("香水"): False, _("基建"): False, _("特产"): False}
        """ 显示的资源类型 """
        self.buy_or_sell_flag = True
        """ 交易状态，True为买入，False为卖出 """
        self.now_select_resouce_id = 11
        """ 当前选择的资源id，默认为11号资源（普通药材） """
        self.quantity_of_resouce = 0
        """ 交易数量，默认为0。正数代表买入，负数代表卖出 """

    def draw(self):
        """绘制对象"""
        
        title_text = _("资源交易")
        title_draw = draw.TitleLineDraw(title_text, self.width)

        while 1:
            line_feed.draw()
            return_list = []
            title_draw.draw()

            # 资源数据
            resouce_data = game_config.config_resouce[self.now_select_resouce_id] # 资源数据
            now_resouce_stock = cache.rhodes_island.materials_resouce[self.now_select_resouce_id] # 当前资源库存
            warehouse_capacity = cache.rhodes_island.warehouse_capacity # 仓库容量
            cant_buy_flag = True if resouce_data.cant_buy == 1 else False # 检测该商品是否可以购买
            money = cache.rhodes_island.materials_resouce[1] # 当前龙门币数量

            # 提取价格与加成数据用于显示
            buy_price, buy_percent = get_resouce_price(self.now_select_resouce_id, True)
            sell_price, sell_percent = get_resouce_price(self.now_select_resouce_id, False)
            multiplier, main_bonus, sub_bonus = calculate_trade_multiplier(self.now_select_resouce_id, True)

            # =======================================[ 资产与库存 ]=======================================
            info_title_draw = draw.NormalDraw()
            info_title_draw.text = _("【 资产与库存 】\n")
            info_title_draw.draw()
            line_feed.draw()
            
            info_draw = draw.NormalDraw()
            info_draw.text += _("  当前龙门币 : {0}\n").format(money)
            info_draw.draw()
            # 绘制交易信息与按钮对齐
            res_text = _("  交易资源   : {0}").format(resouce_data.name)
            res_draw = draw.NormalDraw()
            res_draw.text = attr_calculation.pad_display_width(res_text, int(self.width/3))
            res_draw.draw()

            button_text = _(" [更改交易资源] ")
            button_draw = draw.CenterButton(
                _(button_text),
                _("{0}").format(button_text),
                len(button_text) * 2,
                cmd_func=self.select_exchange_resouce,
            )
            return_list.append(button_draw.return_text)
            button_draw.draw()
            line_feed.draw()

            stock_draw = draw.NormalDraw()
            stock_draw.text = _("  库存状态   : 当前 {0} / 上限 {1}\n").format(now_resouce_stock, warehouse_capacity)
            if now_resouce_stock >= warehouse_capacity:
                stock_draw.style = "gold_enrod"
            stock_draw.draw()

            # 自动交易信息
            auto_draw = draw.NormalDraw()
            res_type_key = _get_resource_type_key(self.now_select_resouce_id)
            settings = _ensure_trade_setting(self.now_select_resouce_id)
            main_id = cache.rhodes_island.resource_type_main_trader.get(res_type_key, 0)
            
            auto_text = _("  自动交易   : ")
            if main_id:
                if settings["buy_on"]:
                    auto_text += _("买入至 {0}% / ").format(settings["buy_price_percent"])
                else:
                    auto_text += _("未设置自动买入 / ")
                if settings["sell_on"]:
                    auto_text += _("卖出至 {0}%").format(settings["sell_price_percent"])
                else:
                    auto_text += _("未设置自动卖出")
            else:
                auto_text += _("未任命主交易员无法设置")
                auto_draw.style = "gold_enrod"

            auto_draw.text = attr_calculation.pad_display_width(auto_text, int(self.width/3))
            auto_draw.draw()

            if main_id:
                auto_button_text = _(" [自动交易设置] ")
                auto_button = draw.CenterButton(
                    auto_button_text,
                    auto_button_text,
                    len(auto_button_text) * 2,
                    cmd_func=self.auto_trade_setting,
                    args=(self.now_select_resouce_id,),
                )
                return_list.append(auto_button.return_text)
                auto_button.draw()
            line_feed.draw()

            # ---------------------------------------------------------------------------------------------
            draw.LineDraw("-", window_width).draw()

            # =======================================[ 交易员与倍率分析 ]=======================================
            header_text = _("【 交易员与倍率分析 】")
            header_draw = draw.NormalDraw()
            header_draw.text = attr_calculation.pad_display_width(header_text, int(self.width/3))
            header_draw.draw()
            
            manage_button_text = _(" [交易员管理] ")
            manage_button = draw.CenterButton(
                manage_button_text,
                manage_button_text,
                len(manage_button_text) * 2,
                cmd_func=self.manage_trade_operator,
            )
            return_list.append(manage_button.return_text)
            manage_button.draw()
            line_feed.draw()
            line_feed.draw()
            
            trade_type_draw = draw.NormalDraw()
            trade_type_draw.text = _("  交易种类 : {0}").format(resouce_data.type)
            trade_type_draw.draw()
            line_feed.draw()
            
            main_trader_info = draw.NormalDraw()
            if main_id > 0:
                main_name = cache.character_data[main_id].name
            else:
                main_name = _("空缺")
                main_trader_info.style = "warning"
            
            main_trader_info.text = _("  主交易员 : {0} (基础加成: +{1:.1f}%)").format(main_name, main_bonus * 100)
            main_trader_info.draw()
            line_feed.draw()

            sub_ops = [cid for cid in cache.rhodes_island.trade_operator_ids_list if cid != main_id and cid in cache.character_data]
            sub_trader_info = draw.NormalDraw()
            sub_trader_info.text = _("  副交易员 : 共 {0} 人 (基础加成: +{1:.1f}%)\n").format(len(sub_ops), sub_bonus * 100)
            
            if sub_ops:
                sub_names = [cache.character_data[cid].name for cid in sub_ops]
                sub_trader_info.text += _("    - {0}\n").format(", ".join(sub_names))
            else:
                sub_trader_info.text += _("    - 暂无\n")
            sub_trader_info.draw()
            line_feed.draw()
                
            trade_info = draw.NormalDraw()
            trade_info.text += _("  综合倍率 : 买入 {0:+.1f}% / 卖出 {1:+.1f}%\n").format(buy_percent, sell_percent)
            trade_info.draw()

            # ---------------------------------------------------------------------------------------------
            draw.LineDraw("-", window_width).draw()

            # =======================================[ 交易详情与预算 ]=======================================
            budget_info_Title = draw.NormalDraw()
            budget_info_Title.text = _("【 交易详情与预算 】")
            budget_info_Title.draw()
            line_feed.draw()
            line_feed.draw()
            
            abs_qty = abs(self.quantity_of_resouce)
            action_str = _("买入") if self.quantity_of_resouce > 0 else _("卖出") if self.quantity_of_resouce < 0 else _("无")
            
            # 1. 当前交易数量
            qty_label = draw.NormalDraw()
            qty_label.text = _("  当前交易数量 : ")
            qty_label.draw()

            qty_value = draw.NormalDraw()
            qty_value.text = _("{0} {1}\n").format(action_str, abs_qty)
            qty_value.style = "light_sky_blue"
            qty_value.draw()
            
            # 2. 预计库存变化
            new_stock = now_resouce_stock + self.quantity_of_resouce
            sign = "+" if self.quantity_of_resouce >= 0 else "-"
            
            stock_label = draw.NormalDraw()
            stock_label.text = _("  预计库存变化 : ")
            stock_label.draw()

            stock_value = draw.NormalDraw()
            stock_value.text = _("{0} {1} {2}  =>  {3} / {4}\n\n").format(
                now_resouce_stock, sign, abs_qty, new_stock, warehouse_capacity
            )
            stock_value.draw()
            
            # 3. 买入价与卖出价
            buy_str = f"(+{buy_percent:.1f}%)" if buy_percent > 0 else f"({buy_percent:.1f}%)" if buy_percent < 0 else "(0%)"
            sell_str = f"(+{sell_percent:.1f}%)" if sell_percent > 0 else f"({sell_percent:.1f}%)" if sell_percent < 0 else "(0%)"

            price_buy = draw.NormalDraw()
            price_buy.text = _("  买入价: {0} 龙门币 {1}").format(buy_price, buy_str)
            if self.quantity_of_resouce > 0:
                price_buy.style = "light_sky_blue"
            price_buy.draw()
            
            price_mid = draw.NormalDraw()
            price_mid.text = _("  |  ")
            price_mid.draw()

            price_sell = draw.NormalDraw()
            price_sell.text = _("卖出价: {0} 龙门币 {1}\n").format(sell_price, sell_str)
            if self.quantity_of_resouce < 0:
                price_sell.style = "light_sky_blue"
            price_sell.draw()
            
            # 4. 预计交易总价
            total_label = draw.NormalDraw()
            total_value_count = draw.NormalDraw()
            total_value = draw.NormalDraw()
            total_value.style = "light_sky_blue"

            if self.quantity_of_resouce > 0:
                total_label.text = _("  预计买入总价: ")
                total_value_count.text = _("{0} * {1} = ").format(
                    buy_price, abs_qty, buy_price * abs_qty
                )
                total_value.text = _("{2} 龙门币").format(
                    buy_price, abs_qty, buy_price * abs_qty
                )
            elif self.quantity_of_resouce < 0:
                total_label.text = _("  预计卖出总价: ")
                total_value_count.text = _("{0} * {1} = ").format(
                    sell_price, abs_qty, sell_price * abs_qty
                )
                total_value.text = _("{2} 龙门币").format(
                    sell_price, abs_qty, sell_price * abs_qty
                )
            else:
                total_label.text = _("  预计交易总价: ")
                total_value_count.text = _("0 * 0 = ").format(money)
                total_value.text = _("0 龙门币")
            
            total_label.draw()
            total_value_count.draw()
            total_value.draw()
            line_feed.draw()
            
            money_left_text = draw.NormalDraw()
            money_left_text.text = _("  交易后剩余龙门币: ")
            money_left_text.draw()
            
            money_left_value = draw.NormalDraw()
            if self.quantity_of_resouce > 0:
                money_left = money - buy_price * abs_qty
                money_left_value.text = _("{0} - {1} = {2} 龙门币").format(money, buy_price * abs_qty, money_left)
            elif self.quantity_of_resouce < 0:
                money_left = money + sell_price * abs_qty
                money_left_value.text = _("{0} + {1} = {2} 龙门币").format(money, sell_price * abs_qty, money_left)
            else:
                money_left = money
                money_left_value.text = _("{0} - 0 = {1} 龙门币").format(money, money_left)
            money_left_value.draw()
            line_feed.draw()
            
            budget_warn = draw.NormalDraw()
            budget_warn.style = "gold_enrod"
            
            # 输出特殊提示
            if self.quantity_of_resouce > 0 and buy_price * abs_qty > money:
                budget_warn.text += _("  ●龙门币不足，无法以当前数量买入")
            # 如果是不可购买的则显示提示
            if cant_buy_flag:
                budget_warn.text += _("  ●该资源无法购买，只能卖出")
            # 特产的买卖地点限制提示
            if not check_specialty_trade_allowed(self.now_select_resouce_id, True):
                budget_warn.text += _("  ●特产只能在产地买入，在其他地区只能卖出")
            elif not check_specialty_trade_allowed(self.now_select_resouce_id, False):
                budget_warn.text += _("  ●本地特产只能买入，需要到其他地区才能卖出")

            budget_warn.draw()
            line_feed.draw()
            
            # =============================================================================================
            draw.LineDraw("=", window_width).draw()

            # =======================================[ 数量调节 ]=======================================
            adjust_draw = draw.NormalDraw()
            adjust_draw.text = _("【 数量调节 】\n  ")
            adjust_draw.draw()
            line_feed.draw()
            
            max_sell_btn = draw.CenterButton(_("[ ==================== 最大卖出 =================== ] "), _("最大卖出"), self.width / 3 - 3, cmd_func=self.settle_max_sell)
            return_list.append(max_sell_btn.return_text)
            max_sell_btn.draw()
            
            qty_value = draw.NormalDraw()
            qty_value.text = _("    {0} {1}").format(action_str, abs_qty)
            qty_value.text = attr_calculation.pad_display_width(qty_value.text, int(self.width/12))
            qty_value.style = "light_sky_blue"
            qty_value.draw()

            max_buy_btn = draw.CenterButton(_("  [ =================== 最大买入 =================== ] "), _("最大买入"), self.width / 3 - 3, cmd_func=self.settle_max_buy)
            return_list.append(max_buy_btn.return_text)
            max_buy_btn.draw()
            
            line_feed.draw()
            line_feed.draw()
            
            button_text_list = [" [ -1000 ] "," [ -100 ] ", " [ -10 ] ", " [ -1 ] "]
            for btn_text in button_text_list:
                btn = draw.CenterButton(
                    _(btn_text),
                    _("{0}").format(btn_text),
                    self.width / 12,
                    cmd_func=self.settle_quantity,
                    args=(btn_text,)
                )
                return_list.append(btn.return_text)
                btn.draw()
            
            button_text = _(" [ 重   置 ] ")
            reset_button = draw.CenterButton(
                _(button_text),
                _("{0}").format(button_text),
                self.width/12,
                cmd_func=self.reset_quantity,
            )
            return_list.append(reset_button.return_text)
            reset_button.draw()
            
            button_text_list = [" [ +1 ] ", " [ +10 ] ", " [ +100 ] ", " [ +1000 ] "]
            for btn_text in button_text_list:
                btn = draw.CenterButton(
                    _(btn_text),
                    _("{0}").format(btn_text),
                    self.width / 12,
                    cmd_func=self.settle_quantity,
                    args=(btn_text,)
                )
                return_list.append(btn.return_text)
                btn.draw()
            line_feed.draw(); line_feed.draw()

            # 以下情况绘制确认买入按钮
            # 钱足够且该资源可以买入，特产需身处产地
            if self.quantity_of_resouce > 0:
                if money >= buy_price * abs_qty and not cant_buy_flag and check_specialty_trade_allowed(self.now_select_resouce_id, True):
                    buy_button = draw.CenterButton(
                        _("[确认买入]"),
                        _("确认买入"),
                        self.width,
                        cmd_func=self.execute_trade,
                        normal_style="gold_enrod",
                    )
                    buy_button.draw()
                    return_list.append(buy_button.return_text)

            # 以下情况绘制确认卖出按钮
            # 库存大于等于预定卖出的资源数量，且卖出资源不是特产或不是本地特产
            elif self.quantity_of_resouce < 0:
                if (now_resouce_stock >= abs_qty) and check_specialty_trade_allowed(self.now_select_resouce_id, False):
                    sell_button = draw.CenterButton(
                        _("[确认卖出]"),
                        _("确认卖出"),
                        self.width,
                        cmd_func=self.execute_trade,
                        normal_style="gold_enrod",
                    )
                    sell_button.draw()
                    return_list.append(sell_button.return_text)
            
            line_feed.draw()
            
            # =============================================================================================
            draw.LineDraw("=", window_width).draw()
            
            back_draw = draw.CenterButton(_("[返回]"), _("返回"), self.width)
            back_draw.draw()
            line_feed.draw()
            return_list.append(back_draw.return_text)

            yrn = flow_handle.askfor_all(return_list)
            if yrn == back_draw.return_text:
                cache.now_panel_id = constant.Panel.IN_SCENE
                break

    def execute_trade(self, buy_or_sell_flag: bool = None):
        """
        执行资源交易
        输入: 无
        输出: 无
        功能: 根据当前买入/卖出状态和数量，结算资源与龙门币变动
        """
        if self.quantity_of_resouce == 0:
            return
            
        buy_or_sell_flag = self.quantity_of_resouce > 0
        actual_req_quantity = abs(self.quantity_of_resouce)
        
        trade_result = perform_trade(self.now_select_resouce_id, actual_req_quantity, buy_or_sell_flag)
        if not trade_result:
            info_draw = draw.WaitDraw()
            info_draw.text = _("\n交易未能执行，请检查资金、仓库或库存限制。\n")
            info_draw.draw()
            line_feed.draw()
            return

        price = trade_result["price"]
        actual_quantity = trade_result["quantity"]
        total_price = trade_result["total_price"]
        money_delta = "-" + str(total_price) if buy_or_sell_flag else "+" + str(total_price)
        resource_delta = "+" + str(actual_quantity) if buy_or_sell_flag else "-" + str(actual_quantity)

        info_draw = draw.WaitDraw()
        info_draw_text = _("\n交易成功！\n当前龙门币数量：{0}({1})\n资源{2}数量：{3}/{4}({5})\n").format(
            cache.rhodes_island.materials_resouce[1],
            money_delta,
            game_config.config_resouce[self.now_select_resouce_id].name,
            cache.rhodes_island.materials_resouce[self.now_select_resouce_id],
            cache.rhodes_island.warehouse_capacity,
            resource_delta,
        )
        if actual_quantity != actual_req_quantity:
            info_draw_text += _("(本次实际成交{0}单位)\n").format(actual_quantity)
        info_draw.text = info_draw_text
        info_draw.draw()
        line_feed.draw()
        self.quantity_of_resouce = 0

    def manage_trade_operator(self):
        """交易员管理界面"""

        from Script.Design import basement
        from Script.UI.Panel import manage_basement_panel

        while 1:
            basement.update_work_people()
            title = draw.TitleLineDraw(_("交易员管理"), self.width)
            title.draw()
            return_list = []

            info = draw.NormalDraw()
            info.text = _("当前交易相关干员数量：{0}").format(len(cache.rhodes_island.trade_operator_ids_list))
            info.draw()
            line_feed.draw()

            adjust_button_text = _("[交易员增减]")
            adjust_button = draw.CenterButton(
                adjust_button_text,
                adjust_button_text,
                len(adjust_button_text) * 2,
                cmd_func=manage_basement_panel.change_npc_work_out,
                args=(self.width, [111]),
            )
            return_list.append(adjust_button.return_text)
            adjust_button.draw()
            line_feed.draw(); line_feed.draw()

            trade_types = get_trade_resource_types()
            main_ids = set()
            for res_type in trade_types:
                # 跳过无效或货币类资源
                if res_type in {_("无"), _("货币")}:
                    continue
                res_type_name = attr_calculation.pad_display_width(res_type, 8, align="center")
                main_id = cache.rhodes_island.resource_type_main_trader.get(res_type, 0)
                if main_id:
                    main_ids.add(main_id)
                main_name = cache.character_data[main_id].name if main_id > 0 else _("空缺")
                abi_lv = cache.character_data[main_id].ability.get(40,0)
                abi_lv_text = _("(话术lv{0})").format(abi_lv) if main_id != 0 else ""
                row = draw.NormalDraw()
                row.text = _("{0} 主交易员：{1}").format(res_type_name, main_name, abi_lv_text)
                row.draw()

                assign_button = draw.CenterButton(
                    _("[任命]"),
                    f"assign_{res_type}",
                    len(_("[任命]")) * 2,
                    cmd_func=self.assign_main_trader,
                    args=(res_type,),
                )
                return_list.append(assign_button.return_text)
                assign_button.draw()

                clear_button = draw.CenterButton(
                    _("[清空]"),
                    f"clear_{res_type}",
                    len(_("[清空]")) * 2,
                    cmd_func=self.clear_main_trader,
                    args=(res_type,),
                )
                return_list.append(clear_button.return_text)
                clear_button.draw()
                line_feed.draw()

            line_feed.draw()
            other_ops = [cid for cid in cache.rhodes_island.trade_operator_ids_list if cid not in main_ids and cid in cache.character_data]
            sub_draw = draw.NormalDraw()
            if other_ops:
                other_names = []
                for c in other_ops:
                    chara = cache.character_data[c]
                    abi_lv = chara.ability.get(40, 0)
                    other_names.append(_("{chara_name}(话术lv{abi_lv})").format(chara_name=chara.name, abi_lv=abi_lv))
                sub_draw.text = _("副交易员：") + "、".join(other_names) + "\n"
            else:
                sub_draw.text = _("副交易员：暂无\n")
            sub_draw.draw()
            line_feed.draw()

            back_button = draw.CenterButton(_("[返回]"), _("返回"), self.width)
            return_list.append(back_button.return_text)
            back_button.draw()
            line_feed.draw()

            choice = flow_handle.askfor_all(return_list)
            if choice == back_button.return_text:
                break

    def clear_main_trader(self, res_type: str):
        """清空指定资源类型的主交易员"""

        cache.rhodes_island.resource_type_main_trader[res_type] = 0

    def assign_main_trader(self, res_type: str):
        """任命指定资源类型的主交易员"""

        from Script.Design import basement
        from Script.UI.Panel import generic_chara_panel

        basement.update_work_people()
        target_type = res_type

        candidate_ids = sorted(
            {
                npc_id
                for npc_id in cache.rhodes_island.trade_operator_ids_list
                if npc_id != 0 and npc_id in cache.character_data
            }
        )
        ability_column = generic_chara_panel.ColumnBuilder.build_ability_col(40, _("话术"))

        def render_trade_bonus(npc_id: int, is_selected: Optional[bool]) -> List[draw.NormalDraw]:
            """输入：角色 ID 与选择状态；输出：交易加成栏位；功能：显示该角色担任主交易员时的基础加成。"""
            bonus_draw = draw.NormalDraw()
            bonus_draw.text = f"+{cache.character_data[npc_id].ability.get(40, 0) * TRADE_MAIN_RATE * 100:.1f}%"
            return [bonus_draw]

        current_main = cache.rhodes_island.resource_type_main_trader.get(target_type, 0)
        current_main_name = cache.character_data[current_main].name if current_main in cache.character_data and current_main else _("空缺")
        config = generic_chara_panel.GenericPanelConfig(
            title=_("任命【{0}】的主交易员").format(_(target_type)),
            mode="SINGLE",
            columns=[
                generic_chara_panel.ColumnBuilder.build_name_col(),
                ability_column,
                generic_chara_panel.ColumnDef(_("交易加成"), 10, render_trade_bonus),
            ],
            filters=[
                generic_chara_panel.CommonFilters.fall_filter(),
                generic_chara_panel.CommonFilters.daughter_filter(),
                generic_chara_panel.CommonFilters.collection_filter(),
            ],
            sorters=[
                generic_chara_panel.CommonSorters.default_id(),
                generic_chara_panel.SorterDef(
                    _("话术"),
                    lambda npc_id: (cache.character_data[npc_id].ability.get(40, 0), npc_id),
                    reverse=True,
                )
            ],
            categories=[
                generic_chara_panel.CommonCategories.favorite_priority(),
            ],
            data_pool=candidate_ids,
            description=_("当前主交易员：{0}\n请选择一名交易员担任【{1}】的主交易员。").format(current_main_name, _(target_type)),
            empty_message=_("当前没有可任命的交易员，请先安排干员担任贸易相关工作。"),
        )
        selected_ids = generic_chara_panel.GenericCharacterListPanel(config).draw_and_get_result()
        if selected_ids:
            self._do_assign_main_trader(target_type, selected_ids[0])

    def _do_assign_main_trader(self, res_type: str, chara_id: int):
        """执行主交易员任命/撤销操作"""

        if chara_id not in cache.rhodes_island.trade_operator_ids_list:
            return
        current = cache.rhodes_island.resource_type_main_trader.get(res_type, 0)
        if current == chara_id:
            cache.rhodes_island.resource_type_main_trader[res_type] = 0
        else:
            cache.rhodes_island.resource_type_main_trader[res_type] = chara_id

    def auto_trade_setting(self, res_id: int):
        """调整指定资源类型的自动交易设置"""

        target_type = _get_resource_type_key(res_id)
        resource_data = game_config.config_resouce[res_id]
        while 1:
            settings = _ensure_trade_setting(res_id)
            title = draw.TitleLineDraw(_("自动交易设置 - {0}").format(resource_data.name), self.width)
            title.draw()
            return_list = []

            main_id = cache.rhodes_island.resource_type_main_trader.get(target_type, 0)
            info_draw = draw.NormalDraw()
            if not main_id:
                info_draw.text = _("当前资源类型尚未任命主交易员，无法配置自动交易。\n")
                info_draw.draw()
                back_button = draw.CenterButton(_("[返回]"), _("返回"), self.width)
                return_list.append(back_button.return_text)
                back_button.draw()
                line_feed.draw()
                choice = flow_handle.askfor_all(return_list)
                if choice == back_button.return_text:
                    break
                continue

            # 显示当前资源的名称与库存量
            current_stock = cache.rhodes_island.materials_resouce.get(res_id, 0)
            stock_draw = draw.NormalDraw()
            stock_draw.text = _("当前资源：{0}，库存量：{1}\n").format(resource_data.name, current_stock)
            stock_draw.draw()
            line_feed.draw()

            # 按钮列表
            stock_buttons = [(" [-1000] ", -1000), (" [-100] ", -100), (" [-10] ", -10), (" [-1] ", -1), (" [+1] ", 1), (" [+10] ", 10), (" [+100] ", 100), (" [+1000] ", 1000)]
            price_buttons = [(" [-20%] ", -20), (" [-5%] ", -5), (" [-1%] ", -1), (" [+1%] ", 1), (" [+5%] ", 5), (" [+20%] ", 20)]

            # 自动买入开关
            buy_on_button_text = _("[自动买入：{0}]").format(_("开启") if settings["buy_on"] else _("关闭"))
            buy_on_button = draw.CenterButton(
                buy_on_button_text,
                f"{res_id}_buy_on_toggle",
                len(buy_on_button_text) * 2,
                cmd_func=self.toggle_auto_trade,
                args=(res_id, "buy_on"),
            )
            return_list.append(buy_on_button.return_text)
            buy_on_button.draw()
            line_feed.draw()
            # 如果买入开启，显示买入设置
            if settings["buy_on"]:
                # 买入库存
                stock_buy_draw = draw.NormalDraw()
                stock_buy_draw.text = ("{0}：").format(attr_calculation.pad_display_width(_("自动买入目标库存"), 20, align="center"))
                stock_buy_draw.text += str(settings["buy_stock"])
                stock_buy_draw.draw()
                for label, delta in stock_buttons:
                    button = draw.CenterButton(
                        _(label),
                        f"{res_id}_buy_stock_{label.strip()}",
                        len(label) * 2,
                        cmd_func=self.adjust_auto_trade_value,
                        args=(res_id, "buy_stock", delta, False, False),
                    )
                    return_list.append(button.return_text)
                    button.draw()
                reset_button = draw.CenterButton(
                    _("[重置]"),
                    f"{res_id}_buy_stock_reset",
                    len(_("[重置]")) * 2,
                    cmd_func=self.adjust_auto_trade_value,
                    args=(res_id, "buy_stock", 0, False, True),
                )
                return_list.append(reset_button.return_text)
                reset_button.draw()
                line_feed.draw()

                # 买入价格
                price_buy_draw = draw.NormalDraw()
                price_buy_draw.text = ("{0}：").format(attr_calculation.pad_display_width(_("自动买入触发价格"), 20, align="center"))
                price_buy_draw.text += ("{0}%").format(settings["buy_price_percent"])
                price_buy_draw.draw()
                for label, delta in price_buttons:
                    button = draw.CenterButton(
                        _(label),
                        f"{res_id}_buy_price_{label.strip()}",
                        len(label) * 2,
                        cmd_func=self.adjust_auto_trade_value,
                        args=(res_id, "buy_price_percent", delta, True, False),
                    )
                    return_list.append(button.return_text)
                    button.draw()
                reset_button = draw.CenterButton(
                    _("[重置]"),
                    f"{res_id}_buy_price_reset",
                    len(_("[重置]")) * 2,
                    cmd_func=self.adjust_auto_trade_value,
                    args=(res_id, "buy_price_percent", 100, True, True),
                )
                return_list.append(reset_button.return_text)
                reset_button.draw()
                line_feed.draw()

                # 显示要进行的买入操作预览，当库存低于目标且价格低于触发价时，将买入至目标库存
                preview_buy_draw = draw.NormalDraw()
                preview_buy_draw_text = _("{0}：").format(attr_calculation.pad_display_width("买入操作预览", 20, align="center"))
                preview_buy_draw_text += _("在0点结算时，如果库存低于 {0} 且买价低于基准价的 {1}% 时，买入至库存为 {0} 。\n").format(settings["buy_stock"], settings["buy_price_percent"])
                preview_buy_draw.text = preview_buy_draw_text
                preview_buy_draw.draw()
            line_feed.draw()

            # 自动卖出开关
            sell_on_button_text = _("[自动卖出：{0}]").format(_("开启") if settings["sell_on"] else _("关闭"))
            sell_on_button = draw.CenterButton(
                sell_on_button_text,
                f"{res_id}_sell_on_toggle",
                len(sell_on_button_text) * 2,
                cmd_func=self.toggle_auto_trade,
                args=(res_id, "sell_on"),
            )
            return_list.append(sell_on_button.return_text)
            sell_on_button.draw()
            line_feed.draw()
            # 如果卖出开启，显示卖出设置
            if settings["sell_on"]:
                # 卖出库存
                stock_sell_draw = draw.NormalDraw()
                stock_sell_draw.text = ("{0}：").format(attr_calculation.pad_display_width(_("自动卖出目标库存"), 20, align="center"))
                stock_sell_draw.text += str(settings["sell_stock"])
                stock_sell_draw.draw()
                for label, delta in stock_buttons:
                    button = draw.CenterButton(
                        _(label),
                        f"{res_id}_sell_stock_{label.strip()}",
                        len(label) * 2,
                        cmd_func=self.adjust_auto_trade_value,
                        args=(res_id, "sell_stock", delta, False, False),
                    )
                    return_list.append(button.return_text)
                    button.draw()
                reset_button = draw.CenterButton(
                    _("[重置]"),
                    f"{res_id}_sell_stock_reset",
                    len(_("[重置]")) * 2,
                    cmd_func=self.adjust_auto_trade_value,
                    args=(res_id, "sell_stock", 0, False, True),
                )
                return_list.append(reset_button.return_text)
                reset_button.draw()
                line_feed.draw()

                # 卖出价格
                price_sell_draw = draw.NormalDraw()
                price_sell_draw.text = ("{0}：").format(attr_calculation.pad_display_width(_("自动卖出触发价格"), 20, align="center"))
                price_sell_draw.text += ("{0}%").format(settings["sell_price_percent"])
                price_sell_draw.draw()
                for label, delta in price_buttons:
                    button = draw.CenterButton(
                        _(label),
                        f"{res_id}_sell_price_{label.strip()}",
                        len(label) * 2,
                        cmd_func=self.adjust_auto_trade_value,
                        args=(res_id, "sell_price_percent", delta, True, False),
                    )
                    return_list.append(button.return_text)
                    button.draw()
                reset_button = draw.CenterButton(
                    _("[重置]"),
                    f"{res_id}_sell_price_reset",
                    len(_("[重置]")) * 2,
                    cmd_func=self.adjust_auto_trade_value,
                    args=(res_id, "sell_price_percent", 100, True, True),
                )
                return_list.append(reset_button.return_text)
                reset_button.draw()
                line_feed.draw()
                # 显示要进行的卖出操作预览，当库存高于目标且价格高于触发价时，将卖出至目标库存
                preview_sell_draw = draw.NormalDraw()
                preview_sell_draw_text = _("{0}：").format(attr_calculation.pad_display_width("卖出操作预览", 20, align="center"))
                preview_sell_draw_text += _("在0点结算时，如果库存高于 {0} 且卖价高于基准价的 {1}% 时，卖出至库存为 {0} 。\n").format(settings["sell_stock"], settings["sell_price_percent"])
                preview_sell_draw.text = preview_sell_draw_text
                preview_sell_draw.draw()

            line_feed.draw()
            back_button = draw.CenterButton(_("[返回]"), _("返回"), self.width)
            return_list.append(back_button.return_text)
            back_button.draw()
            line_feed.draw()

            choice = flow_handle.askfor_all(return_list)
            if choice == back_button.return_text:
                break

    def toggle_auto_trade(self, res_id: int, key: str):
        """切换自动交易配置的开关状态"""

        settings = _ensure_trade_setting(res_id)
        settings[key] = not settings.get(key, False)

    def adjust_auto_trade_value(self, res_id: int, key: str, delta: int, is_percent: bool = False, reset: bool = False):
        """调整自动交易配置的单个数值"""

        settings = _ensure_trade_setting(res_id)
        if reset:
            settings[key] = 0
            return

        new_value = settings.get(key, 0) + delta
        if new_value < 0:
            new_value = 0
        if is_percent:
            new_value = min(300, new_value)
        else:
            max_capacity = cache.rhodes_island.warehouse_capacity
            if max_capacity > 0:
                new_value = min(max_capacity, new_value)
        settings[key] = new_value

    def select_exchange_resouce(self):
        """选择交易资源"""
        while 1:

                line = draw.LineDraw("-", window_width)
                line.draw()
                line_feed.draw()
                info_draw = draw.NormalDraw()
                info_draw.width = window_width
                return_list = []

                resouce_now_data = game_config.config_resouce[self.now_select_resouce_id]

                info_text = _("当前的交易资源为：{0}").format(resouce_now_data.name)
                info_text += _("\n当前可以交易的资源有：\n")
                info_draw.text = info_text
                info_draw.draw()
                line_feed.draw()

                # 遍历全资源类型
                resouce_list = [_("材料"), _("药剂"), _("乳制品"), _("香水"), _("基建"), _("特产")]
                for resouce_type in resouce_list:

                    # 判断是否显示该类型的资源
                    if self.show_resource_type_dict[resouce_type]:
                        draw_text = f" ▼[{resouce_type}]"
                    else:
                        draw_text = f" ▶[{resouce_type}]"
                    button_draw = draw.LeftButton(
                    f"{draw_text}",
                    f"{resouce_type}",
                    len(draw_text) * 2,
                    cmd_func=self.settle_show_resource_type,
                    args=(resouce_type)
                    )
                    button_draw.draw()
                    return_list.append(button_draw.return_text)
                    line_feed.draw()

                    # 遍历该类型的资源
                    if not self.show_resource_type_dict[resouce_type]:
                        continue
                    for resouce_id in game_config.config_resouce:
                        resouce_data  = game_config.config_resouce[resouce_id]
                        if resouce_data.type == resouce_type:
                            # 特产商品仅在当地可以买入，其他地方只能卖出
                            if resouce_data.type == _("特产"):
                                if cache.rhodes_island.materials_resouce[resouce_id] == 0 and resouce_data.specialty != cache.rhodes_island.current_location[0]:
                                    continue
                            button_draw = draw.LeftButton(
                            f" [{str(resouce_id).rjust(3,'0')}]{resouce_data.name}：{resouce_data.info}",
                            f"\n{resouce_id}",
                            window_width ,
                            cmd_func=self.settle_now_select_resouce_id,
                            args=(resouce_id)
                            )
                            button_draw.draw()
                            return_list.append(button_draw.return_text)

                            now_text = _("\n      当前存量：{0}/{1}").format(cache.rhodes_island.materials_resouce[resouce_id], cache.rhodes_island.warehouse_capacity)
                            # 判断是否可以买入卖出（特产只显示当地可进行的方向）
                            if resouce_data.cant_buy == 0 and check_specialty_trade_allowed(resouce_id, True):
                                price_buy, percent_buy = get_resouce_price(resouce_id, True)
                                if percent_buy > 0:
                                    percent_str_buy = f"(+{percent_buy:.1f}%)"
                                elif percent_buy < 0:
                                    percent_str_buy = f"({percent_buy:.1f}%)"
                                else:
                                    percent_str_buy = "(0%)"
                                now_text += _("   买入:{0}龙门币/1单位 {1}").format(price_buy, percent_str_buy)
                            # 如果是卖出
                            if check_specialty_trade_allowed(resouce_id, False):
                                price_sell, percent_sell = get_resouce_price(resouce_id, False)
                                if percent_sell > 0:
                                    percent_str_sell = f"(+{percent_sell:.1f}%)"
                                elif percent_sell < 0:
                                    percent_str_sell = f"({percent_sell:.1f}%)"
                                else:
                                    percent_str_sell = ""
                                now_text += _("   卖出:{0}龙门币/1单位 {1}\n").format(price_sell, percent_str_sell)
                            else:
                                now_text += "\n"
                            info_draw.text = now_text
                            info_draw.draw()

                line_feed.draw()
                back_draw = draw.CenterButton(_("[返回]"), _("返回"), window_width)
                back_draw.draw()
                line_feed.draw()
                return_list.append(back_draw.return_text)
                yrn = flow_handle.askfor_all(return_list)
                if yrn in return_list and yrn not in resouce_list:
                    break

    def settle_now_select_resouce_id(self, resouce_id):
        """结算要交易的资源"""
        self.now_select_resouce_id = resouce_id

    def settle_quantity(self, button_text):
        """结算交易数量变更"""
        add_num = int(button_text[2:-2])
        self.quantity_of_resouce += add_num
        
        capacity_left = cache.rhodes_island.warehouse_capacity - cache.rhodes_island.materials_resouce[self.now_select_resouce_id]
        now_stock = cache.rhodes_island.materials_resouce[self.now_select_resouce_id]
        
        # 交易数量最大买入上限
        if self.quantity_of_resouce > capacity_left:
            self.quantity_of_resouce = capacity_left
        # 交易数量最大卖出下限 (负数)
        if self.quantity_of_resouce < -now_stock:
            self.quantity_of_resouce = -now_stock
            
    def settle_max_buy(self):
        """结算最大买入数量"""
        resouce_data = game_config.config_resouce[self.now_select_resouce_id]
        # 如果是不可购买的商品，或不在产地的特产，则直接跳过
        if resouce_data.cant_buy == 1 or not check_specialty_trade_allowed(self.now_select_resouce_id, True):
            return

        buy_price, _ = get_resouce_price(self.now_select_resouce_id, True)
        if buy_price <= 0:
            return
            
        money = cache.rhodes_island.materials_resouce[1]
        capacity_left = cache.rhodes_island.warehouse_capacity - cache.rhodes_island.materials_resouce[self.now_select_resouce_id]
        
        affordable = money // buy_price
        self.quantity_of_resouce = min(affordable, capacity_left)
        if self.quantity_of_resouce < 0:
            self.quantity_of_resouce = 0

    def settle_max_sell(self):
        """结算最大卖出数量"""
        # 产地的特产无法卖出，直接跳过
        if not check_specialty_trade_allowed(self.now_select_resouce_id, False):
            return
        self.quantity_of_resouce = -cache.rhodes_island.materials_resouce[self.now_select_resouce_id]

    def reset_quantity(self,):
        """重置资源交易数量"""
        self.quantity_of_resouce = 0

    def settle_buy_or_sell(self):
        """切换买入和卖出"""
        self.buy_or_sell_flag = not self.buy_or_sell_flag

    def settle_show_resource_type(self, resouce_type):
        """设置显示的资源类型"""
        self.show_resource_type_dict[resouce_type] = not self.show_resource_type_dict[resouce_type]