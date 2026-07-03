# -*- coding: utf-8 -*-
"""
Ozon Seller API Client
=======================
整合 Ozon Seller 后台所有可用 API

官方 API 文档: https://docs.ozon.ru/api/seller/
内部 API (通过 CDP): seller.ozon.ru/api/...

功能模块:
1. 商品管理 - 商品列表、详情、创建、更新
2. 订单管理 - FBS/FBO 配送、物流追踪
3. 财务报表 - 销售数据、交易流水
4. 市场分析 - 搜索查询、品类分组、竞品分析
5. 库存管理 - 仓库库存、价格更新
"""
import asyncio
import httpx
import logging
import json
import websockets
import shutil
import os
import base64
import tempfile
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field

from app.config import settings

logger = logging.getLogger("ozon.api")

CDP_URL = "http://localhost:9222"

# Global shared client instance for connection pooling
_shared_client: httpx.AsyncClient | None = None


def _get_ozon_api_proxy() -> str:
    return (
        settings.ozon_api_proxy.strip()
        or os.environ.get("HTTPS_PROXY", "").strip()
        or os.environ.get("HTTP_PROXY", "").strip()
    )


def _build_httpx_client_kwargs(timeout: httpx.Timeout) -> dict:
    kwargs: dict[str, Any] = {
        "timeout": timeout,
        "limits": httpx.Limits(max_keepalive_connections=10, max_connections=20),
    }
    proxy = settings.ozon_api_proxy.strip()
    if proxy:
        kwargs["proxy"] = proxy
        kwargs["trust_env"] = False
    else:
        kwargs["trust_env"] = True

    ca_bundle = settings.ozon_api_ca_bundle.strip()
    if ca_bundle:
        kwargs["verify"] = ca_bundle
    return kwargs


def _get_shared_client() -> httpx.AsyncClient:
    """Get or create the shared httpx AsyncClient instance."""
    global _shared_client
    if _shared_client is None or getattr(_shared_client, "is_closed", True):
        timeout = httpx.Timeout(30.0, connect=10.0)
        try:
            _shared_client = httpx.AsyncClient(**_build_httpx_client_kwargs(timeout))
        except TypeError:
            _shared_client = httpx.AsyncClient(timeout=timeout)
    return _shared_client


