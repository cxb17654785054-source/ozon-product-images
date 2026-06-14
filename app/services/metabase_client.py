# -*- coding: utf-8 -*-
"""
Metabase数据看板客户端
用于获取看板数据、生成嵌入链接、执行查询
"""

import asyncio
import logging
import time
import hashlib
from typing import Optional, Dict, Any, List
from datetime import datetime
import httpx
import json

logger = logging.getLogger("metabase_client")


class MetabaseClient:
    """
    Metabase API客户端

    功能:
    1. 获取看板列表和数据
    2. 生成嵌入链接（签名URL）
    3. 执行数据库查询
    4. 获取问题（Question）结果
    """

    def __init__(
        self,
        metabase_url: str = "",
        api_key: str = "",
        secret_key: str = "",
    ):
        """
        Args:
            metabase_url: Metabase服务地址
            api_key: API密钥（或用户名）
            secret_key: 签名密钥（用于嵌入）
        """
        self.metabase_url = metabase_url.rstrip("/")
        self.api_key = api_key
        self.secret_key = secret_key
        self.session_token: Optional[str] = None
        self.token_expires_at: float = 0

    async def _get_session_token(self) -> Optional[str]:
        """获取Metabase会话Token"""
        if not self.metabase_url or not self.api_key:
            return None

        # 检查是否过期
        if self.session_token and time.time() < self.token_expires_at:
            return self.session_token

        try:
            # 使用API Key获取Token
            # Metabase支持两种认证方式：
            # 1. 用户名密码登录
            # 2. API Token（需要管理员配置）

            async with httpx.AsyncClient(timeout=30.0) as client:
                # 尝试API Token方式
                headers = {
                    "X-API-Key": self.api_key,
                }

                # 测试连接
                resp = await client.get(
                    f"{self.metabase_url}/api/user/current",
                    headers=headers,
                )

                if resp.status_code == 200:
                    self.session_token = self.api_key
                    self.token_expires_at = time.time() + 3600
                    return self.session_token

                # 如果失败，尝试会话登录
                # 注意：这需要用户名密码，不是API Key
                logger.warning("API Key认证失败，请配置正确的Metabase API Token")

        except Exception as e:
            logger.error(f"获取Metabase Token失败: {e}")

        return None

    async def get_dashboards(self) -> List[Dict[str, Any]]:
        """
        获取所有看板列表

        Returns:
            看板列表
        """
        token = await self._get_session_token()
        if not token:
            return []

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                headers = {"X-API-Key": token}

                resp = await client.get(
                    f"{self.metabase_url}/api/dashboard",
                    headers=headers,
                )

                if resp.status_code == 200:
                    return resp.json()

        except Exception as e:
            logger.error(f"获取看板列表失败: {e}")

        return []

    async def get_dashboard(self, dashboard_id: int) -> Optional[Dict[str, Any]]:
        """
        获取单个看板详情

        Args:
            dashboard_id: 看板ID

        Returns:
            看板详情
        """
        token = await self._get_session_token()
        if not token:
            return None

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                headers = {"X-API-Key": token}

                resp = await client.get(
                    f"{self.metabase_url}/api/dashboard/{dashboard_id}",
                    headers=headers,
                )

                if resp.status_code == 200:
                    return resp.json()

        except Exception as e:
            logger.error(f"获取看板详情失败: {e}")

        return None

    async def get_dashboard_cards(self, dashboard_id: int) -> List[Dict[str, Any]]:
        """
        获取看板中的卡片（问题）列表

        Args:
            dashboard_id: 看板ID

        Returns:
            卡片列表
        """
        dashboard = await self.get_dashboard(dashboard_id)
        if not dashboard:
            return []

        return dashboard.get("ordered_cards", [])

    async def execute_query(
        self,
        question_id: int,
        parameters: Dict[str, Any] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        执行问题查询

        Args:
            question_id: 问题ID
            parameters: 查询参数

        Returns:
            查询结果
        """
        token = await self._get_session_token()
        if not token:
            return None

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                headers = {"X-API-Key": token}

                payload = {
                    "parameters": parameters or [],
                }

                resp = await client.post(
                    f"{self.metabase_url}/api/question/{question_id}/query",
                    headers=headers,
                    json=payload,
                )

                if resp.status_code == 200:
                    return resp.json()

        except Exception as e:
            logger.error(f"执行查询失败: {e}")

        return None

    def generate_embed_url(
        self,
        dashboard_id: int,
        params: Dict[str, Any] = None,
        expiration: int = 3600,
    ) -> str:
        """
        生成嵌入链接（签名URL）

        用于在iframe中嵌入看板，无需登录

        Args:
            dashboard_id: 看板ID
            params: 嵌入参数
            expiration: 过期时间（秒）

        Returns:
            签名后的嵌入URL
        """
        if not self.secret_key:
            # 无签名密钥，返回普通链接
            return f"{self.metabase_url}/public/dashboard/{dashboard_id}"

        # 构造签名
        payload = {
            "resource": {"dashboard": dashboard_id},
            "params": params or {},
        }

        # 添加过期时间
        if expiration > 0:
            payload["exp"] = int(time.time()) + expiration

        # JSON编码
        payload_json = json.dumps(payload, separators=(",", ":"))

        # Base64编码
        import base64
        encoded = base64.urlsafe_b64encode(payload_json.encode()).decode().rstrip("=")

        # HMAC签名
        signature = hashlib.sha256(
            (encoded + self.secret_key).encode()
        ).hexdigest()

        # 构造URL
        embed_url = f"{self.metabase_url}/embed/dashboard/{encoded}/{signature}"

        return embed_url

    async def get_questions(self) -> List[Dict[str, Any]]:
        """
        获取所有问题（查询）列表

        Returns:
            问题列表
        """
        token = await self._get_session_token()
        if not token:
            return []

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                headers = {"X-API-Key": token}

                resp = await client.get(
                    f"{self.metabase_url}/api/question",
                    headers=headers,
                )

                if resp.status_code == 200:
                    return resp.json()

        except Exception as e:
            logger.error(f"获取问题列表失败: {e}")

        return []

    async def create_dashboard(
        self,
        name: str,
        description: str = "",
    ) -> Optional[Dict[str, Any]]:
        """
        创建新看板

        Args:
            name: 看板名称
            description: 看板描述

        Returns:
            创建的看板信息
        """
        token = await self._get_session_token()
        if not token:
            return None

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                headers = {"X-API-Key": token}

                payload = {
                    "name": name,
                    "description": description,
                }

                resp = await client.post(
                    f"{self.metabase_url}/api/dashboard",
                    headers=headers,
                    json=payload,
                )

                if resp.status_code == 200:
                    logger.info(f"看板创建成功: {name}")
                    return resp.json()

        except Exception as e:
            logger.error(f"创建看板失败: {e}")

        return None

    def is_configured(self) -> bool:
        """检查是否已配置"""
        return bool(self.metabase_url)


# 全局实例
metabase_client = MetabaseClient()


async def test_metabase():
    """测试Metabase连接"""
    print("=" * 60)
    print("Metabase客户端测试")
    print("=" * 60)

    client = MetabaseClient(
        metabase_url="http://localhost:3000",
        api_key="your_api_key",
    )

    # 测试获取看板
    dashboards = await client.get_dashboards()
    print(f"找到 {len(dashboards)} 个看板")

    # 测试生成嵌入链接
    embed_url = client.generate_embed_url(dashboard_id=1)
    print(f"嵌入链接: {embed_url}")

    print("\n测试完成")


if __name__ == "__main__":
    asyncio.run(test_metabase())