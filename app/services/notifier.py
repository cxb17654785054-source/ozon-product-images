"""
消息通知服务 — 飞书/钉钉 Webhook
"""
import httpx
import logging
from app.config import settings

logger = logging.getLogger("notifier.feishu")


async def send_feishu(title: str, content: str, url: str = None) -> bool:
    webhook = url or settings.feishu_webhook_url
    if not webhook:
        logger.warning("飞书Webhook未配置，跳过推送")
        return False
    payload = {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": title},
                "template": "blue",
            },
            "elements": [
                {"tag": "div", "text": {"tag": "lark_md", "content": content}},
            ],
        },
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(webhook, json=payload)
            result = resp.json()
            if resp.status_code == 200 and result.get("StatusCode") == 0:
                logger.info(f"飞书推送成功: {title}")
                return True
            else:
                logger.error(f"飞书推送失败: {result}")
                return False
    except Exception as e:
        logger.error(f"飞书推送异常: {e}")
        return False


async def send_feishu_card(card_payload: dict, url: str = None) -> bool:
    """直接发送飞书卡片payload"""
    webhook = url or settings.feishu_webhook_url
    if not webhook:
        return False
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(webhook, json=card_payload)
            result = resp.json()
            if resp.status_code == 200 and result.get("StatusCode") == 0:
                logger.info("飞书卡片推送成功")
                return True
            else:
                logger.error(f"飞书卡片推送失败: {result}")
                return False
    except Exception as e:
        logger.error(f"飞书卡片推送异常: {e}")
        return False


async def send_dingtalk(title: str, content: str, url: str = None) -> bool:
    webhook = url or settings.feishu_webhook_url
    if not webhook:
        return False
    payload = {
        "msgtype": "markdown",
        "markdown": {"title": title, "text": f"## {title}\n\n{content}"},
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(webhook, json=payload)
            return resp.status_code == 200
    except Exception as e:
        logger.error(f"钉钉推送异常: {e}")
        return False


async def send_alert(title: str, content: str, channels: list[str] = None) -> dict:
    results = {}
    if not channels:
        channels = ["feishu"]
    if "feishu" in channels:
        success = await send_feishu(title, content)
        results["feishu"] = success
        if not success:
            logger.warning(f"飞书推送失败: {title}")
    if "dingtalk" in channels:
        results["dingtalk"] = await send_dingtalk(title, content)
    return results


def format_profit_alert(sku: str, change: str, detail: str) -> tuple[str, str]:
    title = f"Ozon profit alert: {sku}"
    content = f"SKU: {sku}\nChange: {change}\nDetail: {detail}"
    return title, content


def format_exchange_alert(change_pct: float, direction: str, old_rate: float, new_rate: float) -> tuple[str, str]:
    emoji = "UP" if direction == "up" else "DOWN"
    title = f"{emoji} Exchange Rate Alert"
    advice = "Consider raising prices" if direction == "up" else "Watch profit margins"
    content = (
        f"Change: {direction} {abs(change_pct):.1f}%\n"
        f"Old rate: 1 CNY = {old_rate} RUB\n"
        f"New rate: 1 CNY = {new_rate} RUB\n"
        f"Advice: {advice}\n"
    )
    return title, content


def format_stock_alert(sku: str, stock_days: int, daily_sales: float) -> tuple[str, str]:
    title = f"Stock Alert: {sku}"
    content = (
        f"SKU: {sku}\n"
        f"Days remaining: {stock_days}\n"
        f"Daily sales: {daily_sales:.1f}\n"
        f"Advice: Please replenish stock ASAP\n"
    )
    return title, content
