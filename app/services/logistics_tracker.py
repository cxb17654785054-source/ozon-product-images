"""
物流追踪服务 — Ozon物流状态监控 + 异常预警
"""
from datetime import UTC, datetime, timedelta
from typing import Optional


class ShipmentStatus:
    PENDING = "pending"
    PICKED_UP = "picked_up"
    IN_TRANSIT = "in_transit"
    CUSTOMS = "customs"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    LOST = "lost"
    RETURNED = "returned"


TIMEOUT_RULES = {
    ShipmentStatus.PENDING: {"hours": 48, "message": "48小时未揽收，请联系物流商"},
    ShipmentStatus.PICKED_UP: {"hours": 72, "message": "72小时未入仓，物流可能延误"},
    ShipmentStatus.IN_TRANSIT: {"hours": 168, "message": "7天未更新轨迹，请追踪"},
    ShipmentStatus.CUSTOMS: {"hours": 96, "message": "96小时未完成清关，请关注"},
}


def _utcnow_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def check_shipment_timeout(status: str, last_update: datetime) -> Optional[dict]:
    """检查物流是否超时"""
    rule = TIMEOUT_RULES.get(status)
    if not rule:
        return None

    timeout_at = last_update + timedelta(hours=rule["hours"])
    now = _utcnow_naive()

    if now > timeout_at:
        overdue_hours = (now - timeout_at).total_seconds() / 3600
        return {
            "status": status,
            "last_update": last_update.isoformat(),
            "overdue_hours": round(overdue_hours, 1),
            "message": rule["message"],
            "severity": "critical" if overdue_hours > 24 else "warning",
        }
    return None


OZON_LOGISTICS_STATUS_MAP = {
    "awaiting_packaging": ("pending", "待打包"),
    "awaiting_deliver": ("pending", "待发货"),
    "delivering": ("in_transit", "运输中"),
    "delivered": ("delivered", "已签收"),
    "cancelled": ("returned", "已取消"),
    "returned": ("returned", "已退回"),
}
