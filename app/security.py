# -*- coding: utf-8 -*-
"""
API认证中间件 — API Key验证
"""
from fastapi import Security, HTTPException, status
from fastapi.security import APIKeyHeader
from app.config import settings

API_KEY_HEADER = APIKeyHeader(name="X-API-Key", auto_error=False)


async def verify_api_key(api_key: str = Security(API_KEY_HEADER)) -> str:
    """
    验证API Key

    如果配置了api_auth_key，则要求请求携带正确的X-API-Key头
    如果未配置，则跳过验证（开发模式）
    """
    # 未配置认证密钥时跳过验证
    if not settings.api_auth_key:
        return "no-auth"

    if api_key != settings.api_auth_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API Key",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    return api_key


def is_auth_enabled() -> bool:
    """检查是否启用了API认证"""
    return bool(settings.api_auth_key)
