# -*- coding: utf-8 -*-
"""
Ozon 搜索查询 API 客户端
=============================
从 Ozon 卖家后台的"分析 → 搜索查询"功能获取全平台关键词数据。

数据来源:
- API 端点: https://seller.ozon.ru/api/site/searchteam/Stats/queries/search/v2
- 需要: 登录 Ozon Seller 后台的 session cookies

数据字段:
- query: 搜索词
- count: 搜索热度（搜索次数）
- uniqQueriesWCa: 加购次数
- ca: 加购率 (%)
- ord: 订单数
- searchUsersToOrdUsers: 转化率 (%)
- gmv: 销售额（卢布）
- avgCaRub: 平均客单价
- itemsViews: 展示商品数量
- uniqSellers: 竞争者数量
- usersWithoutInterectionCount: 无操作搜索次数
- usersWithoutInterectionShare: 无操作率 (%)
"""

import asyncio
import json
import logging
import os
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from pathlib import Path
import httpx

logger = logging.getLogger("ozon_search_query")

# 项目根目录
PROJECT_ROOT = Path(__file__).parent.parent.parent
DATA_DIR = PROJECT_ROOT / "data" / "ozon_keywords"
CACHE_DIR = DATA_DIR / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)


@dataclass
class SearchQueryData:
    """Ozon 搜索查询数据"""
    query: str                          # 搜索词
    search_count: int                   # 搜索热度
    add_to_cart: int                    # 加购次数
    add_to_cart_rate: float             # 加购率 (%)
    orders: int                         # 订单数
    conversion_rate: float              # 转化率 (%)
    revenue_rub: int                    # 销售额（卢布）
    avg_price_rub: int                  # 平均客单价
    product_count: int                   # 展示商品数
    seller_count: int                    # 竞争者数量
    no_action_count: int                 # 无操作搜索数
    no_action_rate: float               # 无操作率 (%)
    soft_query_count: int = 0           # 类似结果搜索数
    zr_count: int = 0                   # 无结果搜索数
    avg_review_count: float = 0         # 平均评价量
    avg_rating: float = 0               # 平均评分
    trend_data: List = field(default_factory=list)  # 趋势数据
    source: str = "ozon_api"
    collected_at: str = ""
    period: str = "days_7"

    def __post_init__(self):
        if not self.collected_at:
            self.collected_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    @property
    def competition_level(self) -> str:
        """竞争级别"""
        if self.seller_count < 10:
            return "very_low"
        elif self.seller_count < 30:
            return "low"
        elif self.seller_count < 60:
            return "medium"
        elif self.seller_count < 120:
            return "high"
        else:
            return "very_high"

    @property
    def market_size(self) -> str:
        """市场规模"""
        if self.revenue_rub >= 100_000_000:  # 1亿+
            return "huge"
        elif self.revenue_rub >= 10_000_000:  # 1000万+
            return "large"
        elif self.revenue_rub >= 1_000_000:  # 100万+
            return "medium"
        else:
            return "small"

    @property
    def opportunity_score(self) -> float:
        """
        机会评分 (0-100)

        评分逻辑:
        - 高搜索量 + 高转化率 + 低竞争 + 适中客单价 = 高分
        """
        score = 0.0

        # 1. 搜索热度得分 (0-20分)
        if self.search_count >= 100_000:
            score += 20
        elif self.search_count >= 50_000:
            score += 15
        elif self.search_count >= 10_000:
            score += 10
        elif self.search_count >= 5_000:
            score += 5
        else:
            score += 2

        # 2. 转化率得分 (0-30分)
        score += min(self.conversion_rate * 5, 30)

        # 3. 竞争度得分 (0-30分，低竞争高分)
        if self.seller_count <= 10:
            score += 30
        elif self.seller_count <= 30:
            score += 20
        elif self.seller_count <= 60:
            score += 10
        elif self.seller_count <= 120:
            score += 5

        # 4. 无操作率扣分 (高无操作率说明用户找不到想要的)
        score -= min(self.no_action_rate / 3, 10)

        # 5. 客单价得分 (适中价位更有利)
        if 500 <= self.avg_price_rub <= 3000:
            score += 10
        elif 3000 < self.avg_price_rub <= 5000:
            score += 5

        return round(max(0, min(100, score)), 1)

    def to_dict(self) -> dict:
        """转换为字典"""
        return asdict(self)


