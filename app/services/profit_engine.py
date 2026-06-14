"""
全链路利润精算引擎
整合 CEL 物流 + Ozon佣金 + 汇率 + 退货模型
"""
from app.config import settings
from app.services.cel_rates import calculate_cel_logistics


def calc_full_profit(
    purchase_price_cny: float,
    weight_g: float = 100,
    category: str = "default",
    selling_price_rub: float = 0,
    domestic_shipping_cny: float = None,
    packaging_cost_cny: float = None,
    profit_strategy: str = "profit",
    exchange_rate: float = None,
    return_rate: float = None,
    exchange_loss: float = None,
    length_cm: float = 0,
    width_cm: float = 0,
    height_cm: float = 0,
) -> dict:
    """正向计算：从成本推导售价"""
    domestic = domestic_shipping_cny if domestic_shipping_cny is not None else settings.default_domestic_shipping_cny
    packaging = packaging_cost_cny if packaging_cost_cny is not None else settings.default_packaging_cost_cny
    cny_to_rub = exchange_rate or settings.default_exchange_rate_cny_rub
    ret_rate = return_rate if return_rate is not None else settings.default_return_rate
    exc_loss = exchange_loss if exchange_loss is not None else settings.default_exchange_loss
    commission = settings.ozon_commission_rates.get(category, settings.ozon_commission_rates["default"])

    # CEL物流费 - 用估算售价来匹配合适渠道
    estimated_sell_price = selling_price_rub if selling_price_rub > 0 else (purchase_price_cny + domestic + packaging) * cny_to_rub * 1.8
    cel_result = calculate_cel_logistics(weight_g, estimated_sell_price, settings.cel_default_channel, length_cm, width_cm, height_cm)
    logistics_cny = cel_result["logistics_cny"]

    # 全链路成本 (CNY)
    total_cost_cny = purchase_price_cny + domestic + logistics_cny + packaging
    cost_with_returns_cny = total_cost_cny * (1 + ret_rate)
    cost_in_rub = cost_with_returns_cny * cny_to_rub * (1 + exc_loss)

    # 利润率目标
    targets = settings.profit_targets
    strategy_config = targets.get(profit_strategy, targets["profit"])
    target_profit_rate = (strategy_config["min_rate"] + strategy_config["max_rate"]) / 2

    # 建议售价
    suggested_price_rub = cost_in_rub / (1 - commission) * (1 + target_profit_rate)

    # 如果给了目标售价，用目标售价反推利润
    if selling_price_rub > 0:
        final_price = selling_price_rub
    else:
        final_price = suggested_price_rub

    commission_rub = final_price * commission
    profit_rub = final_price - cost_in_rub - commission_rub
    profit_cny = profit_rub / cny_to_rub
    actual_profit_rate = (profit_cny / total_cost_cny) if total_cost_cny > 0 else 0

    return {
        "cost_detail": {
            "purchase_cny": round(purchase_price_cny, 2),
            "domestic_shipping_cny": round(domestic, 2),
            "logistics_cny": round(logistics_cny, 2),
            "packaging_cny": round(packaging, 2),
            "total_cost_cny": round(total_cost_cny, 2),
            "total_cost_rub": round(cost_in_rub, 2),
        },
        "logistics": cel_result,
        "pricing": {
            "category": category,
            "commission_rate": f"{commission*100:.0f}%",
            "commission_rub": round(commission_rub, 2),
            "strategy": strategy_config["label"],
            "target_profit_rate": f"{target_profit_rate*100:.0f}%",
            "suggested_price_rub": round(suggested_price_rub, 0),
            "final_price_rub": round(final_price, 0),
        },
        "profit": {
            "profit_rub": round(profit_rub, 2),
            "profit_cny": round(profit_cny, 2),
            "actual_profit_rate": f"{actual_profit_rate*100:.1f}%",
        },
        "exchange": {
            "cny_to_rub": cny_to_rub,
            "return_rate": f"{ret_rate*100:.0f}%",
            "exchange_loss": f"{exc_loss*100:.0f}%",
        },
    }


def reverse_pricing(
    target_price_rub: float,
    purchase_price_cny: float,
    weight_g: float = 100,
    category: str = "default",
    domestic_shipping_cny: float = None,
    packaging_cost_cny: float = None,
    exchange_rate: float = None,
    return_rate: float = None,
    exchange_loss: float = None,
) -> dict:
    """反向计算：给定售价，判断是否有利可图"""
    result = calc_full_profit(
        purchase_price_cny=purchase_price_cny,
        weight_g=weight_g,
        category=category,
        selling_price_rub=target_price_rub,
        domestic_shipping_cny=domestic_shipping_cny,
        packaging_cost_cny=packaging_cost_cny,
        exchange_rate=exchange_rate,
        return_rate=return_rate,
        exchange_loss=exchange_loss,
    )

    actual_rate = float(result["profit"]["actual_profit_rate"].rstrip("%"))
    if actual_rate >= 20:
        verdict = "profit_ok"
        verdict_label = "利润良好 ✓"
    elif actual_rate >= 10:
        verdict = "profit_low"
        verdict_label = "利润偏低 ⚠"
    else:
        verdict = "loss_risk"
        verdict_label = "亏损风险 ✗"

    result["verdict"] = {"code": verdict, "label": verdict_label}
    return result


