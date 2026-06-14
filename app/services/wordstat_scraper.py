# -*- coding: utf-8 -*-
"""
Yandex Wordstat 爬虫
=====================================
绕过 API 限制，直接爬取 wordstat.yandex.ru 获取真实搜索量

原理:
1. 用 Yandex OAuth token 获取登录 cookies
2. 用 Playwright 加载 Wordstat 页面（已登录状态）
3. 搜索关键词，提取搜索量数据
4. 缓存结果，避免重复请求
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import json
import logging
import time
import re
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass, field

logger = logging.getLogger("services.wordstat_scraper")

# 项目根目录
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# 缓存文件路径
CACHE_DIR = os.path.join(PROJECT_ROOT, "data", "wordstat_cache")
os.makedirs(CACHE_DIR, exist_ok=True)


@dataclass
class WordstatResult:
    """Wordstat 查询结果"""
    keyword: str
    search_volume: int = 0
    related_queries: List[Dict] = field(default_factory=list)  # [{"query": "...", "volume": 123}, ...]
    region: str = "all"
    fetched_at: str = ""
    source: str = "wordstat_scraper"


class WordstatScraper:
    """
    Yandex Wordstat 爬虫

    用法:
        scraper = WordstatScraper()
        result = scraper.search("автоматическая поилка")
        print(f"搜索量: {result.search_volume}")
    """

    # 缓存有效期（小时）
    CACHE_TTL_HOURS = 24

    def __init__(self):
        self._cookies = None
        self._token = None
        self._browser = None

    def _load_token(self) -> Optional[str]:
        """加载保存的 Yandex OAuth token"""
        if self._token:
            return self._token

        token_path = os.path.join(PROJECT_ROOT, "data", "yandex_token.json")
        if os.path.exists(token_path):
            try:
                with open(token_path, 'r') as f:
                    data = json.load(f)
                self._token = data.get("access_token")
                return self._token
            except Exception as e:
                logger.warning(f"加载token失败: {e}")
        return None

    def _fetch_cookies(self) -> Optional[Dict]:
        """
        用 OAuth token 获取 Yandex 完整 session cookies

        访问多个 Yandex 域名收集完整 cookie 集合（含 ys、is_gdpr、bh 等），
        确保后续 Playwright 请求不会被重定向到登录页。
        """
        if self._cookies:
            return self._cookies

        token = self._load_token()
        if not token:
            logger.warning("无有效 OAuth token，无法获取 cookies")
            return None

        try:
            import requests

            session = requests.Session()
            session.headers.update({
                "Authorization": f"Bearer {token}",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
            })

            # 访问多个 Yandex 域名获取完整 cookie
            for domain in [
                "https://yandex.ru/",
                "https://passport.yandex.ru/",
                "https://login.yandex.ru/",
                "https://wordstat.yandex.ru/",
            ]:
                try:
                    session.get(domain, timeout=10)
                except Exception:
                    pass

            # 收集完整 cookies（含域、路径、安全标记）
            cookie_list = []
            for cookie in session.cookies:
                cookie_list.append({
                    "name": cookie.name,
                    "value": cookie.value,
                    "domain": cookie.domain,
                    "path": cookie.path or "/",
                    "secure": cookie.secure or False,
                    "httpOnly": cookie.has_nonstandard_attr("httponly") if hasattr(cookie, 'has_nonstandard_attr') else False,
                })

            if cookie_list:
                self._cookies = cookie_list
                logger.info(f"获取到 {len(cookie_list)} 个 Yandex session cookies")
                return cookie_list

            logger.warning("未获取到任何 cookies")
            return None

        except Exception as e:
            logger.error(f"获取 cookies 异常: {e}")
            return None

    def search(self, keyword: str, region: str = "all") -> Optional[WordstatResult]:
        """
        搜索关键词，获取搜索量数据

        Args:
            keyword: 俄语关键词
            region: 地区 (默认 all=俄罗斯全体)

        Returns:
            WordstatResult 或 None (失败)
        """
        # 1. 检查缓存
        cached = self._load_cache(keyword, region)
        if cached:
            logger.info(f"使用缓存数据 [{keyword}]: {cached.search_volume}次/月")
            return cached

        # 2. 获取 cookies
        cookies = self._fetch_cookies()
        if not cookies:
            logger.warning("无法获取登录 cookies，使用 Playwright 免登录")
            return self._scrape_with_playwright(keyword, region)

        # 3. 用 requests + cookies 直接访问 Wordstat
        result = self._scrape_with_cookies(keyword, region, cookies)
        if result:
            self._save_cache(result)
            return result

        # 4. 降级: 用 Playwright 带 cookies 访问
        logger.info("requests 方式失败，降级到 Playwright")
        result = self._scrape_with_playwright(keyword, region, cookies)
        if result:
            self._save_cache(result)
            return result

        return None

    def _scrape_with_cookies(self, keyword: str, region: str, cookies: Dict) -> Optional[WordstatResult]:
        """
        用 requests + cookies 直接请求 Wordstat 搜索页面

        步骤:
        1. 用 cookies 构建 requests session
        2. 直接请求 Wordstat 搜索 URL (已登录状态)
        3. 从返回的 HTML 中尝试提取搜索量
        4. 如果数据不在 HTML 中（React SPA），交给 Playwright 处理
        """
        try:
            import requests
            import urllib.parse

            session = requests.Session()
            # 注入 cookies（支持 dict 和 list 两种格式）
            if isinstance(cookies, dict):
                for name, value in cookies.items():
                    session.cookies.set(name, value)
            elif isinstance(cookies, list):
                for c in cookies:
                    if isinstance(c, dict) and "name" in c and "value" in c:
                        session.cookies.set(c["name"], c["value"])

            session.headers.update({
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
            })

            # 搜索 URL
            encoded_kw = urllib.parse.quote(keyword)
            search_url = f"https://wordstat.yandex.ru/?view=table&words={encoded_kw}"

            resp = session.get(search_url, timeout=15)
            if resp.status_code == 200 and "passport" not in resp.url:
                html = resp.text
                volume = self._extract_volume_from_html(html, keyword)
                if volume > 0:
                    return WordstatResult(
                        keyword=keyword,
                        search_volume=volume,
                        region=region,
                        fetched_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
                        source="wordstat_scraper",
                    )

            return None

        except Exception as e:
            logger.debug(f"requests 方式失败: {e}")
            return None

    def _scrape_with_playwright(self, keyword: str, region: str = "all",
                                cookies: Dict = None) -> Optional[WordstatResult]:
        """
        用 Playwright 浏览器渲染页面，提取搜索量

        适用于 requests 无法获取 JSON 数据的场景。
        """
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
                    locale="ru-RU",
                )

                # 注入完整 cookies（含域、路径、安全标记）
                if cookies:
                    # cookies 可能是 dict 或 list
                    if isinstance(cookies, dict):
                        for name, value in cookies.items():
                            context.add_cookies([{
                                "name": name,
                                "value": value,
                                "domain": ".yandex.ru",
                                "path": "/",
                            }])
                    elif isinstance(cookies, list):
                        for c in cookies:
                            if isinstance(c, dict) and "name" in c and "value" in c:
                                context.add_cookies([{
                                    "name": c["name"],
                                    "value": c["value"],
                                    "domain": c.get("domain", ".yandex.ru"),
                                    "path": c.get("path", "/"),
                                }])

                page = context.new_page()

                # 导航到 Wordstat 搜索页
                search_url = f"https://wordstat.yandex.ru/?view=table&words={keyword}"
                page.goto(search_url, timeout=45000, wait_until="domcontentloaded")

                # 等待页面渲染
                time.sleep(3)
                page.wait_for_load_state("networkidle")
                time.sleep(2)

                # 检查是否被重定向到登录页
                if "passport" in page.url:
                    logger.warning("被重定向到登录页，cookie 可能已过期")
                    browser.close()
                    return None

                # 获取页面文本
                body_text = page.inner_text("body")

                # 提取搜索量
                volume = self._extract_volume_from_text(body_text, keyword)

                if volume > 0:
                    result = WordstatResult(
                        keyword=keyword,
                        search_volume=volume,
                        region=region,
                        fetched_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
                        source="wordstat_playwright",
                    )
                    browser.close()
                    return result

                # 尝试查找搜索结果表格
                try:
                    # 查找包含数字的元素（通常是搜索量）
                    page.wait_for_selector('[class*="volume"]', timeout=5000)
                    vol_elements = page.query_selector_all('[class*="volume"]')
                    for el in vol_elements:
                        text = el.inner_text().strip()
                        # 搜索量格式如 "12 345" 或 "12 345 показов в месяц"
                        nums = re.findall(r'[\d\s]+', text)
                        if nums:
                            vol = int(nums[0].replace(" ", ""))
                            if vol > 0:
                                result = WordstatResult(
                                    keyword=keyword,
                                    search_volume=vol,
                                    region=region,
                                    fetched_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
                                    source="wordstat_playwright",
                                )
                                browser.close()
                                return result
                except Exception:
                    pass

                logger.debug(f"未能从 Playwright 结果中提取搜索量 [{keyword}]")
                browser.close()
                return None

        except ImportError:
            logger.warning("Playwright 不可用")
            return None
        except Exception as e:
            logger.error(f"Playwright 爬取失败: {e}")
            return None

    def _extract_volume_from_html(self, html: str, keyword: str) -> int:
        """从 HTML 中提取搜索量"""
        # 尝试匹配 "показов в месяц" 前面的数字
        patterns = [
            r'(\\d[\\d\\s]*)\\s*показов\\s*в\\s*месяц',
            r'(\\d[\\d\\s]*)\\s*показ',
            r'"volume":\\s*(\\d+)',
            r'"shows":\\s*(\\d+)',
        ]
        for pattern in patterns:
            match = re.search(pattern, html)
            if match:
                try:
                    return int(match.group(1).replace(" ", ""))
                except:
                    pass
        return 0

    def _extract_volume_from_json(self, data: dict, keyword: str) -> int:
        """从 JSON 中提取搜索量"""
        try:
            # 递归搜索 volume 或 shows 字段
            if isinstance(data, dict):
                for key in ["volume", "shows", "count", "value"]:
                    if key in data:
                        try:
                            return int(data[key])
                        except (ValueError, TypeError):
                            pass
                for v in data.values():
                    result = self._extract_volume_from_json(v, keyword)
                    if result:
                        return result
            elif isinstance(data, list):
                for item in data:
                    result = self._extract_volume_from_json(item, keyword)
                    if result:
                        return result
        except:
            pass
        return 0

    def _extract_volume_from_text(self, text: str, keyword: str) -> int:
        """从页面文本中提取搜索量"""
        # 俄语格式: "12 345 показов в месяц"
        patterns = [
            r'(\\d[\\d\\s]*)\\s*показов\\s*в\\s*месяц',
            r'(\\d[\\d\\s]*)\\s*показ',
        ]
        for pattern in patterns:
            matches = re.findall(pattern, text)
            if matches:
                try:
                    return int(matches[0].replace(" ", ""))
                except:
                    pass
        return 0

    def _load_cache(self, keyword: str, region: str) -> Optional[WordstatResult]:
        """从缓存加载"""
        cache_key = f"{region}:{keyword.lower().strip()}"
        safe_key = re.sub(r'[^a-zа-я0-9_-]', '_', cache_key)[:100]
        cache_path = os.path.join(CACHE_DIR, f"{safe_key}.json")

        if os.path.exists(cache_path):
            try:
                with open(cache_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)

                # 检查是否过期
                fetched = datetime.strptime(data.get("fetched_at", "2000-01-01 00:00"), "%Y-%m-%d %H:%M")
                if datetime.now() - fetched < timedelta(hours=self.CACHE_TTL_HOURS):
                    return WordstatResult(**data)
                else:
                    # 过期删除
                    os.remove(cache_path)
            except Exception as e:
                logger.debug(f"缓存读取失败: {e}")

        return None

    def _save_cache(self, result: WordstatResult):
        """保存到缓存"""
        cache_key = f"{result.region}:{result.keyword.lower().strip()}"
        safe_key = re.sub(r'[^a-zа-я0-9_-]', '_', cache_key)[:100]
        cache_path = os.path.join(CACHE_DIR, f"{safe_key}.json")

        try:
            with open(cache_path, 'w', encoding='utf-8') as f:
                json.dump({
                    "keyword": result.keyword,
                    "search_volume": result.search_volume,
                    "related_queries": result.related_queries,
                    "region": result.region,
                    "fetched_at": result.fetched_at,
                    "source": result.source,
                }, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.debug(f"缓存写入失败: {e}")

    def batch_search(self, keywords: List[str], region: str = "all") -> Dict[str, int]:
        """
        批量搜索关键词

        Args:
            keywords: 关键词列表
            region: 地区

        Returns:
            {keyword: search_volume, ...}
        """
        results = {}
        for i, kw in enumerate(keywords):
            try:
                result = self.search(kw, region)
                if result:
                    results[kw] = result.search_volume
                else:
                    results[kw] = 0
                # 避免请求过快
                if i < len(keywords) - 1:
                    time.sleep(1)
            except Exception as e:
                logger.warning(f"搜索失败 [{kw}]: {e}")
                results[kw] = 0
        return results

    def close(self):
        """清理资源"""
        self._browser = None


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("=" * 60)
    print("Wordstat 爬虫测试")
    print("=" * 60)

    scraper = WordstatScraper()

    test_keywords = [
        "автоматическая поилка",
        "когтеточка для кошек",
        "лежанка для собак",
    ]

    for kw in test_keywords:
        print(f"\n搜索: {kw}")
        result = scraper.search(kw)
        if result:
            print(f"  搜索量: {result.search_volume}次/月")
            print(f"  数据源: {result.source}")
            print(f"  时间: {result.fetched_at}")
        else:
            print(f"  ❌ 获取失败")

    print("\n" + "=" * 60)
    print("测试完成!")