class OzonSearchQueryClient:
    """
    Ozon 搜索查询 API 客户端

    用法:
        client = OzonSearchQueryClient()

        # 方式1: 从已登录的浏览器获取 cookies
        await client.init_from_browser()

        # 方式2: 手动设置 cookies
        client.set_cookies(cookie_string)

        # 获取数据
        queries = await client.get_search_queries(limit=100)

        for q in queries:
            print(f"{q.query}: 搜索{q.search_count}, 转化{q.conversion_rate}%, 评分{q.opportunity_score}")
    """

    API_URL = "https://seller.ozon.ru/api/site/searchteam/Stats/queries/search/v2"
    API_DOMAIN = "seller.ozon.ru"
    CACHE_HOURS = 24  # 缓存有效期

    def __init__(self):
        self.cookies: Dict[str, str] = {}
        self._http_client: Optional[httpx.AsyncClient] = None
        self.last_query_diagnostics: Dict[str, Any] = self._empty_query_diagnostics()

    def _empty_query_diagnostics(self) -> Dict[str, Any]:
        return {
            "seller_api_forbidden": False,
            "seller_api_status_code": None,
            "seller_api_endpoint_domain": self.API_DOMAIN,
            "seller_query_transport": "python_http_cookie_api",
        }

    def set_cookies(self, cookie_string: str):
        """
        设置 cookies

        Args:
            cookie_string: 从浏览器复制的 cookie 字符串
                           格式: "name1=value1; name2=value2; ..."
        """
        for item in cookie_string.split(';'):
            item = item.strip()
            if '=' in item:
                name, value = item.split('=', 1)
                self.cookies[name.strip()] = value.strip()
        logger.info(f"Set {len(self.cookies)} cookies")

    def set_cookies_from_dict(self, cookies: Dict[str, str]):
        """从字典设置 cookies"""
        self.cookies = cookies
        logger.info(f"Set {len(cookies)} cookies from dict")

    async def _get_client(self) -> httpx.AsyncClient:
        """获取 HTTP 客户端"""
        if self._http_client is None:
            # 从 cookies 中提取 company_id
            company_id = self.cookies.get('sc_company_id', '')

            headers = {
                "Content-Type": "application/json",
                "Accept": "application/json, text/plain, */*",
                "Origin": "https://seller.ozon.ru",
                "Referer": "https://seller.ozon.ru/app/analytics/what-to-sell/all-queries",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36",
                "x-o3-app-name": "seller-ui",
                "x-o3-language": "zh-Hans",
                "x-o3-page-type": "analytics_seller",
            }
            if company_id:
                headers["x-o3-company-id"] = company_id

            self._http_client = httpx.AsyncClient(
                headers=headers,
                cookies=self.cookies,
                timeout=30.0,
                follow_redirects=True,
            )
        return self._http_client

    async def close(self):
        """关闭客户端"""
        if self._http_client:
            await self._http_client.aclose()
            self._http_client = None

    async def get_search_queries(
        self,
        text_filter: str = "",
        limit: int = 100,
        offset: int = 0,
        sort_by: str = "count",
        sort_dir: str = "desc",
        period: str = "days_7",
        use_cache: bool = True,
    ) -> List[SearchQueryData]:
        """
        获取搜索查询数据

        Args:
            text_filter: 搜索词筛选（空=全部）
            limit: 返回数量
            offset: 分页偏移
            sort_by: 排序字段 (count, ord, gmv, ca 等)
            sort_dir: 排序方向 (desc, asc)
            period: 时间周期 (days_7, days_30, days_90)
            use_cache: 是否使用缓存

        Returns:
            SearchQueryData 列表
        """
        # 检查缓存
        cache_key = f"{text_filter}_{limit}_{offset}_{sort_by}_{period}"
        self.last_query_diagnostics = self._empty_query_diagnostics()
        if use_cache:
            cached = self._load_cache(cache_key)
            if cached:
                logger.info(f"Using cached data for '{text_filter or 'all'}'")
                return cached

        # 调用 API
        client = await self._get_client()

        payload = {
            "text": text_filter,
            "limit": str(limit),
            "offset": str(offset),
            "sort_by": sort_by,
            "sort_dir": sort_dir,
            "period": period,
        }

        try:
            response = await client.post(self.API_URL, json=payload)
            self.last_query_diagnostics["seller_api_status_code"] = response.status_code
            response.raise_for_status()
            data = response.json()

            result = self._parse_response(data, period)

            # 保存缓存
            if result:
                self._save_cache(cache_key, result)

            logger.info(f"Got {len(result)} search queries (total={data.get('total', 'unknown')})")
            return result

        except httpx.HTTPStatusError as e:
            status_code = e.response.status_code if e.response is not None else None
            self.last_query_diagnostics["seller_api_status_code"] = status_code
            self.last_query_diagnostics["seller_api_forbidden"] = status_code == 403
            logger.error(f"API request failed: {e}")
            return []
        except httpx.HTTPError as e:
            logger.error(f"API request failed: {e}")
            return []
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse API response: {e}")
            return []

    async def get_all_queries(
        self,
        max_count: int = 1000,
        period: str = "days_7",
        progress_callback=None,
    ) -> List[SearchQueryData]:
        """
        批量获取所有搜索查询（自动分页）

        Args:
            max_count: 最大获取数量
            period: 时间周期
            progress_callback: 进度回调函数

        Returns:
            SearchQueryData 列表
        """
        all_queries = []
        offset = 0
        batch_size = 100

        while offset < max_count:
            batch = await self.get_search_queries(
                limit=batch_size,
                offset=offset,
                period=period,
                use_cache=True,
            )

            if not batch:
                break

            all_queries.extend(batch)
            offset += batch_size

            if progress_callback:
                progress_callback(len(all_queries), max_count)

            # 检查是否已获取完所有数据
            if len(batch) < batch_size:
                break

            # 避免请求过快
            await asyncio.sleep(0.5)

        logger.info(f"Total fetched: {len(all_queries)} queries")
        return all_queries[:max_count]

    async def search_by_keyword(
        self,
        keyword: str,
        limit: int = 50,
        period: str = "days_7",
    ) -> List[SearchQueryData]:
        """
        按关键词搜索相关查询

        Args:
            keyword: 搜索关键词
            limit: 返回数量
            period: 时间周期

        Returns:
            包含该关键词的搜索查询列表
        """
        return await self.get_search_queries(
            text_filter=keyword,
            limit=limit,
            period=period,
        )

    async def get_top_opportunity_queries(
        self,
        limit: int = 100,
        period: str = "days_7",
    ) -> List[SearchQueryData]:
        """
        获取高机会评分的搜索查询

        Args:
            limit: 返回数量
            period: 时间周期

        Returns:
            按机会评分排序的搜索查询列表
        """
        queries = await self.get_search_queries(
            limit=500,  # 获取更多数据以便筛选
            sort_by="count",
            period=period,
        )

        # 按机会评分排序
        sorted_queries = sorted(queries, key=lambda x: x.opportunity_score, reverse=True)
        return sorted_queries[:limit]

    async def get_low_competition_queries(
        self,
        max_sellers: int = 30,
        min_search_count: int = 5000,
        limit: int = 100,
        period: str = "days_7",
    ) -> List[SearchQueryData]:
        """
        获取低竞争高搜索量的关键词

        Args:
            max_sellers: 最大竞争者数量
            min_search_count: 最小搜索热度
            limit: 返回数量
            period: 时间周期

        Returns:
            低竞争关键词列表
        """
        queries = await self.get_search_queries(
            limit=500,
            period=period,
        )

        # 筛选低竞争 + 高搜索量
        filtered = [
            q for q in queries
            if q.seller_count <= max_sellers and q.search_count >= min_search_count
        ]

        # 按机会评分排序
        sorted_queries = sorted(filtered, key=lambda x: x.opportunity_score, reverse=True)
        return sorted_queries[:limit]

    def _parse_response(self, data: dict, period: str) -> List[SearchQueryData]:
        """解析 API 响应"""
        result = []

        for item in data.get("data", []):
            try:
                query_data = SearchQueryData(
                    query=item.get("query", ""),
                    search_count=item.get("count", 0),
                    add_to_cart=item.get("uniqQueriesWCa", 0),
                    add_to_cart_rate=item.get("ca", 0),
                    orders=item.get("ord", 0),
                    conversion_rate=item.get("searchUsersToOrdUsers", 0),
                    revenue_rub=item.get("gmv", 0),
                    avg_price_rub=item.get("avgCaRub", 0),
                    product_count=item.get("itemsViews", 0),
                    seller_count=item.get("uniqSellers", 0),
                    no_action_count=item.get("usersWithoutInterectionCount", 0),
                    no_action_rate=item.get("usersWithoutInterectionShare", 0),
                    soft_query_count=item.get("softQueryCount", 0),
                    zr_count=item.get("zrCount", 0),
                    avg_review_count=(
                        item.get("avg_review_count", 0)
                        or item.get("avgReviews", 0)
                        or item.get("avgReviewCount", 0)
                        or item.get("review_count", 0)
                        or item.get("reviewCount", 0)
                        or item.get("reviewsCount", 0)
                    ),
                    avg_rating=(
                        item.get("avg_rating", 0)
                        or item.get("avgRating", 0)
                        or item.get("rating", 0)
                    ),
                    trend_data=item.get("trendForYear", []),
                    period=period,
                )
                result.append(query_data)
            except Exception as e:
                logger.warning(f"Failed to parse query data: {e}")

        return result

    def _load_cache(self, cache_key: str) -> Optional[List[SearchQueryData]]:
        """加载缓存"""
        safe_key = "".join(c if c.isalnum() or c in '_-' else '_' for c in cache_key)
        cache_file = CACHE_DIR / f"{safe_key}.json"

        if cache_file.exists():
            try:
                with open(cache_file, 'r', encoding='utf-8') as f:
                    cached = json.load(f)

                # 检查是否过期
                cached_time = datetime.fromisoformat(cached.get("collected_at", "2000-01-01"))
                if datetime.now() - cached_time < timedelta(hours=self.CACHE_HOURS):
                    return [SearchQueryData(**item) for item in cached.get("queries", [])]
                else:
                    cache_file.unlink()  # 删除过期缓存
            except Exception as e:
                logger.debug(f"Cache load failed: {e}")

        return None

    def _save_cache(self, cache_key: str, queries: List[SearchQueryData]):
        """保存缓存"""
        safe_key = "".join(c if c.isalnum() or c in '_-' else '_' for c in cache_key)
        cache_file = CACHE_DIR / f"{safe_key}.json"

        try:
            cache_data = {
                "collected_at": datetime.now().isoformat(),
                "count": len(queries),
                "queries": [q.to_dict() for q in queries],
            }
            with open(cache_file, 'w', encoding='utf-8') as f:
                json.dump(cache_data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.warning(f"Cache save failed: {e}")

    async def export_to_json(
        self,
        queries: List[SearchQueryData],
        filename: str = None,
    ) -> str:
        """导出数据到 JSON 文件"""
        if filename is None:
            filename = f"ozon_queries_{datetime.now().strftime('%Y%m%d_%H%M')}.json"

        filepath = DATA_DIR / filename

        export_data = {
            "exported_at": datetime.now().isoformat(),
            "total_count": len(queries),
            "queries": [q.to_dict() for q in queries],
        }

        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, ensure_ascii=False, indent=2)

        logger.info(f"Exported {len(queries)} queries to {filepath}")
        return str(filepath)