def calc_batch(products: list[dict]) -> list[dict]:
    """批量利润计算"""
    results = []
    for p in products:
        r = calc_full_profit(
            purchase_price_cny=p.get("purchase_price_cny", 0),
            weight_g=p.get("weight_g", 100),
            category=p.get("category", "default"),
            selling_price_rub=p.get("current_price_rub", 0),
            domestic_shipping_cny=p.get("domestic_shipping_cny"),
            packaging_cost_cny=p.get("packaging_cost_cny"),
            profit_strategy=p.get("profit_strategy", "profit"),
            exchange_rate=p.get("exchange_rate"),
            return_rate=p.get("return_rate"),
            length_cm=p.get("length_cm", 0),
            width_cm=p.get("width_cm", 0),
            height_cm=p.get("height_cm", 0),
        )
        r["sku"] = p.get("sku", "")
        r["title"] = p.get("title_ru", "")
        results.append(r)
    return results


def calculate_all_in_cost(
    purchase_price_cny: float,
    weight_g: float,
    selling_price_rub: float = 0,
    category: str = "default",
    domestic_shipping_cny: float = None,
    packaging_cost_cny: float = None,
    length_cm: float = 0,
    width_cm: float = 0,
    height_cm: float = 0,
) -> dict:
    """
    全链路成本精算 - 详细分解每一分钱去向
    返回成本分解、利润率分析、最低盈利售价
    """
    domestic = domestic_shipping_cny if domestic_shipping_cny is not None else settings.default_domestic_shipping_cny
    packaging = packaging_cost_cny if packaging_cost_cny is not None else settings.default_packaging_cost_cny
    cny_to_rub = settings.default_exchange_rate_cny_rub
    ret_rate = settings.default_return_rate
    exc_loss = settings.default_exchange_loss
    commission = settings.ozon_commission_rates.get(category, settings.ozon_commission_rates["default"])

    estimated_sell_price = selling_price_rub if selling_price_rub > 0 else (purchase_price_cny + domestic + packaging) * cny_to_rub * 1.8
    cel_result = calculate_cel_logistics(weight_g, estimated_sell_price, settings.cel_default_channel, length_cm, width_cm, height_cm)
    logistics_cny = cel_result["logistics_cny"]

    # 成本明细
    purchase = purchase_price_cny
    domestic_cost = domestic
    logistics_cost = logistics_cny
    packaging_cost = packaging
    return_cost = (purchase + domestic + logistics_cny + packaging) * ret_rate
    exchange_loss_cost = (purchase + domestic + logistics_cny + packaging) * cny_to_rub * exc_loss

    # 成本合计 (CNY)
    total_cost_cny = purchase + domestic + logistics_cost + packaging_cost + return_cost

    # 成本合计 (RUB)
    cost_in_rub = total_cost_cny * cny_to_rub + exchange_loss_cost

    # 含佣金成本
    commission_rub = selling_price_rub * commission if selling_price_rub > 0 else 0
    all_in_cost_rub = cost_in_rub + commission_rub

    # 利润率计算
    if selling_price_rub > 0:
        profit_rub = selling_price_rub - all_in_cost_rub
        margin_rate = profit_rub / selling_price_rub
    else:
        profit_rub = 0
        margin_rate = 0

    # 最低盈利售价（满足20%利润率）
    target_margin = 0.20
    min_profitable_price = cost_in_rub / (1 - commission - target_margin) if selling_price_rub == 0 else 0

    # 判定
    if margin_rate >= 0.30:
        verdict = "approved"
        verdict_label = "利润率优秀 ✓"
    elif margin_rate >= 0.20:
        verdict = "approved"
        verdict_label = "利润率达标"
    elif margin_rate >= 0.10:
        verdict = "warning"
        verdict_label = "利润率偏低 ⚠"
    else:
        verdict = "rejected"
        verdict_label = "亏损风险 ✗"

    return {
        "verdict": {"code": verdict, "label": verdict_label},
        "cost_breakdown": {
            "purchase_cny": round(purchase, 2),
            "domestic_shipping_cny": round(domestic_cost, 2),
            "logistics_cny": round(logistics_cost, 2),
            "packaging_cny": round(packaging_cost, 2),
            "return_cost_cny": round(return_cost, 2),
            "total_cost_cny": round(total_cost_cny, 2),
            "total_cost_rub": round(cost_in_rub, 2),
            "commission_rub": round(commission_rub, 2),
            "exchange_loss_rub": round(exchange_loss_cost, 2),
            "all_in_cost_rub": round(all_in_cost_rub, 2),
        },
        "profit_analysis": {
            "selling_price_rub": round(selling_price_rub, 0) if selling_price_rub > 0 else None,
            "profit_rub": round(profit_rub, 2),
            "margin_rate": round(margin_rate, 4),
            "margin_rate_pct": f"{margin_rate*100:.1f}%",
            "min_profitable_price_rub": round(min_profitable_price, 0),
        },
        "exchange": {
            "cny_to_rub": cny_to_rub,
            "return_rate": f"{ret_rate*100:.0f}%",
            "exchange_loss": f"{exc_loss*100:.0f}%",
            "commission_rate": f"{commission*100:.0f}%",
        },
        "logistics": cel_result,
    }
