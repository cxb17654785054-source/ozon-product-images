# -*- coding: utf-8 -*-
"""
浏览器自动化工具
通过 Chrome DevTools Protocol (CDP) 自动操作浏览器
可用于：
1. 自动登录网站
2. 自动检查账户信息
3. 自动获取网页数据
4. 自动填写表单
"""

import asyncio
import json
import logging
import subprocess
import time
import os
from typing import Optional, Dict, Any, List

import httpx
import websockets

logger = logging.getLogger("browser_automation")


class BrowserAutomation:
    """
    Chrome CDP 浏览器自动化

    使用方法：
    1. 先启动 Chrome 调试模式（自动或手动）
    2. 使用 navigate() 打开网页
    3. 使用 evaluate() 执行 JavaScript
    4. 使用 screenshot() 截图
    """

    CDP_PORT = 9222
    CDP_HOST = "localhost"

    def __init__(self, port: int = 9222):
        self.port = port
        self.ws = None
        self.page_id = None
        self.ws_url = None
        self.msg_id = 1

    async def _send(self, method: str, params: dict = None) -> dict:
        """发送 CDP 命令"""
        if not self.ws:
            raise RuntimeError("未连接到浏览器")

        msg = {"id": self.msg_id, "method": method, "params": params or {}}
        self.msg_id += 1

        await self.ws.send(json.dumps(msg))

        while True:
            raw = await self.ws.recv()
            resp = json.loads(raw)
            if resp.get("id") == msg["id"] - 1:
                return resp

    def start_chrome(self, profile_dir: str = None) -> bool:
        """
        启动 Chrome 调试模式

        Args:
            profile_dir: Chrome 用户数据目录（可选，用于保持登录状态）

        Returns:
            bool: 是否成功启动
        """
        # 检查是否已经运行
        try:
            resp = httpx.get(f"http://localhost:{self.port}/json/list", timeout=2)
            if resp.status_code == 200:
                logger.info(f"Chrome CDP 已在端口 {self.port} 运行")
                return True
        except:
            pass

        # 查找浏览器路径 (优先 Edge，其次 Chrome)
        browser_paths = [
            # Edge
            os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
            os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
            # Chrome
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        ]

        browser_exe = None
        for path in browser_paths:
            if os.path.exists(path):
                browser_exe = path
                break

        if not browser_exe:
            logger.error("未找到 Chrome 或 Edge 浏览器")
            return False

        # 设置用户数据目录
        if not profile_dir:
            profile_dir = os.path.join(os.environ.get("TEMP", "/tmp"), "chrome_debug_profile")

        os.makedirs(profile_dir, exist_ok=True)

        # 启动浏览器
        cmd = [
            browser_exe,
            f"--remote-debugging-port={self.port}",
            f"--user-data-dir={profile_dir}",
            "--no-first-run",
            "--no-default-browser-check",
        ]

        logger.info(f"启动浏览器: {browser_exe}")
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        # 等待启动
        for i in range(10):
            time.sleep(1)
            try:
                resp = httpx.get(f"http://localhost:{self.port}/json/list", timeout=2)
                if resp.status_code == 200:
                    logger.info(f"Chrome CDP 启动成功 (端口 {self.port})")
                    return True
            except:
                pass

        logger.error("Chrome CDP 启动超时")
        return False

    async def connect(self) -> bool:
        """连接到 Chrome CDP"""
        try:
            # 获取页面列表
            async with httpx.AsyncClient() as client:
                resp = await client.get(f"http://localhost:{self.port}/json/list", timeout=5)
                pages = resp.json()

            if not pages:
                # 创建新页面
                async with httpx.AsyncClient() as client:
                    resp = await client.put(
                        f"http://localhost:{self.port}/json/new",
                        params={"url": "about:blank"},
                        timeout=5
                    )
                    page = resp.json()
                    self.ws_url = page.get("webSocketDebuggerUrl")
            else:
                self.ws_url = pages[0].get("webSocketDebuggerUrl")

            if not self.ws_url:
                logger.error("无法获取 WebSocket URL")
                return False

            # 连接 WebSocket
            self.ws = await websockets.connect(self.ws_url, max_size=10*1024*1024)

            # 启用必要的域
            await self._send("Page.enable")
            await self._send("Runtime.enable")
            await self._send("Network.enable")

            logger.info("已连接到浏览器")
            return True

        except Exception as e:
            logger.error(f"连接失败: {e}")
            return False

    async def disconnect(self):
        """断开连接"""
        if self.ws:
            await self.ws.close()
            self.ws = None

    async def navigate(self, url: str, wait: bool = True, timeout: int = 30) -> bool:
        """
        导航到指定 URL

        Args:
            url: 目标 URL
            wait: 是否等待页面加载完成
            timeout: 超时时间（秒）

        Returns:
            bool: 是否成功
        """
        logger.info(f"导航到: {url}")

        result = await self._send("Page.navigate", {"url": url})

        if result.get("error"):
            logger.error(f"导航失败: {result['error']}")
            return False

        if wait:
            # 等待页面加载
            for _ in range(timeout):
                state = await self._send("Runtime.evaluate", {
                    "expression": "document.readyState",
                    "returnByValue": True
                })
                if state.get("result", {}).get("result", {}).get("value") == "complete":
                    await asyncio.sleep(0.5)  # 额外等待动态内容
                    return True
                await asyncio.sleep(1)

            logger.warning("页面加载超时")

        return True

    async def evaluate(self, script: str, await_promise: bool = False) -> Any:
        """
        执行 JavaScript

        Args:
            script: JavaScript 代码
            await_promise: 是否等待 Promise

        Returns:
            执行结果
        """
        result = await self._send("Runtime.evaluate", {
            "expression": script,
            "returnByValue": True,
            "awaitPromise": await_promise
        })

        if result.get("error"):
            return None

        return result.get("result", {}).get("result", {}).get("value")

    async def click(self, selector: str) -> bool:
        """点击元素"""
        script = f"""
        (function() {{
            const el = document.querySelector('{selector}');
            if (el) {{
                el.click();
                return true;
            }}
            return false;
        }})()
        """
        return await self.evaluate(script)

    async def type_text(self, selector: str, text: str) -> bool:
        """输入文字"""
        script = f"""
        (function() {{
            const el = document.querySelector('{selector}');
            if (el) {{
                el.value = '{text}';
                el.dispatchEvent(new Event('input', {{ bubbles: true }}));
                return true;
            }}
            return false;
        }})()
        """
        return await self.evaluate(script)

    async def get_text(self, selector: str) -> Optional[str]:
        """获取元素文本"""
        script = f"""
        (function() {{
            const el = document.querySelector('{selector}');
            return el ? el.textContent : null;
        }})()
        """
        return await self.evaluate(script)

    async def get_html(self, selector: str = "body") -> Optional[str]:
        """获取元素 HTML"""
        script = f"""
        (function() {{
            const el = document.querySelector('{selector}');
            return el ? el.innerHTML : null;
        }})()
        """
        return await self.evaluate(script)

    async def screenshot(self, save_path: str = None) -> Optional[bytes]:
        """截图"""
        result = await self._send("Page.captureScreenshot", {
            "format": "png"
        })

        if result.get("error"):
            return None

        import base64
        data = result.get("result", {}).get("data")
        if data:
            img_bytes = base64.b64decode(data)
            if save_path:
                with open(save_path, "wb") as f:
                    f.write(img_bytes)
                logger.info(f"截图保存到: {save_path}")
            return img_bytes
        return None

    async def wait_for_element(self, selector: str, timeout: int = 10) -> bool:
        """等待元素出现"""
        for _ in range(timeout):
            exists = await self.evaluate(f"!!document.querySelector('{selector}')")
            if exists:
                return True
            await asyncio.sleep(1)
        return False

    async def scroll_to_bottom(self):
        """滚动到页面底部"""
        await self.evaluate("window.scrollTo(0, document.body.scrollHeight)")

    async def get_cookies(self) -> List[dict]:
        """获取所有 cookies"""
        result = await self._send("Network.getAllCookies")
        return result.get("result", {}).get("cookies", [])

    async def set_cookie(self, name: str, value: str, domain: str):
        """设置 cookie"""
        await self._send("Network.setCookie", {
            "name": name,
            "value": value,
            "domain": domain
        })