# ============================================================
# 从浏览器获取 Cookies 的辅助函数
# ============================================================

async def get_cookies_from_browser_cdp(
    ws_url: str = "ws://localhost:9222/devtools/page/49B4C7FDB5041774902DF2D54C3F398C"
) -> Dict[str, str]:
    """
    通过 Chrome DevTools Protocol 从已登录的浏览器获取 cookies

    Args:
        ws_url: CDP WebSocket URL

    Returns:
        cookies 字典
    """
    import websockets

    cookies = {}

    try:
        async with websockets.connect(ws_url, max_size=10*1024*1024) as ws:
            msg_id = 0
            pending = {}

            def cmd(method, params=None):
                nonlocal msg_id
                msg_id += 1
                return {"id": msg_id, "method": method, "params": params or {}}

            # 启用 Network
            await ws.send(json.dumps(cmd("Network.enable")))

            # 获取所有 cookies
            await ws.send(json.dumps(cmd("Network.getAllCookies")))

            while True:
                resp = json.loads(await ws.recv())
                if resp.get("id") == msg_id:
                    for cookie in resp.get("result", {}).get("cookies", []):
                        if "ozon" in cookie.get("domain", ""):
                            cookies[cookie["name"]] = cookie["value"]
                    break

        logger.info(f"Got {len(cookies)} cookies from browser")
        return cookies

    except Exception as e:
        logger.error(f"Failed to get cookies from browser: {e}")
        return {}


