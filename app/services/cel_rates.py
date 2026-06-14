"""
CEL国际物流运费计算模块
基于 CEL 产品资费表 V1.22 (OZON-rFBS)
"""
from dataclasses import dataclass
from typing import Optional, List


@dataclass
class CELTier:
    """一个物流档位"""
    name: str
    code: str
    delivery_days: str
    rate_per_g: float
    ticket_fee: float
    min_weight_kg: float
    max_weight_kg: float
    min_price_rub: float
    max_price_rub: float
    volumetric_divisor: int = 0
    max_volume_weight_kg: float = 0
    size_limit_cm: str = ""
    return_service: str = ""


# OZON-rFBS 费率表（资费表 V1.22）
RFBS_TIERS: List[CELTier] = [
    # Extra Small 超级轻小件 1-1500₽ 0-0.5kg ticket=3元
    CELTier(name="超级轻小件（陆空特快）", code="express_extrasmall", delivery_days="5-10天",
            rate_per_g=0.045, ticket_fee=3, min_weight_kg=0.001, max_weight_kg=0.5,
            min_price_rub=1, max_price_rub=1500),
    CELTier(name="超级轻小件（陆空标准）", code="standard_extrasmall", delivery_days="10-15天",
            rate_per_g=0.035, ticket_fee=3, min_weight_kg=0.001, max_weight_kg=0.5,
            min_price_rub=1, max_price_rub=1500),
    CELTier(name="超级轻小件（陆运经济）", code="economy_extrasmall", delivery_days="15-25天",
            rate_per_g=0.025, ticket_fee=3, min_weight_kg=0.001, max_weight_kg=0.5,
            min_price_rub=1, max_price_rub=1500),

    # Budget 低客单价标准件 1-1500₽ 0.5-30kg ticket=23元
    CELTier(name="低客单价标准件（陆空特快）", code="express_budget", delivery_days="5-10天",
            rate_per_g=0.033, ticket_fee=23, min_weight_kg=0.501, max_weight_kg=30.0,
            min_price_rub=1, max_price_rub=1500),
    CELTier(name="低客单价标准件（陆空标准）", code="standard_budget", delivery_days="10-15天",
            rate_per_g=0.025, ticket_fee=23, min_weight_kg=0.501, max_weight_kg=30.0,
            min_price_rub=1, max_price_rub=1500),
    CELTier(name="低客单价标准件（陆运经济）", code="economy_budget", delivery_days="15-25天",
            rate_per_g=0.017, ticket_fee=23, min_weight_kg=0.501, max_weight_kg=30.0,
            min_price_rub=1, max_price_rub=1500),

    # Small 小件 1501-7000₽ 0-2kg ticket=16元
    CELTier(name="小件（陆空特快）", code="express_small", delivery_days="5-10天",
            rate_per_g=0.045, ticket_fee=16, min_weight_kg=0.001, max_weight_kg=2.0,
            min_price_rub=1501, max_price_rub=7000,
            return_service="退回正向运价x1.5倍"),
    CELTier(name="小件（陆空标准）", code="standard_small", delivery_days="10-15天",
            rate_per_g=0.035, ticket_fee=16, min_weight_kg=0.001, max_weight_kg=2.0,
            min_price_rub=1501, max_price_rub=7000,
            return_service="退回正向运价x1.5倍"),
    CELTier(name="小件（陆运经济）", code="economy_small", delivery_days="15-25天",
            rate_per_g=0.025, ticket_fee=16, min_weight_kg=0.001, max_weight_kg=2.0,
            min_price_rub=1501, max_price_rub=7000,
            return_service="退回正向运价x1.5倍"),

    # Big 大件 1501-7000₽ 2-30kg ticket=36元 计抛
    CELTier(name="大件（陆空标准）", code="standard_big", delivery_days="10-15天",
            rate_per_g=0.025, ticket_fee=36, min_weight_kg=2.001, max_weight_kg=30.0,
            min_price_rub=1501, max_price_rub=7000,
            volumetric_divisor=12000, max_volume_weight_kg=31),
    CELTier(name="大件（陆运经济）", code="economy_big", delivery_days="15-25天",
            rate_per_g=0.017, ticket_fee=36, min_weight_kg=2.001, max_weight_kg=30.0,
            min_price_rub=1501, max_price_rub=7000,
            volumetric_divisor=12000, max_volume_weight_kg=31),

    # Premium Small 高客单价小件 7001-250000₽ 0-5kg ticket=22元
    CELTier(name="高客单价小件（陆空特快）", code="express_premium_small", delivery_days="5-10天",
            rate_per_g=0.045, ticket_fee=22, min_weight_kg=0.001, max_weight_kg=5.0,
            min_price_rub=7001, max_price_rub=250000),
    CELTier(name="高客单价小件（陆空标准）", code="standard_premium_small", delivery_days="10-15天",
            rate_per_g=0.035, ticket_fee=22, min_weight_kg=0.001, max_weight_kg=5.0,
            min_price_rub=7001, max_price_rub=250000),
    CELTier(name="高客单价小件（陆运经济）", code="economy_premium_small", delivery_days="15-25天",
            rate_per_g=0.025, ticket_fee=22, min_weight_kg=0.001, max_weight_kg=5.0,
            min_price_rub=7001, max_price_rub=250000),

    # Premium Big 高客单价大件 7001-250000₽ 5-30kg ticket=62元 计抛
    CELTier(name="高客单价大件（陆空标准）", code="standard_premium_big", delivery_days="10-15天",
            rate_per_g=0.028, ticket_fee=62, min_weight_kg=5.001, max_weight_kg=30.0,
            min_price_rub=7001, max_price_rub=250000,
            volumetric_divisor=12000, max_volume_weight_kg=80),
    CELTier(name="高客单价大件（陆运经济）", code="economy_premium_big", delivery_days="15-25天",
            rate_per_g=0.023, ticket_fee=62, min_weight_kg=5.001, max_weight_kg=30.0,
            min_price_rub=7001, max_price_rub=250000,
            volumetric_divisor=12000, max_volume_weight_kg=80),

    # HK 香港空运 1-500000₽ 0-25kg ticket=19元 9.6元/100g
    CELTier(name="香港空运", code="express_hk", delivery_days="7-12天",
            rate_per_g=0.096, ticket_fee=19,
            min_weight_kg=0.001, max_weight_kg=25.0,
            min_price_rub=1, max_price_rub=500000,
            volumetric_divisor=6000),
]


