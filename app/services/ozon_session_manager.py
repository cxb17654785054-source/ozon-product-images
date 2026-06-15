# -*- coding: utf-8 -*-
"""
Ozon Seller 会话管理器
======================

解决 Ozon Seller 登录状态丢失问题：
1. 自动检测登录状态
2. 自动刷新页面保持会话
3. 提供重新登录指引
4. 支持 Cookie 持久化（可选）

支持浏览器：
- Google Chrome
- Microsoft Edge
- 任何支持 CDP (Chrome DevTools Protocol) 的浏览器

使用方法：
    from app.services.ozon_session_manager import ozon_session_manager

    # 检查并确保会话有效
    is_ready = await ozon_session_manager.ensure_session()
    if not is_ready:
        print("需要重新登录 Ozon Seller")
"""
import json
import logging
import asyncio
import httpx
import websockets
import re
from typing import Optional, Dict, Any
from datetime import datetime, timedelta

logger = logging.getLogger("ozon.session")

CDP_URL = "http://localhost:9222"
OZON_SELLER_URL = "https://seller.ozon.ru/app/analytics/what-to-sell/all-queries"

# Login/auth page patterns to reject in fallback detection
LOGIN_PAGE_PATTERNS = [
    r"/login",
    r"/signin",
    r"/sign-in",
    r"/auth",
    r"/registration",
    r"/register",
    r"/account/login",
    r"/account/signin",
]


def _is_login_page_url(url: str) -> bool:
    """Check if URL looks like a login/auth page."""
    url_lower = url.lower()
    for pattern in LOGIN_PAGE_PATTERNS:
        if re.search(pattern, url_lower):
            return True
    return False


def _is_app_page_url(url: str) -> bool:
    """Check if URL is under /app/ path (logged-in dashboard area)."""
    return "/app/" in url.lower() and not _is_login_page_url(url)


def _looks_like_empty_login_page(title: str) -> bool:
    """Check if title looks like a login page (empty or login-related)."""
    if not title:
        return True
    title_lower = title.lower()
    login_keywords = ["login", "sign in", "sign-in", "auth", "authenticate", "register", "регистрация", "вход"]
    return any(kw in title_lower for kw in login_keywords)