async def fetch_keywords_via_cdp_runtime(
    limit: int = 100,
    ws_url: str = None,
    search_keyword: str = None,
) -> List["SearchQueryData"]:
    """
    通过 CDP Runtime.evaluate 直接从页面表格获取关键词数据

    这是首选方法，不需要 Node.js 依赖，直接用 Python websockets。

    Args:
        limit: 获取数量
        ws_url: CDP WebSocket URL (可选，自动检测)
        search_keyword: 搜索关键词 (可选，用于过滤相关关键词)

    Returns:
        SearchQueryData 列表
    """
    try:
        import websockets
    except ImportError:
        logger.error("websockets library not installed. Run: pip install websockets")
        return []

    # 自动获取 WebSocket URL
    if not ws_url:
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get("http://localhost:9222/json")
                pages = resp.json()

                # 找到 Ozon Seller 页面
                for page in pages:
                    if "seller.ozon.ru" in page.get("url", ""):
                        ws_url = page.get("webSocketDebuggerUrl")
                        break

                if not ws_url:
                    logger.error("No Ozon Seller page found in browser")
                    return []

        except Exception as e:
            logger.error(f"Failed to get CDP WebSocket URL: {e}")
            return []

    try:
        async with websockets.connect(ws_url) as ws:
            msg_id = 0

            def send(method, params=None):
                nonlocal msg_id
                msg_id += 1
                msg = {"id": msg_id, "method": method, "params": params or {}}
                asyncio.create_task(ws.send(json.dumps(msg)))
                return msg_id

            # 启用 Runtime
            send("Runtime.enable")
            await asyncio.sleep(0.3)

            # 如果有搜索关键词，先在搜索框输入并搜索
            if search_keyword:
                search_js = """
                (function() {
                    // 找搜索框并输入关键词
                    const searchInput = document.querySelector('input[type="text"][placeholder*="搜索"]') ||
                                        document.querySelector('input[type="text"]') ||
                                        document.querySelector('[data-testid="search-input"]');

                    if (searchInput) {
                        // 清空并输入关键词
                        searchInput.value = '';
                        searchInput.focus();
                        searchInput.value = arguments[0];

                        // 触发输入事件
                        searchInput.dispatchEvent(new Event('input', { bubbles: true }));
                        searchInput.dispatchEvent(new Event('change', { bubbles: true }));

                        // 模拟回车搜索
                        const enterEvent = new KeyboardEvent('keydown', {
                            key: 'Enter',
                            code: 'Enter',
                            keyCode: 13,
                            bubbles: true
                        });
                        searchInput.dispatchEvent(enterEvent);

                        return true;
                    }
                    return false;
                })('%s')
                """ % search_keyword.replace("'", "\\'")

                search_id = send("Runtime.evaluate", {"expression": search_js, "returnByValue": True})

                # 等待搜索结果加载
                await asyncio.sleep(2.0)

            # JavaScript 提取表格数据
            js_code = """
            (function() {
                // 找有最多行数的表格
                let targetTable = null;
                let maxRows = 0;
                document.querySelectorAll('table').forEach(t => {
                    const rows = t.querySelectorAll('tr').length;
                    if (rows > maxRows) {
                        maxRows = rows;
                        targetTable = t;
                    }
                });

                if (!targetTable) return [];

                const rows = targetTable.querySelectorAll('tr');
                const data = [];

                // 解析数字（处理空格和分隔符）
                const parseNum = (s) => {
                    if (s === '—' || !s) return 0;
                    const cleaned = s.replace(/[₽%\\s]/g, '').replace(',', '.');
                    const num = parseFloat(cleaned);
                    return isNaN(num) ? 0 : num;
                };

                rows.forEach((row) => {
                    const cells = Array.from(row.querySelectorAll('td'));
                    if (cells.length >= 12) {
                        const texts = cells.map(c => c.textContent.trim());

                        const query = texts[0];
                        if (!query || query.length < 2) return;

                        data.push({
                            query: query,
                            search_count: parseNum(texts[1]),
                            orders: parseNum(texts[4]),
                            conversion_rate: parseNum(texts[5]),
                            add_to_cart: parseNum(texts[6]),
                            add_to_cart_rate: parseNum(texts[7]),
                            revenue_rub: parseNum(texts[8]),
                            avg_price_rub: parseNum(texts[9]),
                            seller_count: parseNum(texts[10]),  // 竞争者数量
                            uniq_sellers: parseNum(texts[11]),  // 卖家数量
                        });
                    }
                });

                return data;
            })()
            """

            eval_id = send("Runtime.evaluate", {"expression": js_code, "returnByValue": True})

            # 接收响应
            while True:
                msg = json.loads(await ws.recv())
                if msg.get("id") == eval_id:
                    result = msg.get("result", {})
                    raw_data = result.get("result", {}).get("value", [])
                    break

            if not raw_data:
                logger.warning("No data extracted from page table")
                return []

            # 转换为 SearchQueryData
            results = []
            for item in raw_data[:limit]:
                # 计算机会评分
                score = 0
                search_count = item.get("search_count", 0)
                conversion_rate = item.get("conversion_rate", 0)
                seller_count = item.get("seller_count", 0)

                if search_count >= 100000: score += 20
                elif search_count >= 50000: score += 15
                elif search_count >= 10000: score += 10
                else: score += 5

                score += min(conversion_rate * 5, 30)

                if seller_count <= 10: score += 30
                elif seller_count <= 30: score += 20
                elif seller_count <= 60: score += 10
                elif seller_count <= 120: score += 5

                opportunity_score = max(0, min(100, score))

                query_data = SearchQueryData(
                    query=item.get("query", ""),
                    search_count=int(search_count),
                    orders=int(item.get("orders", 0)),
                    revenue_rub=int(item.get("revenue_rub", 0)),
                    seller_count=int(seller_count),
                    conversion_rate=float(conversion_rate),
                    avg_price_rub=int(item.get("avg_price_rub", 0)),
                    avg_review_count=float(item.get("avg_review_count", 0) or item.get("avgReviews", 0) or 0),
                    avg_rating=float(item.get("avg_rating", 0) or item.get("avgRating", 0) or item.get("rating", 0) or 0),
                    add_to_cart=int(item.get("add_to_cart", 0)),
                    add_to_cart_rate=float(item.get("add_to_cart_rate", 0)),
                    no_action_count=0,
                    no_action_rate=0,
                    product_count=0,
                    source="ozon_cdp_runtime",
                )
                results.append(query_data)

            logger.info(f"Fetched {len(results)} keywords via CDP Runtime")
            return results

    except Exception as e:
        logger.error(f"Failed to fetch keywords via CDP Runtime: {e}")
        return []


