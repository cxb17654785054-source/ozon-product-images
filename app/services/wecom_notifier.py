# -*- coding: utf-8 -*-
"""
企业微信通知服务
支持企业微信群机器人和应用消息推送
"""

import asyncio
import logging
from typing import Optional, List, Dict, Any
from datetime import datetime
import httpx
import hashlib
import time

logger = logging.getLogger("wecom_notifier")


class WeComNotifier:
    """
    企业微信通知服务

    支持:
    1. 群机器人Webhook（简单推送）
    2. 企业应用消息（完整API，需corpid/agentid/secret）
    """

    def __init__(
        self,
        webhook_url: str = "",
        corp_id: str = "",
        agent_id: str = "",
        agent_secret: str = "",
    ):
        """
        Args:
            webhook_url: 群机器人Webhook地址
            corp_id: 企业ID
            agent_id: 应用AgentID
            agent_secret: 应用Secret
        """
        self.webhook_url = webhook_url
        self.corp_id = corp_id
        self.agent_id = agent_id
        self.agent_secret = agent_secret
        self.access_token: Optional[str] = None
        self.token_expires_at: float = 0

    async def send_text(
        self,
        content: str,
        mentioned_list: List[str] = None,
    ) -> bool:
        """
        发送文本消息

        Args:
            content: 消息内容
            mentioned_list: 需要@的用户ID列表

        Returns:
            是否发送成功
        """
        if not self.webhook_url and not (self.corp_id and self.agent_id):
            logger.warning("[企业微信] 未配置Webhook或应用凭据")
            return False

        if self.webhook_url:
            return await self._send_webhook_text(content, mentioned_list)
        else:
            return await self._send_agent_text(content, mentioned_list)

    async def send_markdown(
        self,
        content: str,
    ) -> bool:
        """
        发送Markdown消息（仅群机器人支持）

        支持的Markdown格式:
        - 标题: # 标题
        - 加粗: **bold**
        - 链接: [text](url)
        - 引用: > 引用
        - 代码: `code`
        """
        if not self.webhook_url:
            logger.warning("[企业微信] Markdown消息仅支持群机器人")
            return False

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                payload = {
                    "msgtype": "markdown",
                    "markdown": {
                        "content": content,
                    },
                }

                resp = await client.post(self.webhook_url, json=payload)
                result = resp.json()

                if result.get("errcode") == 0:
                    logger.info(f"[企业微信] Markdown消息发送成功")
                    return True
                else:
                    logger.error(f"[企业微信] 发送失败: {result.get('errmsg')}")
                    return False

        except Exception as e:
            logger.error(f"[企业微信] 发送异常: {e}")
            return False

    async def send_card(
        self,
        title: str,
        description: str,
        url: str = "",
        btn_text: str = "查看详情",
    ) -> bool:
        """
        发送卡片消息

        Args:
            title: 卡片标题
            description: 卡片描述
            url: 点击链接
            btn_text: 按钮文字
        """
        if not self.webhook_url:
            logger.warning("[企业微信] 卡片消息需要群机器人Webhook")
            return False

        try:
            content = f"**{title}**\n\n{description}"

            async with httpx.AsyncClient(timeout=30.0) as client:
                payload = {
                    "msgtype": "template_card",
                    "template_card": {
                        "card_type": "news_notice",
                        "source": {
                            "desc_text": "Ozon运营平台",
                            "desc_color": 0,
                        },
                        "main_title": {
                            "title": title,
                        },
                        "card_image": {
                            "url": "",
                        },
                        "quote_area": {
                            "type": 0,
                            "title": description[:50],
                            "desc": description[50:100] if len(description) > 50 else "",
                        },
                        "action_menu": {
                            "desc": "",
                        },
                        "jump_list": [
                            {
                                "type": 1,
                                "title": btn_text,
                                "url": url,
                            }
                        ] if url else [],
                        "btn_area": [
                            {
                                "type": 1,
                                "title": btn_text,
                                "url": url,
                            }
                        ] if url else [],
                    },
                }

                resp = await client.post(self.webhook_url, json=payload)
                result = resp.json()

                if result.get("errcode") == 0:
                    logger.info(f"[企业微信] 卡片消息发送成功")
                    return True
                else:
                    logger.error(f"[企业微信] 发送失败: {result.get('errmsg')}")
                    return False

        except Exception as e:
            logger.error(f"[企业微信] 卡片消息发送异常: {e}")
            return False

    async def send_alert(
        self,
        title: str,
        content: str,
        level: str = "info",
    ) -> bool:
        """
        发送告警消息

        Args:
            title: 告警标题
            content: 告警内容
            level: 告警级别 (info/warning/error/critical)
        """
        level_emoji = {
            "info": "ℹ️",
            "warning": "⚠️",
            "error": "❌",
            "critical": "🚨",
        }

        emoji = level_emoji.get(level, "ℹ️")
        markdown = f"**{emoji} {title}**\n\n{content}\n\n> 时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"

        return await self.send_markdown(markdown)

    async def _send_webhook_text(
        self,
        content: str,
        mentioned_list: List[str] = None,
    ) -> bool:
        """通过群机器人发送文本"""
        try:
            payload = {
                "msgtype": "text",
                "text": {
                    "content": content,
                    "mentioned_list": mentioned_list or [],
                },
            }

            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(self.webhook_url, json=payload)
                result = resp.json()

                if result.get("errcode") == 0:
                    logger.info("[企业微信] 文本消息发送成功")
                    return True
                else:
                    logger.error(f"[企业微信] 发送失败: {result.get('errmsg')}")
                    return False

        except Exception as e:
            logger.error(f"[企业微信] 发送异常: {e}")
            return False

    async def _get_access_token(self) -> Optional[str]:
        """获取应用访问令牌"""
        if not self.corp_id or not self.agent_secret:
            return None

        # 检查是否过期
        if self.access_token and time.time() < self.token_expires_at:
            return self.access_token

        try:
            url = f"https://qyapi.weixin.qq.com/cgi-bin/gettoken"
            params = {
                "corpid": self.corp_id,
                "corpsecret": self.agent_secret,
            }

            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(url, params=params)
                result = resp.json()

                if result.get("errcode") == 0:
                    self.access_token = result["access_token"]
                    self.token_expires_at = time.time() + result.get("expires_in", 7200) - 300
                    return self.access_token
                else:
                    logger.error(f"[企业微信] 获取token失败: {result.get('errmsg')}")
                    return None

        except Exception as e:
            logger.error(f"[企业微信] 获取token异常: {e}")
            return None

    async def _send_agent_text(
        self,
        content: str,
        mentioned_list: List[str] = None,
    ) -> bool:
        """通过企业应用发送文本"""
        token = await self._get_access_token()
        if not token:
            return False

        try:
            url = f"https://qyapi.weixin.qq.com/cgi-bin/message/send"
            params = {"access_token": token}

            payload = {
                "touser": "|".join(mentioned_list) if mentioned_list else "@all",
                "msgtype": "text",
                "agentid": self.agent_id,
                "text": {
                    "content": content,
                },
            }

            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(url, params=params, json=payload)
                result = resp.json()

                if result.get("errcode") == 0:
                    logger.info("[企业微信] 应用消息发送成功")
                    return True
                else:
                    logger.error(f"[企业微信] 发送失败: {result.get('errmsg')}")
                    return False

        except Exception as e:
            logger.error(f"[企业微信] 应用消息发送异常: {e}")
            return False


# 全局实例（需配置）
wecom_notifier = WeComNotifier()