async def _curl_post_json(url: str, payload: dict, headers: dict, timeout: float) -> tuple[int, str]:
    curl_path = shutil.which("curl.exe") or shutil.which("curl")
    if not curl_path:
        raise RuntimeError("curl executable not found for Ozon API curl transport")

    proxy = _get_ozon_api_proxy()
    ca_bundle = settings.ozon_api_ca_bundle.strip()
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    config_path = None
    body_path = None
    try:
        with tempfile.NamedTemporaryFile("wb", delete=False, suffix=".json") as body_file:
            body_file.write(body)
            body_path = body_file.name

        config_lines = [
            "silent",
            "show-error",
            f'connect-timeout = "{min(10.0, timeout)}"',
            f'max-time = "{timeout}"',
            'request = "POST"',
            f'header = "Client-Id: {headers["Client-Id"]}"',
            f'header = "Api-Key: {headers["Api-Key"]}"',
            'header = "Content-Type: application/json"',
            f'data-binary = "@{Path(body_path).as_posix()}"',
            'write-out = "\\n__HTTP_STATUS__:%{http_code}"',
            f'url = "{url}"',
        ]
        if proxy:
            config_lines.append(f'proxy = "{proxy}"')
        if ca_bundle:
            config_lines.append(f'cacert = "{ca_bundle}"')

        with tempfile.NamedTemporaryFile("w", delete=False, encoding="utf-8", suffix=".curl") as config_file:
            config_file.write("\n".join(config_lines))
            config_path = config_file.name

        process = await asyncio.create_subprocess_exec(
            curl_path,
            "--config",
            config_path,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await process.communicate()
        output = stdout.decode("utf-8", errors="replace")
        marker = "\n__HTTP_STATUS__:"
        if process.returncode != 0:
            error = stderr.decode("utf-8", errors="replace").strip()
            raise httpx.NetworkError(error or f"curl exited with code {process.returncode}")
        if marker not in output:
            raise httpx.NetworkError("curl response did not include HTTP status marker")
        response_body, status_text = output.rsplit(marker, 1)
        return int(status_text.strip()), response_body
    finally:
        for path in (config_path, body_path):
            if path:
                try:
                    os.unlink(path)
                except OSError:
                    logger.warning("Failed to remove temporary curl file: %s", path)


async def _powershell_post_json(url: str, payload: dict, headers: dict, timeout: float) -> tuple[int, str]:
    powershell_path = shutil.which("powershell.exe") or shutil.which("powershell")
    if not powershell_path:
        raise RuntimeError("powershell executable not found for Ozon API powershell transport")

    script = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$body = [Console]::In.ReadToEnd()
$requestHeaders = @{
    'Client-Id' = $env:OZON_PS_CLIENT_ID
    'Api-Key' = $env:OZON_PS_API_KEY
}
$requestArgs = @{
    Method = 'Post'
    Uri = $env:OZON_PS_URL
    Headers = $requestHeaders
    ContentType = 'application/json; charset=utf-8'
    Body = $body
    TimeoutSec = ([int]$env:OZON_PS_TIMEOUT)
    UseBasicParsing = $true
}
if ($env:OZON_PS_PROXY) {
    $requestArgs.Proxy = $env:OZON_PS_PROXY
}
try {
    $response = Invoke-WebRequest @requestArgs
    $statusCode = [int]$response.StatusCode
    $stream = $response.RawContentStream
    if ($stream.CanSeek) {
        $stream.Position = 0
    }
    $reader = [System.IO.StreamReader]::new($stream, [System.Text.Encoding]::UTF8)
    $content = $reader.ReadToEnd()
} catch {
    $webResponse = $_.Exception.Response
    if ($webResponse -and $webResponse.StatusCode) {
        $statusCode = [int]$webResponse.StatusCode
        try {
            $stream = $webResponse.GetResponseStream()
            $reader = [System.IO.StreamReader]::new($stream, [System.Text.Encoding]::UTF8)
            $content = $reader.ReadToEnd()
        } catch {
            $content = ''
        }
    } else {
        [Console]::Error.WriteLine($_.Exception.Message)
        exit 1
    }
}
[Console]::Out.Write($content)
[Console]::Out.Write("`n__HTTP_STATUS__:$statusCode")
"""
    encoded_script = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    env = os.environ.copy()
    env.update({
        "OZON_PS_URL": url,
        "OZON_PS_CLIENT_ID": headers["Client-Id"],
        "OZON_PS_API_KEY": headers["Api-Key"],
        "OZON_PS_TIMEOUT": str(max(1, int(timeout))),
        "OZON_PS_PROXY": _get_ozon_api_proxy(),
    })

    process = await asyncio.create_subprocess_exec(
        powershell_path,
        "-NoProfile",
        "-NonInteractive",
        "-EncodedCommand",
        encoded_script,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
    )
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    stdout, stderr = await process.communicate(body)
    output = stdout.decode("utf-8", errors="replace")
    marker = "\n__HTTP_STATUS__:"
    if process.returncode != 0:
        error = stderr.decode("utf-8", errors="replace").strip()
        raise httpx.NetworkError(error or f"powershell exited with code {process.returncode}")
    if marker not in output:
        raise httpx.NetworkError("powershell response did not include HTTP status marker")
    response_body, status_text = output.rsplit(marker, 1)
    return int(status_text.strip()), response_body


async def close_shared_client() -> None:
    """Close the shared client. Call during app shutdown."""
    global _shared_client
    if _shared_client is not None:
        await _shared_client.aclose()
        _shared_client = None


@dataclass
class OzonKeywordData:
    """Ozon 搜索关键词数据"""
    query: str                          # 搜索词
    search_count: int                   # 搜索量
    orders: int                         # 订单数
    revenue_rub: int                    # 销售额(卢布)
    avg_price_rub: int                  # 平均客单价
    seller_count: int                   # 竞争者数量
    conversion_rate: float              # 转化率 (%)
    add_to_cart_rate: float             # 加购率 (%)
    no_action_rate: float               # 无操作率 (%)
    product_views: int                  # 商品展示数
    avg_review_count: float = 0         # 平均评价量
    avg_rating: float = 0               # 平均评分
    period: str = "days_7"

    @property
    def opportunity_score(self) -> float:
        """机会评分 (0-100)"""
        score = 0.0
        # 搜索量得分
        if self.search_count >= 100_000: score += 20
        elif self.search_count >= 50_000: score += 15
        elif self.search_count >= 10_000: score += 10
        elif self.search_count >= 5_000: score += 5
        else: score += 2
        # 转化率得分
        score += min(self.conversion_rate * 5, 30)
        # 竞争度得分(低竞争高分)
        if self.seller_count <= 10: score += 30
        elif self.seller_count <= 30: score += 20
        elif self.seller_count <= 60: score += 10
        elif self.seller_count <= 120: score += 5
        # 无操作率扣分
        score -= min(self.no_action_rate / 3, 10)
        # 客单价得分
        if 500 <= self.avg_price_rub <= 3000: score += 10
        elif 3000 < self.avg_price_rub <= 5000: score += 5
        return round(max(0, min(100, score)), 1)


class OzonAPIClient:
    """
    Ozon Seller API Client (v3)

    正确端点(来自官方文档):
    - POST /v3/product/list           # 商品列表
    - POST /v3/product/import         # 创建商品
    - POST /v3/posting/fbs/get        # FBS配送详情(含物流)
    - POST /v4/posting/fbs/list        # FBS配送列表
    - POST /v1/product/import/prices   # 更新价格
    - POST /v1/product/import/stocks    # 更新库存

    认证: Client-Id + Api-Key (Header方式)
    """

    def __init__(self):
        self.client_id = settings.ozon_client_id
        self.api_key = settings.ozon_api_key
        self.base_url = settings.ozon_api_base
        self.headers = {
            "Client-Id": self.client_id,
            "Api-Key": self.api_key,
            "Content-Type": "application/json",
        }

    def is_configured(self) -> bool:
        return bool(self.client_id and self.api_key)

    async def _post(self, endpoint: str, payload: dict, retries: int = 2, timeout: float = 30.0) -> dict:
        if not self.is_configured():
            return {"error": "Ozon API not configured"}

        # Handle leading/trailing slashes to avoid double slashes in URL
        url = f"{self.base_url.rstrip('/')}/{endpoint.lstrip('/')}"

        # Distinguish retryable vs non-retryable errors
        for attempt in range(retries):
            try:
                transport = settings.ozon_api_transport.strip().lower()
                if transport == "curl":
                    status_code, response_text = await _curl_post_json(url, payload, self.headers, timeout)
                    resp = None
                elif transport == "powershell":
                    status_code, response_text = await _powershell_post_json(url, payload, self.headers, timeout)
                    resp = None
                else:
                    client = _get_shared_client()
                    try:
                        resp = await client.post(url, json=payload, headers=self.headers, timeout=timeout)
                    except TypeError:
                        resp = await client.post(url, json=payload, headers=self.headers)
                    status_code = resp.status_code
                    response_text = resp.text
                try:
                    data = json.loads(response_text)
                except json.JSONDecodeError as exc:
                    body_preview = response_text[:500].replace("\n", " ").replace("\r", " ")
                    logger.warning(
                        "Ozon API non-JSON response %s from %s: %s",
                        status_code,
                        endpoint,
                        body_preview,
                    )
                    # Retry on 5xx with non-JSON response (gateway timeout, etc.)
                    if 500 <= status_code < 600 and attempt < retries - 1:
                        logger.info("Retrying non-JSON 5xx response from %s (attempt %d)", endpoint, attempt + 1)
                        await asyncio.sleep(1.0 * (attempt + 1))
                        continue
                    return {
                        "error": "Ozon API returned a non-JSON response",
                        "status_code": status_code,
                        "endpoint": endpoint,
                        "parse_error": str(exc),
                        "body_preview": body_preview,
                    }
                if status_code == 200:
                    return data
                elif status_code == 401:
                    # Auth error - never retry
                    return {"error": "Auth failed. Check Client ID and API Key"}
                elif status_code == 422:
                    # Validation error - never retry
                    return {"error": "Validation failed", "details": data}
                elif 500 <= status_code < 600:
                    # Server error - retry
                    logger.warning("Ozon API 5xx error %s from %s (attempt %d): %s", status_code, endpoint, attempt + 1, data)
                    if attempt < retries - 1:
                        await asyncio.sleep(1.0 * (attempt + 1))
                        continue
                    return data
                else:
                    logger.warning(f"Ozon API error {status_code}: {data}")
                    return data
            except httpx.TimeoutException as e:
                logger.warning("Request timeout (attempt %d/%d) for %s: %s", attempt + 1, retries, endpoint, e)
                if attempt < retries - 1:
                    await asyncio.sleep(1.0 * (attempt + 1))
                    continue
                return {"error": "Request timeout", "endpoint": endpoint}
            except httpx.NetworkError as e:
                logger.warning("Network error (attempt %d/%d) for %s: %s", attempt + 1, retries, endpoint, e)
                if attempt < retries - 1:
                    await asyncio.sleep(1.0 * (attempt + 1))
                    continue
                return {"error": "Network error", "endpoint": endpoint, "details": str(e)}
            except Exception as e:
                logger.warning(f"Request failed (attempt {attempt+1}/{retries}): {e}")
                if attempt < retries - 1:
                    await asyncio.sleep(1)
                    continue
        return {"error": "Multiple request failures"}

    async def get_products(
        self,
        limit: int = 100,
        last_id: str = "",
        visibility: str = "ALL",
        offer_ids: list[str] = None,
        product_ids: list[int] = None,
    ) -> dict:
        """
        商品列表 v3/product/list

        filter.offer_id / product_id 可以精确查询特定SKU/商品
        last_id 用于分页（上一页返回的last_id）
        visibility: ALL / VISIBLE / INACTIVE / ARCHIVED / ALL_WITHOUT_ARCHIVED
        """
        payload = {
            "limit": limit,
            "last_id": last_id,
            "filter": {
                "visibility": visibility,
            },
        }
        if offer_ids:
            payload["filter"]["offer_id"] = offer_ids
        if product_ids:
            payload["filter"]["product_id"] = product_ids
        return await self._post("v3/product/list", payload)

    async def get_product_info(self, product_id: int) -> dict:
        """商品详情 v3/product/info"""
        return await self._post("v3/product/info", {"product_id": product_id})

    async def get_fbs_posting(self, posting_number: str) -> dict:
        """
        FBS配送详情 v3/posting/fbs/get
        包含物流轨迹信息!
        """
        payload = {"posting_number": posting_number}
        return await self._post("v3/posting/fbs/get", payload)

    async def get_fbs_postings(
        self,
        limit: int = 100,
        offset: int = 0,
        since: str = None,
        status: list[str] = None,
    ) -> dict:
        """
        FBS配送列表 v4/posting/fbs/list
        获取订单列表
        """
        payload = {
            "limit": limit,
            "offset": offset,
            "filter": {
                "since": since or self._days_ago(7),
                "status": status or ["delivering", "delivered", "cancelled"],
            },
            "sort": {"key": "created_at", "order": "desc"},
        }
        return await self._post("v4/posting/fbs/list", payload)

    async def get_fbo_postings(
        self,
        limit: int = 100,
        offset: int = 0,
        since: str = None,
    ) -> dict:
        """FBO配送列表 v3/posting/fbo/list"""
        payload = {
            "limit": limit,
            "offset": offset,
            "filter": {
                "since": since or self._days_ago(30),
            },
        }
        return await self._post("v3/posting/fbo/list", payload)

    async def update_prices(self, prices: list[dict]) -> dict:
        """批量更新价格 v1/product/import/prices"""
        items = [
            {"sku": p["sku"], "price": {"value": p["price"], "currency": "RUB"}}
            for p in prices
        ]
        return await self._post("v1/product/import/prices", {"items": items})

    async def update_stocks(self, stocks: list[dict]) -> dict:
        """批量更新库存 v1/product/import/stocks"""
        items = [{"sku": s["sku"], "stock": s["stock"]} for s in stocks]
        return await self._post("v1/product/import/stocks", {"items": items})

    async def update_stocks_v2(self, stocks: list[dict]) -> dict:
        """Update product stocks via v2/products/stocks."""
        items = [
            {
                "offer_id": s["offer_id"],
                "product_id": s["product_id"],
                "stock": s["stock"],
                "warehouse_id": s["warehouse_id"],
            }
            for s in stocks
        ]
        return await self._post("v2/products/stocks", {"stocks": items})

    async def get_delivery_transactions(self, since: str = None, limit: int = 100) -> dict:
        """配送交易流水 v1/delivery/transactions"""
        payload = {
            "limit": limit,
            "filter": {
                "since": since or self._days_ago(7),
                "transaction_type": ["delivery", "storage", "return"],
            },
        }
        return await self._post("v1/delivery/transactions", payload)

    async def get_warehouse_stocks(self, warehouse_id: int = 0, limit: int = 1000) -> dict:
        """仓库库存 v4/product/info/stocks"""
        payload = {"limit": limit, "warehouse_id": warehouse_id}
        return await self._post("v4/product/info/stocks", payload)

    async def get_seller_info(self) -> dict:
        """卖家信息 v1/seller/info"""
        return await self._post("v1/seller/info", {})

    # ─── 商品创建与分类 ──────────────────────────────────────────

    async def create_product(self, items: list[dict]) -> dict:
        """
        创建商品 v3/product/import
        用于将商品上架到Ozon

        Args:
            items: 商品列表，每个item包含:
                - offer_id: SKU编码（唯一标识）
                - product_id: Ozon商品ID（更新时使用）
                - title: 商品标题
                - description: 商品描述
                - category_id: 分类ID
                - weight: 重量（克）
                - dimensions: 尺寸 {length, width, height}
                - price: 价格 {value, currency}
                - old_price: 原价（可选）
                - stock: 库存数量
                - images: 图片URL列表

        Returns:
            {"result": {"items": [...]}, "errors": [...]}
        """
        payload = {"items": items}
        return await self._post("v3/product/import", payload)

    async def get_product_import_status(self, task_id: int) -> dict:
        """查询商品导入任务状态 v1/product/import/info"""
        return await self._post("v1/product/import/info", {"task_id": task_id})

    async def get_product_info_limit(self) -> dict:
        """Check product upload/update quota via v4/product/info/limit."""
        return await self._post("v4/product/info/limit", {})

    async def get_category_tree(self) -> dict:
        """获取 description category/type tree used by v3/product/import."""
        return await self._post("v1/description-category/tree", {"language": "DEFAULT"})

    async def get_category_attributes(
        self,
        description_category_id: int,
        type_id: int,
        language: str = "RU",
    ) -> dict:
        """
        获取类目属性 v3/category/attribute

        Args:
            description_category_id: Ozon description category ID
            type_id: Ozon product type ID
            language: 语言 RU / EN / CN
        """
        payload = {
            "description_category_id": description_category_id,
            "type_id": type_id,
            "language": language,
        }
        return await self._post("v1/description-category/attribute", payload)

    async def get_category_attribute_values(
        self,
        description_category_id: int,
        type_id: int,
        attribute_id: int,
        language: str = "RU",
        last_value_id: int = 0,
        limit: int = 5000,
    ) -> dict:
        """
        获取类目属性字典值 v2/category/attribute/values

        Args:
            description_category_id: Ozon description category ID
            type_id: Ozon product type ID
            attribute_id: Ozon attribute ID
            language: 语言 RU / EN / CN
            last_value_id: 字典分页游标
            limit: 每页数量
        """
        payload = {
            "description_category_id": description_category_id,
            "type_id": type_id,
            "attribute_id": attribute_id,
            "language": language,
            "last_value_id": last_value_id,
            "limit": limit,
        }
        return await self._post("v1/description-category/attribute/values", payload)

    async def get_product_image_info(self, product_id: int) -> dict:
        """Get product picture info via v1/product/pictures/info."""
        return await self._post("v1/product/pictures/info", {"product_id": product_id})

    async def get_product_image_list(self, product_id: int) -> dict:
        """Backward-compatible alias for the current picture info endpoint."""
        return await self.get_product_image_info(product_id)

    async def update_product_images(self, product_id: int, images: list[str]) -> dict:
        """
        Upload or replace product pictures via v1/product/pictures/import.

        The images array is the final display order; the first image becomes
        the main image. The endpoint expects the full picture list to retain.
        """
        return await self._post(
            "v1/product/pictures/import",
            {
                "product_id": product_id,
                "images": images,
            },
        )

    async def deprecated_update_product_images_set(self, items: list[dict]) -> dict:
        """Deprecated legacy v1/product/pictures/set wrapper; do not use for Product 38."""
        return await self._post("v1/product/pictures/set", {"items": items})

    async def get_product_info_list(self, product_ids: list[int]) -> dict:
        """批量获取商品详情 v3/product/info/list"""
        return await self._post("v3/product/info/list", {"product_id": product_ids})

    async def search_competitors(self, keywords: str = "", category_id: int = None, limit: int = 100) -> dict:
        """
        获取同类商品竞争数据

        使用真实数据源（优先级）：
        1. OzonScraper - 从搜索页抓取真实竞品数据
        2. 自己店铺数据 - 作为市场参考（仅当无法爬取时降级）

        Args:
            keywords: 搜索关键词（中文或俄语）
            category_id: 分类ID（可选）
            limit: 查询数量

        Returns:
            {
                "competitor_count": int,
                "avg_price_rub": float,
                "price_range": {"min": float, "max": float},
                "saturation_level": "low"|"medium"|"high"|"saturated"
            }
        """
        import asyncio

        result = {
            "competitor_count": 0,
            "avg_price_rub": 0,
            "price_range": {"min": 0, "max": 0},
            "saturation_level": "unknown",
            "source": "unknown",
        }

        def scrape_sync():
            """同步爬取函数"""
            scraper_result = {
                "competitor_count": 0,
                "avg_price_rub": 0,
                "price_range": {"min": 0, "max": 0},
                "prices": [],
            }

            try:
                from scraper.ozon_scraper import OzonScraper

                scraper = OzonScraper()
                if scraper.init_browser():
                    try:
                        # 获取搜索结果
                        products = scraper.get_search_products(keywords, max_pages=1)
                        scraper_result["competitor_count"] = len(products)

                        # 获取价格数据
                        prices = []
                        for p in products[:20]:
                            detail = scraper.get_product_detail(p["href"])
                            if detail and detail.get("current_price", 0) > 0:
                                price = detail.get("current_price", 0)
                                if 10 < price < 100000:
                                    prices.append(price)

                        scraper_result["prices"] = prices

                    finally:
                        scraper.close_browser()

            except Exception as e:
                logger.warning(f"[Ozon] 爬虫失败: {e}")

            return scraper_result

        try:
            # 方案1: 使用OzonScraper获取真实市场数据（在独立线程中运行）
            loop = asyncio.get_event_loop()
            scraper_result = await loop.run_in_executor(None, scrape_sync)

            if scraper_result["competitor_count"] > 0:
                result["competitor_count"] = scraper_result["competitor_count"]
                result["source"] = "scraper"

                if scraper_result["prices"]:
                    prices = scraper_result["prices"]
                    result["avg_price_rub"] = sum(prices) / len(prices)
                    result["price_range"] = {"min": min(prices), "max": max(prices)}

        except Exception as e:
            logger.warning(f"[Ozon] 爬虫执行失败: {e}")

        # 方案2: 降级为店铺数据
        if result["competitor_count"] == 0 or not result["price_range"]["min"]:
            try:
                products = await self.get_products(limit=limit, visibility="VISIBLE")
                if products and "result" in products:
                    items = products.get("result", {}).get("items", [])
                    if items:
                        result["competitor_count"] = len(items)
                        result["source"] = "seller_api"

                        product_ids = [item.get("product_id") for item in items[:20] if item.get("product_id")]
                        if product_ids:
                            details = await self.get_product_info_list(product_ids)
                            if details and "result" in details:
                                prices = []
                                for item in details.get("result", {}).get("items", []):
                                    price = item.get("price", 0)
                                    if price:
                                        prices.append(price)
                                if prices:
                                    result["avg_price_rub"] = sum(prices) / len(prices)
                                    result["price_range"] = {"min": min(prices), "max": max(prices)}

            except Exception as e:
                logger.warning(f"[Ozon] 店铺数据获取失败: {e}")
                # 默认假设高竞争（中国电商白热化）
                result["competitor_count"] = 500
                result["source"] = "estimate"

        # 判断饱和度（基于真实市场数据）
        count = result["competitor_count"]
        if count >= 1000:
            result["saturation_level"] = "saturated"
        elif count >= 500:
            result["saturation_level"] = "high"
        elif count >= 200:
            result["saturation_level"] = "medium"
        else:
            result["saturation_level"] = "low"

        logger.info(f"[Ozon] 竞争数据: {count}个竞品, 饱和度={result['saturation_level']}, 来源={result['source']}")
        return result

    # ─── 库存与配送 ──────────────────────────────────────────────

    async def update_products_stocks(self, items: list[dict]) -> dict:
        """
        批量更新库存 v2/products/stocks/import

        Args:
            items: [{"sku": "XXX", "stock": 100, "warehouse_id": 0}]
        """
        return await self._post("v2/products/stocks/import", {"items": items})

    async def get_posting_list(
        self,
        limit: int = 100,
        offset: int = 0,
    ) -> dict:
        """获取配送列表 v3/posting/fbs/list"""
        payload = {
            "limit": limit,
            "offset": offset,
            "filter": {
                "since": self._days_ago(30),
            },
        }
        return await self._post("v3/posting/fbs/list", payload)

    async def get_posting_details(self, posting_number: str) -> dict:
        """获取配送详情 v1/posting/fbs/get"""
        return await self._post("v1/posting/fbs/get", {"posting_number": posting_number})

    @staticmethod
    def _days_ago(days: int) -> str:
        dt = datetime.now() - timedelta(days=days)
        return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


# ─────────────────────────────────────────────────────────────────
# Ozon Seller 内部 API (通过 CDP 调用)
# 这些 API 需要登录 Ozon Seller 后台
# ─────────────────────────────────────────────────────────────────

class OzonSellerInternalAPI:
    """
    Ozon Seller 内部 API 客户端

    通过 CDP 操作本地浏览器调用 Ozon Seller 后台的内部 API。
    这些 API 提供了官方 API 没有的市场分析数据。

    主要功能:
    1. 搜索查询数据 - 全平台关键词搜索量、转化率、竞争者数
    2. 品类分组 - 按品类筛选关键词
    3. 商品搜索 - 获取竞品详细数据
    4. 财务数据 - 销售报表
    """

    def __init__(self):
        self.cdp_url = CDP_URL
        self._ws = None
        self._msg_id = 0

    async def _connect(self) -> bool:
        """连接到已登录的 Ozon Seller Chrome CDP 页面。"""
        if self._ws:
            return True

        try:
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.get(f"{self.cdp_url}/json")
                resp.raise_for_status()
                pages = resp.json()
        except Exception as e:
            logger.warning(f"无法连接 Chrome CDP: {e}")
            return False

        ozon_pages = [
            page for page in pages
            if page.get("type") == "page" and "seller.ozon.ru" in page.get("url", "")
        ]
        if not ozon_pages:
            logger.warning("未找到 Ozon Seller CDP 页面")
            return False

        analytics_pages = [
            page for page in ozon_pages
            if "what-to-sell" in page.get("url", "") or "analytics" in page.get("url", "")
        ]
        page = analytics_pages[0] if analytics_pages else ozon_pages[0]
        ws_url = page.get("webSocketDebuggerUrl")
        if not ws_url and page.get("id"):
            ws_url = f"ws://localhost:9222/devtools/page/{page['id']}"
        if not ws_url:
            logger.warning("Ozon Seller 页面缺少 CDP WebSocket URL")
            return False

        try:
            self._ws = await websockets.connect(ws_url)
            self._use_nodejs_proxy = False
            await self._send("Runtime.enable")
            await self._send("Page.enable")
            logger.info(f"已连接 Ozon Seller CDP 页面: {page.get('url')}")
            return True
        except Exception as e:
            logger.warning(f"连接 Ozon Seller CDP 页面失败: {e}")
            self._ws = None
            return False

    async def _send(self, method: str, params: dict = None) -> dict:
        """发送 CDP 命令"""
        # 如果使用 Node.js 代理，直接执行 JS
        if hasattr(self, '_use_nodejs_proxy') and self._use_nodejs_proxy:
            # 对于 Runtime.evaluate，使用 Node.js 代理
            if method == "Runtime.evaluate":
                expression = params.get("expression", "")
                return await self._execute_js_via_nodejs(expression)
            return {"error": "不支持通过代理的方法"}

        # 原始 WebSocket 方式
        if not self._ws:
            return {"error": "未连接"}

        self._msg_id += 1
        msg = {"id": self._msg_id, "method": method, "params": params or {}}
        await self._ws.send(json.dumps(msg))

        while True:
            raw = await self._ws.recv()
            resp = json.loads(raw)
            if resp.get("id") == self._msg_id:
                return resp

    async def _execute_js_via_nodejs(self, js_code: str) -> dict:
        """通过 Node.js 服务执行 JavaScript"""
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                # 获取所有 Ozon Seller 页面
                pages_resp = await client.get("http://localhost:9222/json")
                pages = pages_resp.json()

                # 找到包含数据的页面（优先选择有搜索结果的）
                ozon_pages = [p for p in pages if "seller.ozon.ru" in p.get("url", "") and p.get("type") == "page"]

                # 如果有搜索词，优先选择 URL 中包含搜索词的页面
                # 或者选择有最多表格行数的页面
                best_page = None
                max_rows = 0

                for page in ozon_pages:
                    ws_url = page.get("webSocketDebuggerUrl")
                    if not ws_url:
                        continue

                    # 检查表格行数
                    check_js = "(() => { const rows = document.querySelectorAll('table tbody tr'); return rows.length; })()"
                    try:
                        check_resp = await client.post(
                            "http://localhost:8001/api/execute-js",
                            json={"ws_url": ws_url, "js_code": check_js},
                            timeout=5
                        )
                        row_count = int(check_resp.text.strip('"{}')) or 0

                        if row_count > max_rows:
                            max_rows = row_count
                            best_page = page
                    except Exception:
                        continue

                if not best_page:
                    return {"error": "未找到包含数据的 Ozon Seller 页面"}

                ws_url = best_page.get("webSocketDebuggerUrl")
                logger.info(f"选择页面: {best_page.get('url')}, 数据行数: {max_rows}")

                # 执行 JS
                resp = await client.post(
                    "http://localhost:8001/api/execute-js",
                    json={"ws_url": ws_url, "js_code": js_code},
                    timeout=30
                )

                result = resp.json()
                return {"result": {"result": {"value": result}}}
        except Exception as e:
            logger.warning(f"Node.js 代理执行失败: {e}")
            return {"error": str(e)}

    async def _call_api(self, url: str, payload: dict) -> dict:
        """调用内部 API

        注意: 必须使用 credentials: 'include' 来发送 cookies
        Ozon Seller 使用 HTTP-only cookies 进行认证
        """
        js_code = f"""
        (async () => {{
            try {{
                const resp = await fetch('{url}', {{
                    method: 'POST',
                    headers: {{
                        'Content-Type': 'application/json',
                        'Accept': 'application/json',
                    }},
                    body: JSON.stringify({json.dumps(payload)}),
                    credentials: 'include'
                }});
                const data = await resp.json();
                return {{ success: true, data: data }};
            }} catch (e) {{
                return {{ success: false, error: e.message }};
            }}
        }})()
        """

        result = await self._send("Runtime.evaluate", {
            "expression": js_code,
            "returnByValue": True,
            "awaitPromise": True,
        })

        if result.get("result", {}).get("result", {}).get("value"):
            return result["result"]["result"]["value"]
        return {"success": False, "error": "API 调用失败"}

    async def get_search_queries(
        self,
        text: str = "",
        limit: int = 100,
        offset: int = 0,
        sort_by: str = "count",
        period: str = "days_7",
    ) -> List[OzonKeywordData]:
        """
        获取搜索查询数据

        直接从页面的表格中提取数据。
        如果指定了搜索词，会尝试在页面上执行搜索。

        Args:
            text: 搜索词筛选
            limit: 返回数量
            offset: 分页偏移
            sort_by: 排序字段 (count, ord, gmv, ca)
            period: 时间周期 (days_7, days_30, days_90)

        Returns:
            OzonKeywordData 列表
        """
        if not await self._connect():
            logger.error("无法连接到 Ozon Seller 页面")
            return []

        # 如果有搜索词，先尝试在页面上执行搜索
        if text:
            search_success = await self._perform_search(text)
            if not search_success:
                logger.warning(f"无法在页面上搜索 '{text}'，返回当前表格数据")

        # 从当前页面表格提取数据
        keywords = await self._extract_from_current_page(text, limit)
        if keywords:
            logger.info(f"从表格提取到 {len(keywords)} 个关键词数据")
            return keywords

        logger.error("无法获取搜索查询数据")
        return []

    def _build_search_input_script(self, text: str) -> str:
        """Build JavaScript that updates Ozon's React-controlled search input."""
        return f"""
        (async () => {{
            try {{
                const searchText = {json.dumps(text)};
                // 找到表格上方的搜索输入框（placeholder="搜索查询"）
                const searchInput = document.querySelector('input[placeholder="搜索查询"]') ||
                                   document.querySelector('input[type="text"]');

                if (!searchInput) {{
                    return {{ success: false, error: '未找到搜索输入框' }};
                }}

                const resetButton = [...document.querySelectorAll('button,[role="button"]')]
                    .find(el => /清空筛选器|Сбросить|Очистить|Clear/i.test(el.innerText || ''));
                if (resetButton && document.body.innerText.includes('未找到任何内容')) {{
                    resetButton.click();
                    await new Promise(r => setTimeout(r, 1500));
                }}

                const setNativeValue = (input, value) => {{
                    const descriptor = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value');
                    descriptor.set.call(input, value);
                    input.dispatchEvent(new InputEvent('input', {{
                        bubbles: true,
                        cancelable: true,
                        inputType: 'insertReplacementText',
                        data: value
                    }}));
                    input.dispatchEvent(new Event('change', {{ bubbles: true }}));
                }};

                searchInput.focus();

                // Clear stale query before typing the next candidate.
                setNativeValue(searchInput, '');

                await new Promise(r => setTimeout(r, 100));

                setNativeValue(searchInput, searchText);

                // 等待一下让 React 响应
                await new Promise(r => setTimeout(r, 500));

                // 按回车触发搜索（Ozon Seller 需要 keydown + keyup）
                searchInput.dispatchEvent(new KeyboardEvent('keydown', {{
                    key: 'Enter',
                    code: 'Enter',
                    keyCode: 13,
                    which: 13,
                    bubbles: true
                }}));
                searchInput.dispatchEvent(new KeyboardEvent('keyup', {{
                    key: 'Enter',
                    code: 'Enter',
                    keyCode: 13,
                    which: 13,
                    bubbles: true
                }}));

                // 等待表格更新
                await new Promise(r => setTimeout(r, 8000));  // 8秒等待表格更新

                // 验证搜索是否生效（检查表格第一行是否包含搜索词）
                const firstRow = document.querySelector('table tbody tr td');
                const firstKeyword = firstRow?.textContent?.trim().toLowerCase() || '';
                const searchLower = searchText.toLowerCase();

                // 检查是否相关（第一个关键词包含搜索词，或者搜索词包含第一个关键词）
                const isRelevant = firstKeyword.includes(searchLower) || searchLower.includes(firstKeyword.split(' ')[0]);

                return {{
                    success: true,
                    firstKeyword: firstKeyword,
                    searchInput: searchInput.value,
                    isRelevant: isRelevant
                }};
            }} catch (e) {{
                return {{ success: false, error: e.message }};
            }}
        }})()
        """

    async def _perform_search(self, text: str) -> bool:
        """在 Ozon Seller 页面上执行搜索"""
        logger.info(f"尝试在页面上搜索: {text}")

        js_code = self._build_search_input_script(text)

        result = await self._send("Runtime.evaluate", {
            "expression": js_code,
            "returnByValue": True,
            "awaitPromise": True,
        })

        value = result.get("result", {}).get("result", {}).get("value", {})
        if value.get("success"):
            logger.info(f"搜索执行成功，第一行关键词: {value.get('firstKeyword', 'N/A')}")
            if not value.get("isRelevant"):
                logger.warning(f"搜索结果可能不相关，第一行关键词 '{value.get('firstKeyword')}' 不包含 '{text}'")
            return True
        else:
            logger.warning(f"搜索执行失败: {value.get('error', '未知错误')}")
            return False

    async def _extract_from_current_page(self, text: str, limit: int) -> List[OzonKeywordData]:
        """从当前页面表格中提取数据"""
        # 直接从表格中提取数据（最可靠的方式）
        # Ozon Seller 表格结构（根据实际页面）：
        # 列 0: 搜索查询
        # 列 1: 搜索查询热门度（搜索量）
        # 列 4: 加入购物车
        # 列 5: 添加到购物车的转化率
        # 列 6: 已订购商品（订单数）
        # 列 7: 订单转化率
        # 列 8: 订购金额（GMV）
        # 列 9: 买家的平均价格
        # 列 10: 展示的商品数量
        # 列 11: 竞争对手数量

        js_code = """
        (() => {
            try {
                const table = document.querySelector('table');
                if (!table) return { error: 'no table found' };

                const rows = table.querySelectorAll('tbody tr');
                const data = [];

                for (const row of rows) {
                    const cells = row.querySelectorAll('td');
                    if (cells.length < 10) continue;

                    // 解析关键词（列 0）
                    const query = cells[0].textContent.trim();

                    // 解析搜索量（列 1）
                    const searchCountText = cells[1].textContent.trim();
                    const searchCount = parseInt(searchCountText.replace(/\\s/g, '').replace(/,/g, '')) || 0;

                    // 解析订单数（列 6）
                    const ordersText = cells[5].textContent.trim();
                    const orders = parseInt(ordersText.replace(/\\s/g, '').replace(/,/g, '')) || 0;

                    // 解析转化率（列 7）
                    const conversionText = cells[6].textContent.trim();
                    const conversionRate = parseFloat(conversionText.replace('%', '').replace(',', '.')) || 0;

                    // 解析订购金额/GMV（列 8）
                    const gmvText = '0';
                    const gmvMatch = gmvText.match(/\\d+/);
                    let gmv = 0;
                    if (gmvMatch) {
                        gmv = parseInt(gmvText.replace(/\\s/g, '').replace(/,/g, '').replace('₽', '')) || 0;
                    }

                    // 解析平均价格（列 9）
                    const avgPriceText = cells[7].textContent.trim();
                    const avgPrice = parseInt(avgPriceText.replace(/\\s/g, '').replace(/,/g, '').replace('₽', '')) || 0;

                    // 解析展示商品数（列 10）
                    const viewsText = cells[8].textContent.trim();
                    const views = parseInt(viewsText.replace(/\\s/g, '').replace(/,/g, '')) || 0;

                    // 解析竞争者数量（列 11）
                    const sellersText = cells[9].textContent.trim();
                    const sellers = parseInt(sellersText.replace(/\\s/g, '').replace(/,/g, '')) || 0;

                    // 解析无操作份额（列 13）
                    const noActionText = cells[13]?.textContent?.trim() || '';
                    const noActionRate = parseFloat(noActionText.replace('%', '').replace(',', '.')) || 0;

                    // 解析加购率（列 5）
                    const addToCartText = cells[4].textContent.trim();
                    const addToCartRate = parseFloat(addToCartText.replace('%', '').replace(',', '.')) || 0;

                    data.push({
                        query: query,
                        count: searchCount,
                        ord: orders,
                        gmv: gmv,
                        avgCaRub: avgPrice,
                        uniqSellers: sellers,
                        searchUsersToOrdUsers: conversionRate,
                        ca: addToCartRate,
                        usersWithoutInterectionShare: noActionRate,
                        itemsViews: views
                    });
                }

                return { success: true, items: data, source: 'table', rowCount: data.length };
            } catch (e) {
                return { error: e.message };
            }
        })()
        """

        result = await self._send("Runtime.evaluate", {
            "expression": js_code,
            "returnByValue": True,
        })

        value = result.get("result", {}).get("result", {}).get("value", {})
        if value.get("success") and value.get("items"):
            items = value.get("items", [])
            logger.info(f"从表格提取到 {len(items)} 条数据 (source: {value.get('source')})")

            # 过滤匹配的关键词
            if text:
                text_lower = text.lower()
                filtered = [item for item in items if text_lower in item.get("query", "").lower()]
                if filtered:
                    items = filtered
                    logger.info(f"过滤后剩余 {len(items)} 条匹配 '{text}' 的数据")

            return self._parse_items_to_keywords(items[:limit])

        logger.warning(f"表格提取失败: {value.get('error', '未知错误')}")
        return []

    async def _navigate_and_extract(self, text: str, limit: int) -> List[OzonKeywordData]:
        """导航到目标页面并提取数据"""
        # 启用 Network 监听
        await self._ws.send(json.dumps({"id": 100, "method": "Network.enable"}))

        # 构建目标 URL
        base_url = "https://seller.ozon.ru/app/analytics/what-to-sell/all-queries"
        target_url = f"{base_url}?text={text}" if text else base_url

        # 导航到目标页面
        nav_id = 101
        await self._ws.send(json.dumps({
            "id": nav_id,
            "method": "Page.navigate",
            "params": {"url": target_url}
        }))

        # 等待页面加载完成，同时尝试拦截 API 响应
        keywords = []
        api_request_id = None
        api_found = False
        page_loaded = False

        for i in range(80):  # 最多等待80秒
            try:
                raw = await asyncio.wait_for(self._ws.recv(), timeout=1.0)
                resp = json.loads(raw)

                method = resp.get("method", "")

                # 检查页面加载完成
                if method == "Page.loadEventFired":
                    page_loaded = True
                    # 页面加载完成后等待一下让数据渲染
                    await asyncio.sleep(2)
                    # 尝试从页面提取数据
                    keywords = await self._extract_from_current_page(text, limit)
                    if keywords:
                        return keywords

                # 检查 API 响应（并行尝试）
                if method == "Network.responseReceived":
                    response = resp.get("params", {}).get("response", {})
                    url = response.get("url", "")

                    if "searchteam/Stats/queries/search" in url and response.get("status") == 200:
                        api_request_id = resp.get("params", {}).get("requestId")

                        # 请求响应体
                        await self._ws.send(json.dumps({
                            "id": 200,
                            "method": "Network.getResponseBody",
                            "params": {"requestId": api_request_id}
                        }))

                # 处理响应体
                elif resp.get("id") in [200, 201] and api_request_id and not api_found:
                    body = resp.get("result", {}).get("body", "")
                    if body:
                        try:
                            data = json.loads(body)

                            if data.get("error"):
                                error_msg = data["error"].get("detail", str(data["error"]))
                                logger.error(f"Ozon Seller API 错误: {error_msg}")
                            else:
                                items = data.get("data", [])
                                keywords = self._parse_items_to_keywords(items[:limit])
                                if keywords:
                                    api_found = True
                                    return keywords
                        except json.JSONDecodeError:
                            pass

            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.warning(f"处理消息时出错: {e}")
                continue

        # 最后一次尝试从页面提取
        return await self._extract_from_current_page(text, limit)

    @staticmethod
    def _parse_number(value: str) -> int:
        cleaned = (
            str(value or "")
            .replace("\u00a0", "")
            .replace(" ", "")
            .replace(",", "")
            .replace("₽", "")
            .replace("—", "")
            .strip()
        )
        digits = "".join(ch for ch in cleaned if ch.isdigit())
        return int(digits) if digits else 0

    @staticmethod
    def _parse_percent(value: str) -> float:
        cleaned = (
            str(value or "")
            .replace("\u00a0", "")
            .replace("%", "")
            .replace(",", ".")
            .replace("—", "")
            .strip()
        )
        try:
            return float(cleaned)
        except ValueError:
            return 0.0

    def _parse_table_cells_to_item(self, cells: List[str]) -> Optional[dict]:
        """Parse visible Ozon Seller keyword table cells into API-like fields."""
        if len(cells) < 10:
            return None

        if len(cells) <= 11:
            return {
                "query": cells[0],
                "count": self._parse_number(cells[1]),
                "ord": self._parse_number(cells[5]),
                "gmv": 0,
                "avgCaRub": self._parse_number(cells[7]),
                "uniqSellers": self._parse_number(cells[9]),
                "searchUsersToOrdUsers": self._parse_percent(cells[6]),
                "ca": self._parse_percent(cells[4]),
                "usersWithoutInterectionShare": 0,
                "itemsViews": self._parse_number(cells[8]),
            }

        return {
            "query": cells[0],
            "count": self._parse_number(cells[1]),
            "ord": self._parse_number(cells[6]),
            "gmv": self._parse_number(cells[8]),
            "avgCaRub": self._parse_number(cells[9]),
            "uniqSellers": self._parse_number(cells[11]),
            "searchUsersToOrdUsers": self._parse_percent(cells[7]),
            "ca": self._parse_percent(cells[5]),
            "usersWithoutInterectionShare": self._parse_percent(cells[13]) if len(cells) > 13 else 0,
            "itemsViews": self._parse_number(cells[10]),
        }

    def _parse_items_to_keywords(self, items: List[dict]) -> List[OzonKeywordData]:
        """解析 API 响应数据为 OzonKeywordData 列表"""
        keywords = []
        for item in items:
            try:
                kw = OzonKeywordData(
                    query=item.get("query", ""),
                    search_count=item.get("count", 0) or item.get("searchCount", 0),
                    orders=item.get("ord", 0) or item.get("orders", 0),
                    revenue_rub=item.get("gmv", 0) or item.get("revenue", 0),
                    avg_price_rub=item.get("avgCaRub", 0) or item.get("avgPrice", 0),
                    seller_count=item.get("uniqSellers", 0) or item.get("sellerCount", 0),
                    conversion_rate=item.get("searchUsersToOrdUsers", 0) or item.get("conversionRate", 0),
                    add_to_cart_rate=item.get("ca", 0) or item.get("addToCartRate", 0),
                    no_action_rate=item.get("usersWithoutInterectionShare", 0) or item.get("noActionRate", 0),
                    product_views=item.get("itemsViews", 0) or item.get("productViews", 0),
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
                    period="days_7",
                )
                keywords.append(kw)
            except Exception as e:
                logger.warning(f"解析关键词数据失败: {e}")
        return keywords

    async def get_category_groups(self) -> List[str]:
        """
        获取品类分组列表

        Returns:
            品类名称列表
        """
        if not await self._connect():
            return []

        url = "https://seller.ozon.ru/api/site/searchstat/Stats/queries/groups"
        result = await self._call_api(url, {})

        if not result.get("success"):
            return []

        groups = result.get("data", {}).get("groups", [])
        return [g.get("name", "") for g in groups if g.get("name")]

    async def search_products_by_keyword(
        self,
        keyword: str,
        max_products: int = 30,
    ) -> List[Dict[str, Any]]:
        """
        搜索商品获取竞品数据

        通过 Ozon.ru 搜索页面获取竞品列表。

        Args:
            keyword: 搜索关键词（俄语）
            max_products: 最大商品数

        Returns:
            竞品数据列表
        """
        # 这个功能已经通过 ozon_ai_scraper.py 实现
        from app.services.ozon_ai_scraper import search_ozon_competitors
        result = await search_ozon_competitors(keyword, max_products)

        if result.get("success"):
            return result.get("competitors", [])
        return []

    async def close(self):
        """关闭连接"""
        if self._ws:
            await self._ws.close()
            self._ws = None


async def ozon_api_test() -> dict:
    """测试 Ozon API 连接"""
    client = OzonAPIClient()
    if not client.is_configured():
        return {"success": False, "error": "Ozon API not configured"}

    # 测试1: 卖家信息
    info = await client.get_seller_info()
    if "error" in info:
        return {"success": False, "error": info["error"]}

    seller_info = info.get("result", {})
    return {
        "success": True,
        "message": "Ozon API connected",
        "client_id": client.client_id[:6] + "****",
        "company_id": seller_info.get("company", {}).get("id", "N/A"),
    }


if __name__ == "__main__":
    import asyncio

    print("=" * 60)
    print("Ozon API Test")
    print("=" * 60)

    async def test():
        result = await ozon_api_test()
        if result["success"]:
            print(f"OK: {result['message']}")
            print(f"Client: {result['client_id']}")
            print(f"Company ID: {result['company_id']}")
        else:
            print(f"FAIL: {result['error']}")

    asyncio.run(test())
