# -*- coding: utf-8 -*-
"""
物流追踪 API 路由
=====================================
功能：
1. 物流单号追踪
2. 批量追踪
3. 异常检测
4. 告警推送
"""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
import logging

# logistics 模块导入
try:
    from logistics import (
        LogisticsTracker,
        ShipmentInfo,
        ShipmentStatus,
        STATUS_LABELS,
        AlertRule,
        format_tracking_alert,
    )
except ImportError:
    # 简化版本
    LogisticsTracker = None
    ShipmentInfo = None
    ShipmentStatus = None
    STATUS_LABELS = {}
    AlertRule = None
    format_tracking_alert = None

logger = logging.getLogger("logistics.api")

router = APIRouter(prefix="/api/logistics", tags=["logistics"])


# ─── 数据模型 ─────────────────────────────────────────────

class TrackRequest(BaseModel):
    """追踪请求"""
    tracking_number: str = Field(..., description="物流单号")


class BatchTrackRequest(BaseModel):
    """批量追踪请求"""
    tracking_numbers: List[str] = Field(..., description="物流单号列表")


class ShipmentResponse(BaseModel):
    """物流信息响应"""
    tracking_number: str
    carrier: str
    status: str
    status_label: str
    origin: str
    destination: str
    estimated_days: int
    actual_days: int
    has_exception: bool
    events: List[dict]
    alerts: List[dict] = []


# ─── 全局追踪器实例 ───────────────────────────────────────

_tracker: Optional[LogisticsTracker] = None


def get_tracker() -> LogisticsTracker:
    """获取追踪器实例"""
    global _tracker
    if _tracker is None:
        from app.config import settings
        _tracker = LogisticsTracker(api_key=getattr(settings, 'tracking_api_key', ''))
    return _tracker


# ─── API接口 ─────────────────────────────────────────────

@router.get("/track/{tracking_number}")
async def track_shipment(tracking_number: str):
    """
    追踪单个物流单号

    返回物流轨迹 + 异常检测结果
    """
    try:
        tracker = get_tracker()
        shipment = await tracker.track(tracking_number)

        if not shipment:
            raise HTTPException(status_code=404, detail="物流信息未找到")

        # 检测异常
        alerts = tracker.detect_anomalies(shipment)

        return {
            "success": True,
            "data": _shipment_to_dict(shipment, alerts),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"追踪失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/track")
async def track_shipment_post(req: TrackRequest):
    """POST方式追踪"""
    return await track_shipment(req.tracking_number)


@router.post("/track/batch")
async def track_batch(req: BatchTrackRequest):
    """
    批量追踪

    最多同时追踪20个单号
    """
    try:
        if len(req.tracking_numbers) > 20:
            raise HTTPException(status_code=400, detail="最多同时追踪20个单号")

        tracker = get_tracker()
        shipments = await tracker.track_batch(req.tracking_numbers)

        results = []
        for shipment in shipments:
            alerts = tracker.detect_anomalies(shipment)
            results.append(_shipment_to_dict(shipment, alerts))

        # 统计异常数量
        exception_count = sum(1 for s in shipments if s.has_exception)
        alert_count = sum(len(tracker.detect_anomalies(s)) for s in shipments)

        return {
            "success": True,
            "total": len(req.tracking_numbers),
            "found": len(shipments),
            "exception_count": exception_count,
            "alert_count": alert_count,
            "data": results,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"批量追踪失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/status/{tracking_number}")