async def fetch_keywords_via_nodejs(
    limit: int = 100,
    output_file: str = None
) -> List["SearchQueryData"]:
    """
    通过 Node.js 脚本获取 Ozon 关键词数据

    这是最可靠的方式，因为 Node.js 的 websockets 库对 CDP 支持更好。

    Args:
        limit: 获取数量
        output_file: 输出文件路径（可选）

    Returns:
        SearchQueryData 列表
    """
    import subprocess
    import asyncio

    # Node.js 脚本路径
    script_path = PROJECT_ROOT / "fetch_ozon_keywords.js"

    if not script_path.exists():
        logger.error(f"Node.js script not found: {script_path}")
        return []

    try:
        # 运行 Node.js 脚本
        process = await asyncio.create_subprocess_exec(
            "node", str(script_path),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(PROJECT_ROOT)
        )

        stdout, stderr = await process.communicate()

        if process.returncode != 0:
            logger.error(f"Node.js script failed: {stderr.decode()}")
            return []

        # 读取输出文件
        if output_file is None:
            output_file = str(PROJECT_ROOT / "data" / "ozon_keywords" / "keywords_latest.json")

        if not Path(output_file).exists():
            logger.error(f"Output file not found: {output_file}")
            return []

        with open(output_file, 'r', encoding='utf-8') as f:
            data = json.load(f)

        # 解析数据
        results = []
        for item in data.get("queries", [])[:limit]:
            try:
                query_data = SearchQueryData(
                    query=item.get("query", ""),
                    search_count=item.get("search_count", 0),
                    orders=item.get("orders", 0),
                    revenue_rub=item.get("revenue_rub", 0),
                    seller_count=item.get("seller_count", 0),
                    conversion_rate=item.get("conversion_rate", 0),
                    avg_price_rub=item.get("avg_price_rub", 0),
                    avg_review_count=item.get("avg_review_count", 0) or item.get("avgReviews", 0) or 0,
                    avg_rating=item.get("avg_rating", 0) or item.get("avgRating", 0) or item.get("rating", 0) or 0,
                    add_to_cart_rate=item.get("add_to_cart_rate", 0),
                    no_action_rate=item.get("no_action_rate", 0),
                    source="ozon_cdp",
                )
                results.append(query_data)
            except Exception as e:
                logger.warning(f"Failed to parse query: {e}")

        logger.info(f"Fetched {len(results)} keywords via Node.js")
        return results

    except Exception as e:
        logger.error(f"Failed to fetch keywords: {e}")
        return []


