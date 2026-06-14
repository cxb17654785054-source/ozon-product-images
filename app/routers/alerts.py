from datetime import UTC, datetime
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.alert import AlertRule

router = APIRouter(prefix="/api/alerts", tags=["alerts"])

_log_history: list[dict] = []


def _utcnow_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


@router.get("/rules")
async def get_alert_rules(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AlertRule).order_by(AlertRule.created_at.desc()))
    rules = result.scalars().all()
    return {
        "success": True,
        "data": [
            {
                "id": r.id,
                "name": r.name,
                "alert_type": r.alert_type,
                "condition_field": r.condition_field,
                "condition_operator": r.condition_operator,
                "threshold_value": r.threshold_value,
                "is_active": r.is_active,
                "last_triggered_at": r.last_triggered_at.isoformat() if r.last_triggered_at else None,
                "created_at": r.created_at.isoformat(),
            }
            for r in rules
        ],
    }


@router.get("/history")
async def get_alert_history():
    return {"success": True, "data": _log_history[-50:]}


def record_alert(alert_type: str, title: str, message: str, severity: str = "warning"):
    """记录告警历史（供内部调用）"""
    _log_history.append({
        "type": alert_type,
        "title": title,
        "message": message,
        "severity": severity,
        "timestamp": _utcnow_naive().isoformat(),
    })