async def get_shipment_status(tracking_number: str):
    """
    获取物流状态（简化版）

    仅返回当前状态，不含完整轨迹
    """
    try:
        tracker = get_tracker()
        shipment = await tracker.track(tracking_number)

        if not shipment:
            raise HTTPException(status_code=404, detail="物流信息未找到")

        return {
            "success": True,
            "data": {
                "tracking_number": shipment.tracking_number,
                "carrier": shipment.carrier,
                "status": shipment.status,
                "status_label": STATUS_LABELS.get(shipment.status, shipment.status),
                "estimated_days": shipment.estimated_days,
                "actual_days": shipment.actual_days,
                "has_exception": shipment.has_exception,
                "last_event": {
                    "timestamp": shipment.events[0].timestamp if shipment.events else "",
                    "description": shipment.events[0].description if shipment.events else "",
                } if shipment.events else None,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── 异常检测接口 ─────────────────────────────────────────

@router.get("/alerts/{tracking_number}")
async def get_shipment_alerts(tracking_number: str):
    """
    获取物流异常告警

    返回所有触发的预警规则
    """
    try:
        tracker = get_tracker()
        shipment = await tracker.track(tracking_number)

        if not shipment:
            raise HTTPException(status_code=404, detail="物流信息未找到")

        alerts = tracker.detect_anomalies(shipment)

        return {
            "success": True,
            "tracking_number": tracking_number,
            "status": shipment.status,
            "has_exception": shipment.has_exception,
            "alert_count": len(alerts),
            "alerts": [
                {
                    "name": a.name,
                    "condition": a.condition,
                    "severity": a.severity,
                    "action": a.action,
                }
                for a in alerts
            ],
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/alerts/check-all")
async def check_all_alerts(
    limit: int = Query(50, ge=1, le=100),
    notify: bool = Query(False, description="是否推送飞书告警"),
):
    """
    检查所有物流异常

    扫描Ozon订单中的物流单号，检测异常并可选推送告警
    """
    try:
        from app.services.ozon_api import OzonAPIClient

        ozon = OzonAPIClient()
        tracker = get_tracker()

        if not ozon.is_configured():
            raise HTTPException(status_code=400, detail="Ozon API未配置")

        # 获取FBS订单列表
        postings_resp = await ozon.get_fbs_postings(limit=limit)

        if "error" in postings_resp:
            raise HTTPException(status_code=500, detail=postings_resp["error"])

        postings = postings_resp.get("result", {}).get("postings", [])

        # 收集所有异常
        all_alerts = []

        for posting in postings:
            posting_number = posting.get("posting_number", "")
            tracking_number = posting.get("tracking_number", "")

            if not tracking_number:
                continue

            shipment = await tracker.track(tracking_number)
            if not shipment:
                continue

            alerts = tracker.detect_anomalies(shipment)

            if alerts:
                all_alerts.append({
                    "posting_number": posting_number,
                    "tracking_number": tracking_number,
                    "status": shipment.status,
                    "alerts": [
                        {
                            "name": a.name,
                            "condition": a.condition,
                            "severity": a.severity,
                            "action": a.action,
                        }
                        for a in alerts
                    ],
                })

                # 推送飞书告警
                if notify:
                    try:
                        from app.services.notifier import send_feishu_card
                        card = format_tracking_alert(shipment, alerts)
                        await send_feishu_card(card)
                    except Exception as e:
                        logger.warning(f"飞书推送失败: {e}")

        return {
            "success": True,
            "total_postings": len(postings),
            "exception_count": len(all_alerts),
            "data": all_alerts,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"异常检查失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─── Ozon物流集成接口 ─────────────────────────────────────

@router.get("/ozon/postings")
async def get_ozon_postings(
    limit: int = Query(50, ge=1, le=100),
    status: Optional[str] = Query(None, description="订单状态筛选"),
):
    """
    获取Ozon FBS订单列表

    返回订单物流信息
    """
    try:
        from app.services.ozon_api import OzonAPIClient

        ozon = OzonAPIClient()

        if not ozon.is_configured():
            raise HTTPException(status_code=400, detail="Ozon API未配置")

        status_list = [status] if status else None
        resp = await ozon.get_fbs_postings(limit=limit, status=status_list)

        if "error" in resp:
            raise HTTPException(status_code=500, detail=resp["error"])

        postings = resp.get("result", {}).get("postings", [])

        return {
            "success": True,
            "count": len(postings),
            "data": [
                {
                    "posting_number": p.get("posting_number"),
                    "order_number": p.get("order_number"),
                    "status": p.get("status"),
                    "tracking_number": p.get("tracking_number"),
                    "customer": p.get("customer", {}).get("name", ""),
                    "created_at": p.get("created_at"),
                    "shipped_at": p.get("shipped_at"),
                    "delivered_at": p.get("delivered_at"),
                }
                for p in postings
            ],
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/ozon/posting/{posting_number}")
async def get_ozon_posting_detail(posting_number: str):
    """
    获取Ozon FBS订单详情

    包含完整物流轨迹
    """
    try:
        from app.services.ozon_api import OzonAPIClient

        ozon = OzonAPIClient()

        if not ozon.is_configured():
            raise HTTPException(status_code=400, detail="Ozon API未配置")

        resp = await ozon.get_fbs_posting(posting_number)

        if "error" in resp:
            raise HTTPException(status_code=500, detail=resp["error"])

        posting = resp.get("result", {})
        tracking_number = posting.get("tracking_number", "")

        # 追踪物流
        tracker = get_tracker()
        shipment = await tracker.track(tracking_number) if tracking_number else None

        result = {
            "posting_number": posting_number,
            "order_number": posting.get("order_number"),
            "status": posting.get("status"),
            "tracking_number": tracking_number,
            "customer": posting.get("customer", {}),
            "products": posting.get("products", []),
            "financial_data": posting.get("financial_data", {}),
            "created_at": posting.get("created_at"),
        }

        if shipment:
            alerts = tracker.detect_anomalies(shipment)
            result["logistics"] = _shipment_to_dict(shipment, alerts)

        return {"success": True, "data": result}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── 状态枚举接口 ─────────────────────────────────────────

@router.get("/status-labels")
async def get_status_labels():
    """获取所有物流状态标签"""
    return {
        "success": True,
        "data": STATUS_LABELS,
    }


@router.get("/alert-rules")
async def get_alert_rules():
    """获取所有预警规则"""
    from logistics.tracker import ALERT_RULES

    return {
        "success": True,
        "data": [
            {
                "name": r.name,
                "condition": r.condition,
                "severity": r.severity,
                "action": r.action,
            }
            for r in ALERT_RULES
        ],
    }


# ─── 辅助函数 ─────────────────────────────────────────────

def _shipment_to_dict(shipment: ShipmentInfo, alerts: List[AlertRule] = None) -> dict:
    """ShipmentInfo → dict"""
    return {
        "tracking_number": shipment.tracking_number,
        "carrier": shipment.carrier,
        "status": shipment.status,
        "status_label": STATUS_LABELS.get(shipment.status, shipment.status),
        "origin": shipment.origin,
        "destination": shipment.destination,
        "estimated_days": shipment.estimated_days,
        "actual_days": shipment.actual_days,
        "has_exception": shipment.has_exception,
        "exception_type": shipment.exception_type,
        "exception_desc": shipment.exception_desc,
        "created_at": shipment.created_at,
        "picked_at": shipment.picked_at,
        "shipped_at": shipment.shipped_at,
        "arrived_wh_at": shipment.arrived_wh_at,
        "delivered_at": shipment.delivered_at,
        "events": [
            {
                "timestamp": e.timestamp,
                "status": e.status,
                "status_label": STATUS_LABELS.get(e.status, e.status),
                "location": e.location,
                "description": e.description,
            }
            for e in shipment.events
        ],
        "alerts": [
            {
                "name": a.name,
                "condition": a.condition,
                "severity": a.severity,
                "action": a.action,
            }
            for a in (alerts or [])
        ],
    }