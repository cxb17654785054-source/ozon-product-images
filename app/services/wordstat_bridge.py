# -*- coding: utf-8 -*-
"""
Wordstat CDP 桥接服务
=====================================
通过 Chrome DevTools Protocol 连接用户正在运行的 Chrome，
利用用户浏览器中的 Yandex 登录态 + Яндекс Вордстат Extension
自动采集关键词搜索量数据。

原理:
  用户的 Chrome 已登录 Yandex、已安装扩展。
  我们通过 CDP (端口 9222) 连接上去，
  在后台打开 Wordstat 页面，读取搜索量数据。

用法:
  bridge = WordstatBridge()
  result = bridge.search("автоматическая поилка")
  print(result.search_volume)
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import time
import json
import re
import logging
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass, field

logger = logging.getLogger("services.wordstat_bridge")

# 缓存目录
CACHE_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "data", "wordstat_cache"
)
os.makedirs(CACHE_DIR, exist_ok=True)


@dataclass
class WordstatResult:
    """Wordstat 查询结果"""
    keyword: str
    search_volume: int = 0
    related_queries: List[Dict] = field(default_factory=list)
    fetched_at: str = ""
    source: str = "cdp_bridge"


class WordstatBridge:
    """
    Wordstat CDP 桥接器

    通过 Chrome DevTools Protocol 连接到用户正在运行的 Chrome，
    利用现成的 Yandex 登录态 + 扩展来获取 Wordstat 真实搜索量。

    前提: 用户需先运行 start_chrome_debug.bat 启动 Chrome 调试模式。
    """

    CDP_PORT = 9222
    CDP_HOST = "127.0.0.1"
    CACHE_TTL_HOURS = 24

    _chrome_pid = None  # 自动启动的 Chrome 进程 ID

    def __init__(self, cdp_host: str = None, cdp_port: int = None):
        self.cdp_host = cdp_host or self.CDP_HOST
        self.cdp_port = cdp_port or self.CDP_PORT
        self._browser = None
        self._context = None
        self._auto_launched = False  # 标记是否由我们自动启动的

    def _ensure_chrome(self) -> bool:
        """
        确保 Chrome 调试模式可用

        1. 先尝试连接已有 Chrome CDP
        2. 如果连不上，自动关闭 Chrome 并以调试模式重启
        """
        import socket

        # 先检查端口是否已开放
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        result = sock.connect_ex((self.cdp_host, self.cdp_port))
        sock.close()

        if result == 0:
            # 端口已开，尝试连接
            return self._connect()

        # 端口未开，自动启动 Chrome 调试模式
        logger.info("Chrome CDP 未运行，自动启动 Chrome 调试模式...")
        return self._launch_chrome()

    def _launch_chrome(self) -> bool:
        """
        自动启动 Chrome 调试模式

        直接使用用户真实的 Chrome 配置文件（含 Yandex 登录态和扩展），
        短暂的关闭→重启后 Chrome 会自动恢复所有标签页。

        流程:
          1. 关闭当前 Chrome（保存会话，释放配置文件锁）
          2. 以调试模式 + 用户真实配置启动
          3. Chrome 自动恢复所有标签页（Yandex 登录仍在）
          4. 我们通过 CDP 连接，在后台打开 Wordstat 搜索
        """
        import subprocess
        import time
        import socket

        # 1. 找 Chrome 可执行文件
        chrome_paths = [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        ]
        chrome_exe = None
        for p in chrome_paths:
            if os.path.exists(p):
                chrome_exe = p
                break

        if not chrome_exe:
            logger.error("未找到 Chrome 可执行文件")
            return False

        # 2. 用户真实的 Chrome 配置文件路径
        user_data_dir = os.path.expandvars(
            r"%LOCALAPPDATA%\Google\Chrome\User Data"
        )
        logger.info(f"使用用户 Chrome 配置: {user_data_dir}")

        # 3. 关闭正在运行的 Chrome（释放配置文件锁）
        logger.info("正在关闭已运行的 Chrome...")
        subprocess.run(
            ["taskkill", "/f", "/im", "chrome.exe"],
            capture_output=True, timeout=10
        )
        time.sleep(2)  # 等待进程完全退出

        # 4. 以调试模式启动 Chrome（使用用户真实配置）
        try:
            proc = subprocess.Popen(
                [
                    chrome_exe,
                    f"--remote-debugging-port={self.cdp_port}",
                    f"--user-data-dir={user_data_dir}",
                    "--no-first-run",
                    "--no-default-browser-check",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self._chrome_pid = proc.pid
            self._auto_launched = True
            logger.info(f"Chrome 已启动 (PID: {proc.pid}, 调试端口: {self.cdp_port})")

            # 5. 等待 CDP 就绪（最多 15 秒）
            for i in range(15):
                time.sleep(1)
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                try:
                    sock.connect((self.cdp_host, self.cdp_port))
                    sock.close()
                    logger.info("Chrome CDP 就绪")
                    break
                except:
                    sock.close()
            else:
                logger.error("Chrome 启动超时")
                return False

            # 6. 连接 CDP
            return self._connect()

        except Exception as e:
            logger.error(f"Chrome 自动启动失败: {e}")
            return False

    def _connect(self):
        """通过 CDP 连接到正在运行的 Chrome"""
        if self._browser:
            return True

        try:
            from playwright.sync_api import sync_playwright

            self._pw = sync_playwright().start()
            self._browser = self._pw.chromium.connect_over_cdp(
                f"http://{self.cdp_host}:{self.cdp_port}"
            )
            logger.info(f"已连接到 Chrome CDP (端口 {self.cdp_port})")
            return True

        except Exception as e:
            logger.error(f"Chrome CDP 连接失败: {e}")
            return False

    def search(self, keyword: str) -> Optional[WordstatResult]:
        """
        搜索单个关键词，获取搜索量

        Args:
            keyword: 俄语关键词

        Returns:
            WordstatResult 或 None
        """
        # 1. 检查缓存
        cached = self._load_cache(keyword)
        if cached:
            return cached

        # 2. 确保 Chrome 可用（自动启动）
        if not self._ensure_chrome():
            return None

        # 3. 创建新标签页搜索
        result = self._search_in_page(keyword)

        # 4. 缓存结果
        if result and result.search_volume > 0:
            self._save_cache(result)

        return result

    def _search_in_page(self, keyword: str) -> Optional[WordstatResult]:
        """
        在 Chrome 中打开 Wordstat 搜索页，提取搜索量

        利用用户现有 Yandex 登录态 + 扩展，直接访问 Wordstat
        """
        import urllib.parse

        page = None
        try:
            # 获取当前 browser context
            contexts = self._browser.contexts
            if contexts:
                context = contexts[0]
            else:
                context = self._browser.new_context()

            # 新建标签页
            page = context.new_page()

            # 导航到 Wordstat 搜索页
            encoded_kw = urllib.parse.quote(keyword)
            search_url = f"https://wordstat.yandex.ru/?view=table&words={encoded_kw}"

            logger.info(f"打开 Wordstat: {keyword}")
            page.goto(search_url, timeout=30000, wait_until="domcontentloaded")

            # 等待页面渲染 + React 加载数据
            time.sleep(3)
            page.wait_for_load_state("networkidle")
            time.sleep(5)  # 额外等待 XHR 数据加载

            # 检查是否被重定向到登录
            if "passport" in page.url:
                logger.warning("被重定向到登录页，用户可能未登录 Yandex")
                return None

            # 提取页面文本
            body_text = page.inner_text("body")

            # 搜索 "показов в месяц" 模式提取搜索量
            volume = self._extract_volume(body_text)

            if volume > 0:
                logger.info(f"搜索成功 [{keyword}]: {volume}次/月")
                return WordstatResult(
                    keyword=keyword,
                    search_volume=volume,
                    fetched_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
                    source="cdp_bridge",
                )

            # 如果页面中没有 показов，可能是数据还没加载完
            # 再等等，检查是否有 React 渲染的搜索量数据
            time.sleep(5)
            body_text = page.inner_text("body")
            volume = self._extract_volume(body_text)

            if volume > 0:
                logger.info(f"搜索成功(二次等待) [{keyword}]: {volume}次/月")
                return WordstatResult(
                    keyword=keyword,
                    search_volume=volume,
                    fetched_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
                    source="cdp_bridge",
                )

            logger.warning(f"未能提取搜索量 [{keyword}], 页面内容: {body_text[:200]}")
            return None

        except Exception as e:
            logger.error(f"搜索失败 [{keyword}]: {e}")
            return None

        finally:
            # 关闭标签页
            if page:
                try:
                    page.close()
                except:
                    pass

    def _extract_volume(self, text: str) -> int:
        """从页面文本中提取搜索量"""
        # 俄语格式: "12 345 показов в месяц"
        patterns = [
            r'(\d[\d\s]*)\s*показов\s*в\s*месяц',
            r'(\d[\d\s]*)\s*показов',
            r'(\d[\d\s]*)\s*показ',
        ]
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                try:
                    vol = int(matches[0].replace(" ", "").replace(" ", ""))
                    if vol > 0:
                        return vol
                except:
                    pass
        return 0

    def batch_search(self, keywords: List[str]) -> Dict[str, int]:
        """
        批量搜索关键词

        Args:
            keywords: 关键词列表

        Returns:
            {keyword: search_volume, ...}
        """
        results = {}
        for i, kw in enumerate(keywords):
            try:
                result = self.search(kw)
                results[kw] = result.search_volume if result else 0
                # 间隔1秒避免请求过快
                if i < len(keywords) - 1:
                    time.sleep(1)
            except Exception as e:
                logger.warning(f"批量搜索失败 [{kw}]: {e}")
                results[kw] = 0
        return results

    def check_connection(self) -> bool:
        """检查 Chrome CDP 是否可用"""
        if self._connect():
            self.close()
            return True
        return False

    def close(self):
        """清理连接"""
        if self._browser:
            try:
                # 只关闭 CDP 连接，不关闭 Chrome
                pass
            except:
                pass
        if hasattr(self, '_pw') and self._pw:
            try:
                self._pw.stop()
            except:
                pass
        self._browser = None
        self._pw = None

    def _load_cache(self, keyword: str) -> Optional[WordstatResult]:
        """从缓存加载"""
        safe_key = re.sub(r'[^a-zа-я0-9_-]', '_', keyword.lower().strip())[:100]
        cache_path = os.path.join(CACHE_DIR, f"{safe_key}.json")

        if os.path.exists(cache_path):
            try:
                with open(cache_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)

                fetched = datetime.strptime(data.get("fetched_at", "2000-01-01 00:00"), "%Y-%m-%d %H:%M")
                if datetime.now() - fetched < timedelta(hours=self.CACHE_TTL_HOURS):
                    return WordstatResult(**data)
                else:
                    os.remove(cache_path)
            except Exception as e:
                logger.debug(f"缓存读取失败: {e}")

        return None

    def _save_cache(self, result: WordstatResult):
        """保存到缓存"""
        safe_key = re.sub(r'[^a-zа-я0-9_-]', '_', result.keyword.lower().strip())[:100]
        cache_path = os.path.join(CACHE_DIR, f"{safe_key}.json")

        try:
            with open(cache_path, 'w', encoding='utf-8') as f:
                json.dump({
                    "keyword": result.keyword,
                    "search_volume": result.search_volume,
                    "fetched_at": result.fetched_at,
                    "source": result.source,
                }, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.debug(f"缓存写入失败: {e}")


# ============================================================
# API 路由处理器
# ============================================================

class WordstatBridgeHandler:
    """
    Wordstat 桥接器的 HTTP 接口封装

    在 FastAPI 路由中调用:
        handler = WordstatBridgeHandler()
        result = await handler.search("keyword")
    """

    def __init__(self):
        self._bridge = None

    def _get_bridge(self) -> WordstatBridge:
        if self._bridge is None:
            self._bridge = WordstatBridge()
        return self._bridge

    def search(self, keyword: str) -> Optional[WordstatResult]:
        """同步包装 search"""
        bridge = self._get_bridge()
        try:
            return bridge.search(keyword)
        finally:
            bridge.close()

    def batch_search(self, keywords: List[str]) -> Dict[str, int]:
        """同步包装 batch_search"""
        bridge = self._get_bridge()
        try:
            return bridge.batch_search(keywords)
        finally:
            bridge.close()

    def check_connection(self) -> dict:
        """
        检查 Chrome CDP 连接状态

        Returns:
            {"connected": bool, "message": str}
        """
        bridge = self._get_bridge()
        try:
            ok = bridge.check_connection()
            if ok:
                return {"connected": True, "message": "Chrome CDP 连接正常"}
            else:
                return {"connected": False, "message": "Chrome CDP 不可用，请运行 start_chrome_debug.bat"}
        finally:
            bridge.close()


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(message)s")
    print("=" * 60)
    print("Wordstat CDP 桥接器测试")
    print("=" * 60)

    bridge = WordstatBridge()

    # 1. 检查连接
    if not bridge._connect():
        print("\n❌ 请先运行 start_chrome_debug.bat 启动 Chrome 调试模式")
        sys.exit(1)

    print("\n✅ Chrome CDP 连接成功")

    # 2. 搜索测试
    test_kw = "автоматическая поилка"
    print(f"\n搜索: {test_kw}")
    result = bridge.search(test_kw)

    if result:
        print(f"  搜索量: {result.search_volume}次/月")
        print(f"  来源: {result.source}")
        print(f"  时间: {result.fetched_at}")
    else:
        print("  ❌ 获取失败")

    # 3. 批量测试
    print("\n批量搜索:")
    keywords = ["когтеточка для кошек", "лежанка для собак"]
    results = bridge.batch_search(keywords)
    for kw, vol in results.items():
        print(f"  {kw}: {vol}次/月")

    bridge.close()
    print("\n测试完成!")
