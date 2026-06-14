"""
汇率服务 — 获取实时人民币-卢布汇率
"""
import httpx
from app.config import settings


async def fetch_exchange_rate() -> dict:
    """获取最新汇率"""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(settings.exchange_rate_api)
            data = resp.json()
            rates = data.get("rates", {})
            cny_usd = rates.get("CNY", 1)
            rub_usd = rates.get("RUB", 100)
            cny_to_rub = round(rub_usd / cny_usd, 4) if cny_usd > 0 else 12.5
            return {
                "cny_to_rub": cny_to_rub,
                "cny_to_usd": round(1 / cny_usd, 6) if cny_usd > 0 else 0,
                "rub_to_usd": round(1 / rub_usd, 6) if rub_usd > 0 else 0,
                "source": "exchangerate-api.com",
                "updated_at": data.get("date", ""),
            }
    except Exception:
        return {
            "cny_to_rub": settings.default_exchange_rate_cny_rub,
            "cny_to_usd": 0.14,
            "rub_to_usd": 0.011,
            "source": "fallback_default",
            "updated_at": "",
            "warning": "API获取失败，使用默认汇率",
        }


def check_exchange_alert(current_rate: float, previous_rate: float) -> dict:
    """检查汇率波动是否需要预警"""
    if previous_rate == 0:
        return {"alert": False, "change_pct": 0}
    change_pct = (current_rate - previous_rate) / previous_rate
    threshold = settings.alert_exchange_rate_change
    return {
        "alert": abs(change_pct) >= threshold,
        "change_pct": round(change_pct * 100, 2),
        "threshold_pct": round(threshold * 100, 0),
        "direction": "up" if change_pct > 0 else "down",
        "message": f"汇率{'上涨' if change_pct > 0 else '下跌'} {abs(change_pct*100):.1f}%",
    }