# 便捷函数
async def check_topvisor_account() -> dict:
    """
    自动检查 Topvisor 账户信息

    Returns:
        dict: 账户信息
    """
    browser = BrowserAutomation()

    # 启动 Chrome
    browser.start_chrome()

    # 连接
    if not await browser.connect():
        return {"error": "无法连接到浏览器"}

    result = {}

    try:
        # 1. 打开 Topvisor 登录页
        await browser.navigate("https://topvisor.com/login/")
        await asyncio.sleep(2)

        # 2. 检查是否已登录
        page_content = await browser.get_html()

        if "logout" in page_content.lower() or "account" in page_content.lower():
            result["logged_in"] = True
            logger.info("已登录 Topvisor")
        else:
            result["logged_in"] = False
            logger.info("未登录 Topvisor，需要手动登录")

            # 等待用户手动登录
            logger.info("请在浏览器中手动登录，登录完成后按回车继续...")
            input()

            # 重新检查
            await browser.navigate("https://topvisor.com/")
            page_content = await browser.get_html()
            result["logged_in"] = "logout" in page_content.lower()

        if result.get("logged_in"):
            # 3. 获取账户信息
            await browser.navigate("https://topvisor.com/account/")
            await asyncio.sleep(2)

            # 获取余额
            balance = await browser.get_text(".balance-value")
            result["balance"] = balance

            # 获取用户名
            username = await browser.get_text(".user-name")
            result["username"] = username

            # 截图
            await browser.screenshot("topvisor_account.png")
            result["screenshot"] = "topvisor_account.png"

            # 4. 检查项目关键词搜索量
            await browser.navigate("https://topvisor.com/projects/28492633/keywords/")
            await asyncio.sleep(3)

            # 获取关键词表格
            keywords_html = await browser.get_html(".keywords-table")
            result["has_keywords_data"] = bool(keywords_html)

            # 截图关键词页面
            await browser.screenshot("topvisor_keywords.png")
            result["keywords_screenshot"] = "topvisor_keywords.png"

    except Exception as e:
        result["error"] = str(e)

    finally:
        await browser.disconnect()

    return result


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding='utf-8')

    print("="*60)
    print("浏览器自动化工具 - Topvisor 账户检查")
    print("="*60)
    print()

    result = asyncio.run(check_topvisor_account())

    print()
    print("结果:")
    for k, v in result.items():
        print(f"  {k}: {v}")
