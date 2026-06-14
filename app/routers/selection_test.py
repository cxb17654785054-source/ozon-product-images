# -*- coding: utf-8 -*-
"""
半自动选品系统 - 已迁移到主平台UI
原 /selection-test 路由已重定向到 /selection/manual
"""
from fastapi import APIRouter
from fastapi.responses import RedirectResponse

router = APIRouter(prefix="/selection-test", tags=["selection-test"])


@router.get("/")
async def selection_test_redirect():
    """重定向到新的主平台页面"""
    return RedirectResponse(url="/selection/manual", status_code=301)