class OzonSessionManager:
    """
    Ozon Seller 会话管理器

    功能：
    1. 检测当前 Ozon Seller 页面是否已登录
    2. 自动刷新页面保持会话活跃
    3. 提供清晰的重新登录指引
    """

    def __init__(self):
        self.cdp_url = CDP_URL
        self._last_check: Optional[datetime] = None
        self._is_logged_in: bool = False
        self._check_interval = timedelta(minutes=5)  # 每5分钟检查一次

    async def _get_cdp_pages(self) -> list:
        """获取所有 CDP 页面"""
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.get(f"{self.cdp_url}/json")
                return resp.json()
        except Exception as e:
            logger.warning(f"获取 CDP 页面失败: {e}")
            return []

    async def _find_ozon_page(self) -> Optional[Dict[str, Any]]:
        """查找 Ozon Seller 页面"""
        pages = await self._get_cdp_pages()
        for page in pages:
            url = page.get("url", "")
            if "seller.ozon.ru" in url:
                return page
        return None

    async def _check_login_status(self, page: Dict[str, Any]) -> bool:
        """
        检查 Ozon Seller 页面是否已登录

        通过检查页面标题和 localStorage 来判断登录状态
        """
        # 使用页面返回的 webSocketDebuggerUrl（完整 URL，包含 ws:// 协议）
        ws_url = page.get("webSocketDebuggerUrl")
        if not ws_url:
            # 如果没有 webSocketDebuggerUrl，尝试手动构建（兼容旧版）
            page_id = page.get("id", "")
            ws_url = f"ws://localhost:9222/devtools/page/{page_id}"

        try:
            async with websockets.connect(ws_url) as ws:
                # 启用 Runtime
                await ws.send(json.dumps({"id": 1, "method": "Runtime.enable"}))

                # 等待 Runtime.enable 完成
                try:
                    while True:
                        msg = await asyncio.wait_for(ws.recv(), timeout=5)
                        data = json.loads(msg)
                        if data.get("id") == 1:
                            break
                except asyncio.TimeoutError:
                    logger.warning("Runtime.enable 超时")

                # 检查 localStorage 中是否有登录凭证
                # Ozon Seller 的登录信息存储在 vuex 中
                js_code = """
                (() => {
                    try {
                        // 方法1: 检查 vuex 存储 (Ozon Seller 主要方式)
                        const vuexStr = localStorage.getItem('vuex');
                        if (vuexStr) {
                            const vuex = JSON.parse(vuexStr);
                            const user = vuex?.user || {};
                            const company = vuex?.company || {};

                            // contentId 就是 company_id
                            const hasCompanyId = !!(user.contentId || company.selectedCompanyMode);
                            const hasUser = !!user.contentId;

                            if (hasCompanyId && hasUser) {
                                return {
                                    hasToken: true,  // 有 vuex 用户数据说明已登录
                                    hasCompanyId: true,
                                    hasUser: true,
                                    isLoggedIn: true,
                                    companyId: user.contentId,
                                    source: 'vuex'
                                };
                            }
                        }

                        // 方法2: 检查传统 localStorage (备用)
                        const token = localStorage.getItem('access_token');
                        const companyId = localStorage.getItem('company_id');
                        const user = localStorage.getItem('user');
                        return {
                            hasToken: !!token,
                            hasCompanyId: !!companyId,
                            hasUser: !!user,
                            isLoggedIn: !!(token && companyId),
                            source: 'localStorage'
                        };
                    } catch (e) {
                        return { error: e.message };
                    }
                })()
                """

                await ws.send(json.dumps({
                    "id": 2,
                    "method": "Runtime.evaluate",
                    "params": {
                        "expression": js_code,
                        "returnByValue": True
                    }
                }))

                # 等待响应，添加超时
                start_time = asyncio.get_event_loop().time()
                while True:
                    try:
                        msg = await asyncio.wait_for(ws.recv(), timeout=10)
                        data = json.loads(msg)
                        logger.debug(f"收到 WebSocket 消息: id={data.get('id')}, method={data.get('method')}")
                        if data.get("id") == 2:
                            result = data.get("result", {}).get("result", {}).get("value", {})
                            logger.info(f"登录检查原始结果: {result}")
                            is_logged_in = result.get("isLoggedIn", False)
                            logger.info(f"Ozon Seller 登录状态: token={result.get('hasToken')}, "
                                       f"company={result.get('hasCompanyId')}, logged_in={is_logged_in}")
                            return is_logged_in
                    except asyncio.TimeoutError:
                        logger.warning("等待登录检查结果超时")
                        return False

        except Exception as e:
            import traceback
            logger.warning(f"检查登录状态失败: {e}")
            logger.warning(f"堆栈追踪: {traceback.format_exc()}")
            return False

    async def _refresh_page(self, page: Dict[str, Any]) -> bool:
        """刷新 Ozon Seller 页面以保持会话活跃"""
        # 使用页面返回的 webSocketDebuggerUrl
        ws_url = page.get("webSocketDebuggerUrl")
        if not ws_url:
            page_id = page.get("id", "")
            ws_url = f"ws://localhost:9222/devtools/page/{page_id}"

        try:
            async with websockets.connect(ws_url) as ws:
                # 刷新页面
                await ws.send(json.dumps({
                    "id": 1,
                    "method": "Page.reload",
                    "params": {"ignoreCache": False}
                }))

                # 等待页面加载完成
                await ws.send(json.dumps({
                    "id": 2,
                    "method": "Runtime.evaluate",
                    "params": {
                        "expression": "document.readyState",
                        "returnByValue": True
                    }
                }))

                logger.info(f"已刷新 Ozon Seller 页面")
                return True

        except Exception as e:
            logger.warning(f"刷新页面失败: {e}")
            return False

    async def _navigate_to_login(self) -> Optional[str]:
        """
        导航到 Ozon Seller 登录页面

        返回新页面的 webSocketDebuggerUrl
        """
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                # 创建新页面
                resp = await client.put(
                    f"{self.cdp_url}/json/new",
                    params={"url": OZON_SELLER_URL}
                )
                page_info = resp.json()
                ws_url = page_info.get("webSocketDebuggerUrl")
                logger.info(f"创建新 Ozon Seller 页面: {ws_url}")
                return ws_url
        except Exception as e:
            logger.error(f"创建新页面失败: {e}")
            return None

    async def check_session(self) -> Dict[str, Any]:
        """
        检查当前 Ozon Seller 会话状态

        Returns:
            {
                "has_page": bool,          # 是否有 Ozon Seller 页面
                "is_logged_in": bool,      # 是否已登录
                "page_url": str,           # 页面 URL
                "needs_login": bool,       # 是否需要重新登录
                "message": str,            # 状态说明
                "reason": str,             # 原因（可选）
            }
        """
        page = await self._find_ozon_page()

        if not page:
            return {
                "has_page": False,
                "is_logged_in": False,
                "page_url": "",
                "needs_login": True,
                "message": "未找到 Ozon Seller 页面，请打开浏览器并访问 seller.ozon.ru"
            }

        page_url = page.get("url", "")
        page_title = page.get("title", "")

        # 检查登录状态（传递完整页面对象）
        is_logged_in = await self._check_login_status(page)

        self._last_check = datetime.now()
        self._is_logged_in = is_logged_in

        if is_logged_in:
            return {
                "has_page": True,
                "is_logged_in": True,
                "page_url": page_url,
                "needs_login": False,
                "message": "Ozon Seller 已登录，会话有效",
                "reason": "localStorage_valid",
            }

        # Fallback detection: if localStorage check failed but page looks like logged-in app
        # Only allow fallback for /app/ paths that are not login/auth pages
        if _is_app_page_url(page_url) and not _looks_like_empty_login_page(page_title):
            logger.info(f"Fallback detection: Ozon Seller app page detected - {page_url}")
            return {
                "has_page": True,
                "is_logged_in": True,  # Treat as logged in for read-only queries
                "page_url": page_url,
                "needs_login": False,
                "message": "Detected Ozon Seller app page via CDP fallback",
                "reason": "seller_app_page_detected",
            }

        # Explicit login page detection - never treat as logged in
        if _is_login_page_url(page_url):
            return {
                "has_page": True,
                "is_logged_in": False,
                "page_url": page_url,
                "needs_login": True,
                "message": "Ozon Seller login page detected, please log in",
                "reason": "login_page_detected",
            }

        return {
            "has_page": True,
            "is_logged_in": False,
            "page_url": page_url,
            "needs_login": True,
            "message": "Ozon Seller 未登录或会话已过期，请重新登录",
            "reason": "localStorage_empty",
        }

    async def ensure_session(self, auto_refresh: bool = True) -> bool:
        """
        确保 Ozon Seller 会话有效

        Args:
            auto_refresh: 如果已登录但会话可能过期，是否自动刷新页面

        Returns:
            bool: 会话是否有效
        """
        status = await self.check_session()

        if status["is_logged_in"]:
            logger.info("Ozon Seller 会话有效")
            return True

        if not status["has_page"]:
            logger.warning("未找到 Ozon Seller 页面")
            return False

        # 尝试刷新页面
        if auto_refresh:
            page = await self._find_ozon_page()
            if page:
                await self._refresh_page(page)

                # 重新检查
                await asyncio.sleep(2)
                status = await self.check_session()
                return status["is_logged_in"]

        return False

    def get_login_instructions(self) -> str:
        """获取重新登录的操作指引"""
        return """
Ozon Seller 登录指引
====================

1. 打开 Chrome 或 Edge 浏览器（需启动调试模式）
2. 访问: https://seller.ozon.ru
3. 使用您的 Ozon Seller 账号登录
4. 登录后选择您的公司（如果有多家公司）
5. 进入: 分析 → 搜索查询
6. 保持页面打开，不要关闭

启动浏览器调试模式的方法：
- Chrome: chrome.exe --remote-debugging-port=9222
- Edge: msedge.exe --remote-debugging-port=9222

提示：
- Ozon Seller 会话会在一段时间不活动后过期
- 建议定期刷新页面或保持页面活跃
- 如果遇到权限错误，请重新登录
"""


# 全局会话管理器实例
ozon_session_manager = OzonSessionManager()


# 便捷函数
async def check_ozon_session() -> Dict[str, Any]:
    """检查 Ozon Seller 会话状态"""
    return await ozon_session_manager.check_session()


async def ensure_ozon_session() -> bool:
    """确保 Ozon Seller 会话有效"""
    return await ozon_session_manager.ensure_session()


# 测试代码
if __name__ == "__main__":
    import asyncio

    async def test():
        print("=" * 60)
        print("Ozon Seller 会话管理器测试")
        print("=" * 60)

        status = await check_ozon_session()
        print(f"\n会话状态:")
        print(f"  有页面: {status['has_page']}")
        print(f"  已登录: {status['is_logged_in']}")
        print(f"  需要登录: {status['needs_login']}")
        print(f"  消息: {status['message']}")

        if status['needs_login']:
            print("\n" + ozon_session_manager.get_login_instructions())

    asyncio.run(test())