async def get_search_queries_via_cdp(
    ws_url: str = "ws://localhost:9222/devtools/page/49B4C7FDB5041774902DF2D54C3F398C",
    text_filter: str = "",
    limit: int = 100,
    sort_by: str = "count",
    period: str = "days_7",
) -> List["SearchQueryData"]:
    """
    获取 Ozon 关键词数据（推荐使用 fetch_keywords_via_nodejs）

    这个方法通过刷新 Ozon Seller 页面并拦截网络请求来获取数据。

    Args:
        ws_url: CDP WebSocket URL
        text_filter: 搜索词筛选
        limit: 返回数量
        sort_by: 排序字段
        period: 时间周期

    Returns:
        SearchQueryData 列表
    """
    # 推荐使用 Node.js 方式
    return await fetch_keywords_via_nodejs(limit=limit)


# ============================================================
# 快速测试
# ============================================================

async def test_ozon_search_query():
    """测试 Ozon 搜索查询 API"""
    print("=" * 60)
    print("Ozon 搜索查询 API 测试")
    print("=" * 60)

    client = OzonSearchQueryClient()

    try:
        # 从浏览器获取 cookies
        print("\n[1] 从浏览器获取 cookies...")
        cookies = await get_cookies_from_browser_cdp()

        if not cookies:
            print("  ❌ 无法获取 cookies，请确保浏览器已登录 Ozon Seller")
            return

        client.set_cookies_from_dict(cookies)

        # 获取搜索查询数据
        print("\n[2] 获取搜索查询数据...")
        queries = await client.get_search_queries(limit=20)

        if not queries:
            print("  ❌ 未获取到数据")
            return

        print(f"  ✅ 获取到 {len(queries)} 条数据")

        # 显示 Top 10
        print("\n[3] Top 10 搜索查询:")
        print(f"{'#':<3} {'搜索词':<35} {'搜索量':>10} {'转化率':>8} {'竞争者':>6} {'机会分':>6}")
        print("-" * 75)

        for i, q in enumerate(queries[:10], 1):
            print(f"{i:<3} {q.query[:33]:<35} {q.search_count:>10,} {q.conversion_rate:>7.1f}% {q.seller_count:>6} {q.opportunity_score:>6.1f}")

        # 获取低竞争关键词
        print("\n[4] 低竞争高机会关键词:")
        low_comp = await client.get_low_competition_queries(max_sellers=30, min_search_count=10000, limit=10)

        for i, q in enumerate(low_comp, 1):
            print(f"  {i}. {q.query}")
            print(f"     搜索: {q.search_count:,} | 转化: {q.conversion_rate}% | 竞争: {q.seller_count} | 评分: {q.opportunity_score}")

        # 导出数据
        print("\n[5] 导出数据...")
        filepath = await client.export_to_json(queries)
        print(f"  ✅ 已导出到: {filepath}")

    finally:
        await client.close()

    print("\n" + "=" * 60)
    print("测试完成!")
    print("=" * 60)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(test_ozon_search_query())