def match_tier(*, weight_kg: float, price_rub: float,
               speed: str = "economy") -> Optional[CELTier]:
    """匹配最合适的物流档位"""
    speed_order = {"express": ["express", "standard", "economy"],
                   "standard": ["standard", "economy", "express"],
                   "economy": ["economy", "standard", "express"]}

    candidates = []
    for tier in RFBS_TIERS:
        if not (tier.min_price_rub <= price_rub <= tier.max_price_rub):
            continue
        if not (tier.min_weight_kg <= weight_kg <= tier.max_weight_kg):
            continue
        candidates.append(tier)

    if not candidates:
        return None

    preferred = speed_order.get(speed, speed_order["economy"])
    for prefix in preferred:
        for tier in candidates:
            if tier.code.startswith(prefix):
                return tier
    return candidates[0]


def calculate_cel_logistics(
    weight_g: float, sell_price_rub: float,
    length_cm: float = 0, width_cm: float = 0, height_cm: float = 0,
    speed: str = "economy",
) -> dict:
    """计算CEL物流费用"""
    weight_kg = weight_g / 1000
    tier = match_tier(weight_kg=weight_kg, price_rub=sell_price_rub, speed=speed)

    if not tier:
        return {
            "logistics_cny": round(0.025 * weight_g + 16, 2),
            "charge_weight_g": weight_g, "rate_per_g": 0.025, "ticket_fee": 16,
            "channel_name": "未匹配到精确渠道（兜底估算）", "channel_code": "fallback",
            "delivery_days": "15-25天", "volumetric_weight_g": 0, "size_ok": False,
            "warning": f"未匹配渠道: {weight_g}g, {sell_price_rub}₽",
        }

    charge_weight_g = weight_g
    volume_weight_g = 0

    if tier.volumetric_divisor > 0 and length_cm > 0 and width_cm > 0 and height_cm > 0:
        volume_weight_g = (length_cm * width_cm * height_cm) / tier.volumetric_divisor * 1000
        if tier.max_volume_weight_kg > 0 and volume_weight_g / 1000 > tier.max_volume_weight_kg:
            volume_weight_g = tier.max_volume_weight_kg * 1000
        charge_weight_g = max(charge_weight_g, volume_weight_g)

    logistics_cny = round(tier.rate_per_g * charge_weight_g + tier.ticket_fee, 2)

    result = {
        "logistics_cny": logistics_cny,
        "charge_weight_g": round(charge_weight_g, 1),
        "rate_per_g": tier.rate_per_g,
        "ticket_fee": tier.ticket_fee,
        "channel_name": tier.name,
        "channel_code": tier.code,
        "delivery_days": tier.delivery_days,
        "volumetric_weight_g": round(volume_weight_g, 1),
    }

    warnings = []
    if volume_weight_g > weight_g * 1.5:
        warnings.append(f"体积重({volume_weight_g:.0f}g)是实重{weight_g}g的{volume_weight_g/weight_g:.1f}倍")
    if warnings:
        result["warning"] = "; ".join(warnings)

    return result
