from fastapi import APIRouter

from app.services.exchange_rate import fetch_exchange_rate

router = APIRouter(prefix="/api/exchange", tags=["exchange"])


@router.get("/rate")
async def get_rate():
    """获取实时汇率"""
    data = await fetch_exchange_rate()
    return {"success": True, "data": data}
