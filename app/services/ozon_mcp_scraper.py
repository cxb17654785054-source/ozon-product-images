# -*- coding: utf-8 -*-
"""
Ozon竞品爬虫 - 使用Patchright MCP Server
通过stdin/stdout与Node.js MCP Server通信

使用方法:
    scraper = OzonMCPScraper()
    result = await scraper.scrape("когтеточка", "猫抓板", 20)
    print(f"均价: {result.avg_price_rub:.0f}₽, 竞品数: {result.competitor_count}")
"""

import asyncio
import json
import subprocess
import sys
import os
import time
import re
from typing import Dict, List, Optional
from dataclasses import dataclass, field
from datetime import datetime
import logging

logger = logging.getLogger("services.ozon_mcp_scraper")

MCP_SERVER_PATH = "C:/Users/cxb17/.claude/skills/mcp-server-playwright/dist/index.js"


@dataclass
class CompetitorProduct:
    """竞品商品数据"""
    product_id: str = ""
    title: str = ""
    price_rub: float = 0.0
    original_price_rub: float = 0.0
    rating: float = 0.0
    review_count: int = 0
    sales_estimate: int = 0
    image_url: str = ""
    product_url: str = ""
    seller_name: str = ""


@dataclass
class CompetitorAnalysis:
    """竞品分析结果"""
    keyword: str = ""
    keyword_cn: str = ""
    competitor_count: int = 0
    avg_price_rub: float = 0.0
    median_price_rub: float = 0.0
    min_price_rub: float = 0.0
    max_price_rub: float = 0.0
    avg_rating: float = 0.0
    avg_reviews: int = 0
    avg_sales: int = 0
    competition_level: str = "medium"
    data_source: str = "playwright_mcp"
    competitors: List[CompetitorProduct] = field(default_factory=list)
    top_sellers: List[dict] = field(default_factory=list)
    analyzed_at: str = ""
    data_quality_warnings: List[str] = field(default_factory=list)


class PlaywrightMCPClient:
    """
    Playwright MCP客户端
    通过stdin/stdout与Node.js MCP Server通信
    """

    def __init__(self):
        self.process = None
        self.request_id = 0

    def start(self) -> bool:
        """启动MCP Server"""
        if self.process:
            return True

        try:
            self.process = subprocess.Popen(
                ["node", MCP_SERVER_PATH],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                encoding='utf-8',
                errors='replace'
            )

            # 等待Server启动
            time.sleep(3)

            # 发送初始化
            init_result = self._send_request("initialize", {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "ozon-platform", "version": "1.0.0"}
            })

            if init_result and init_result.get("error"):
                logger.error(f"MCP初始化失败: {init_result['error']}")
                return False

            logger.info("MCP Server初始化成功")
            return True

        except Exception as e:
            logger.error(f"启动MCP Server失败: {e}")
            return False

    def _send_request(self, method: str, params: dict = None) -> dict:
        """发送MCP请求并等待响应"""
        if not self.process:
            return {"error": "Server not started"}

        self.request_id += 1
        request = {
            "jsonrpc": "2.0",
            "id": self.request_id,
            "method": method,
            "params": params or {}
        }

        try:
            request_str = json.dumps(request) + "\n"
            self.process.stdin.write(request_str)
            self.process.stdin.flush()

            # 读取响应（读取多行直到找到匹配的id）
            while True:
                line = self.process.stdout.readline()
                if not line:
                    break
                try:
                    response = json.loads(line)
                    if response.get("id") == self.request_id:
                        return response
                except json.JSONDecodeError:
                    continue

            return {"error": "No response"}

        except Exception as e:
            logger.error(f"MCP请求失败: {e}")
            return {"error": str(e)}

    def call_tool(self, tool_name: str, args: dict = None) -> dict:
        """调用MCP工具并返回完整响应"""
        return self._send_request("tools/call", {
            "name": tool_name,
            "arguments": args or {}
        })

    def call_tool_result(self, tool_name: str, args: dict = None):
        """
        调用MCP工具并提取实际结果

        MCP响应格式:
        {
            "jsonrpc": "2.0",
            "id": 1,
            "result": {
                "content": [{"type": "text", "text": "{\\"success\\": true, \\"result\\": {...}}"}]
            }
        }

        Returns:
            dict: 工具的实际返回数据，或 {"error": "..."}
        """
        response = self.call_tool(tool_name, args)

        if response.get("error"):
            return {"error": response["error"]}

        try:
            content = response.get("result", {}).get("content", [])
            if not content:
                return {"error": "Empty content"}

            text = content[0].get("text", "")
            if not text:
                return {"error": "Empty text"}

            parsed = json.loads(text)
            return parsed

        except (json.JSONDecodeError, KeyError, TypeError) as e:
            return {"error": f"Parse error: {e}", "raw": response}

    def close(self):
        """关闭MCP Server"""
        if self.process:
            try:
                self.process.terminate()
                self.process.wait(timeout=3)
            except:
                try:
                    # 强制杀进程树 (确保Chrome子进程也被清理)
                    import subprocess as _sp
                    _sp.run(['taskkill', '/F', '/T', '/PID', str(self.process.pid)],
                           capture_output=True, timeout=3)
                except:
                    pass
                self.process.kill()
            self.process = None


class OzonMCPScraper:
    """
    Ozon竞品爬虫 - 基于Patchright MCP

    使用方法:
        scraper = OzonMCPScraper()
        result = await scraper.scrape("поилка для собак", max_products=20)
    """

    # Ozon搜索页提取JavaScript V2 - 更健壮的DOM选择器+卖家名称过滤
    EXTRACT_JS = """
        (() => {
            const products = [];
            const seen = new Set();

            // 策略1: 尝试用 data-widget 或通用属性找商品卡片
            let tiles = [];
            const selectors = [
                '[data-widget="searchResults"] [class*="tile"]',
                '[data-widget="megaPaginator"] [class*="tile"]',
                'div[class*="widget-search-result"] div[class*="tile"]',
                'div[class*="search-prod"] div[class*="card"]',
            ];
            for (const sel of selectors) {
                const found = document.querySelectorAll(sel);
                if (found.length > 3) { tiles = found; break; }
            }

            // 策略2: 如果策略1没找到，按 a[href*="/product/"] 分组
            if (tiles.length === 0) {
                const linkMap = new Map();
                document.querySelectorAll('a[href*="/product/"]').forEach(a => {
                    const href = (a.getAttribute('href') || '').split('?')[0].replace(/\\/$/, '');
                    // 用父容器做 tile 分组
                    let parent = a.closest('[class*="tile"]') || a.closest('[class*="card"]') || a.closest('[class*="item"]') || a.parentElement;
                    if (parent && !linkMap.has(parent)) linkMap.set(parent, []);
                    if (parent) linkMap.get(parent).push(a);
                });
                tiles = [...linkMap.keys()];
            }

            // 策略3: 直接用所有包含商品链接的块元素
            if (tiles.length === 0) {
                const parents = new Set();
                document.querySelectorAll('a[href*="/product/"]').forEach(a => {
                    let p = a.closest('div[class]');
                    if (p && p.children.length > 1) parents.add(p);
                });
                tiles = [...parents];
            }

            tiles.forEach(tile => {
                const fullText = tile.textContent || '';
                const links = tile.querySelectorAll('a[href*="/product/"]');
                if (links.length === 0) return;

                let productId = '';
                let productUrl = '';
                let title = '';

                links.forEach(a => {
                    const href = (a.getAttribute('href') || '').split('?')[0].replace(/\\/$/, '');
                    const text = (a.textContent || '').trim();

                    const idMatch = href.match(/[/-](\\d+)$/);
                    if (idMatch && !seen.has(idMatch[1])) {
                        seen.add(idMatch[1]);
                        productId = idMatch[1];
                        productUrl = href;
                    }
                    if (text.length > 5 && text.length > title.length) {
                        title = text;
                    }
                });

                if (!productId) return;

                // 价格提取: 第一个₽为当前价，第二个为原价
                let price = 0, originalPrice = 0;
                const priceMatches = fullText.match(/(\\d[\\d\\u2009\\s]*)\\s*\\u20BD/g);
                if (priceMatches) {
                    const p1 = priceMatches[0].replace(/[\\u2009\\s\\u20BD]/g, '');
                    price = parseInt(p1) || 0;
                    if (priceMatches.length > 1) {
                        const p2 = priceMatches[1].replace(/[\\u2009\\s\\u20BD]/g, '');
                        originalPrice = parseInt(p2) || 0;
                    }
                }

                // 评分和评论数
                let rating = 0, reviews = 0;
                const ratingMatch = fullText.match(/(\\d[.,]\\d)[\\u2009\\s]*(\\d[\\d\\u2009\\s]*)/);
                if (ratingMatch) {
                    rating = parseFloat(ratingMatch[1].replace(',', '.'));
                    reviews = parseInt(ratingMatch[2].replace(/[\\u2009\\s]/g, '')) || 0;
                }

                if (price > 0) {
                    // ─── 卖家/品牌提取 (V2: 过滤评论数字) ───
                    let seller = '';
                    // 方法1: 找 seller 链接
                    const sellerLink = tile.querySelector('a[href*="/seller/"]');
                    if (sellerLink) {
                        seller = (sellerLink.textContent || '').trim();
                    }
                    // 方法2: 找品牌链接
                    if (!seller || seller.length > 40) {
                        const brandLink = tile.querySelector('a[href*="/brand/"]');
                        if (brandLink) seller = (brandLink.textContent || '').trim();
                    }
                    // 方法3: 从候选元素取最短的非评论文本
                    if (!seller || seller.length > 40 || /\\d.*отзыв/i.test(seller)) {
                        const candidates = tile.querySelectorAll('[class*="c7"], [class*="seller"], [class*="brand"], [class*="tsBody"]');
                        let best = '';
                        candidates.forEach(el => {
                            const t = (el.textContent || '').trim();
                            if (t && t.length < 40 && !/\\d.*отзыв/i.test(t) && !/\\d+\\s*\\u20BD/.test(t)) {
                                if (!best || t.length < best.length) best = t;
                            }
                        });
                        if (best) seller = best;
                    }
                    // 方法4: 用正则清理 — 去掉 "N отзывов"
                    if (/\\d.*отзыв/i.test(seller)) {
                        seller = seller.replace(/\\d[\\d\\s]*\\s*отзыв\\w*/gi, '').trim();
                    }
                    seller = seller.substring(0, 50);

                    // 图片
                    let imageUrl = '';
                    const img = tile.querySelector('img');
                    if (img) imageUrl = img.src || img.getAttribute('data-src') || '';

                    products.push({
                        id: productId,
                        title: title.substring(0, 150),
                        price: price,
                        originalPrice: originalPrice,
                        rating: rating,
                        reviews: reviews,
                        seller: seller,
                        image: imageUrl,
                        url: productUrl,
                    });
                }
            });

            return { products: products, total: products.length };
        })()
    """

    def __init__(self):
        self.mcp = PlaywrightMCPClient()
        self.base_url = "https://www.ozon.ru"

    def _expand_keywords(self, keyword: str) -> list:
        """
        从关键词生成搜索变体，用于扩展市场覆盖

        例如 "когтеточка из картона" → ["когтеточка", "когтеточка картонная"]
        """
        variants = [keyword]
        parts = keyword.lower().split()

        # 去掉 stop-words 得到核心词
        stop_words = {"из", "в", "на", "для", "с", "от", "по", "и", "или", "со", "во"}
        core = [p for p in parts if p not in stop_words and len(p) > 2]

        # 如果有关键词去掉限定词后变短了，添加核心词变体
        cleaned = " ".join(core)
        if cleaned != keyword and cleaned:
            variants.append(cleaned)

        # 尝试去掉最后一个词（通常是材质/颜色限定）
        if len(parts) > 2:
            shorter = " ".join(parts[:-1])
            if shorter not in variants:
                variants.append(shorter)

        # 返回去重后的前3个变体
        seen = set()
        unique = []
        for v in variants:
            if v not in seen:
                seen.add(v)
                unique.append(v)
        return unique[:3]

    def _parse_mcp_data(self, result_dict: dict) -> List[dict]:
        """
        从MCP evaluate返回的结果中提取商品列表
        evaluate返回格式: {"success": true, "result": {"products": [...], "total": N}}
        """
        if not isinstance(result_dict, dict):
            return []

        # 检查是否成功
        if result_dict.get("success") is False:
            logger.warning(f"提取失败: {result_dict.get('error', 'unknown')}")
            return []

        # 获取result字段（evaluate的返回值）
        products_data = result_dict.get("result", {})
        if isinstance(products_data, dict):
            return products_data.get("products", [])
        return []

    async def scrape(
        self,
        keyword: str,
        cn_name: str = "",
        max_products: int = 20
    ) -> CompetitorAnalysis:
        """
        抓取Ozon竞品数据

        Args:
            keyword: 俄文搜索关键词
            cn_name: 中文关键词名
            max_products: 最大采集数量

        Returns:
            CompetitorAnalysis: 竞品分析结果
        """
        result = CompetitorAnalysis(
            keyword=keyword,
            keyword_cn=cn_name,
            analyzed_at=datetime.now().strftime("%Y-%m-%d %H:%M")
        )

        try:
            # 1. 启动MCP Server
            logger.info("启动MCP Server...")
            if not self.mcp.start():
                logger.error("MCP Server启动失败，使用模拟数据")
                return self._get_empty_data(keyword, cn_name)

            # 2. 导航到搜索页
            search_url = f"{self.base_url}/search/?text={keyword.replace(' ', '+')}&from_global=true"
            logger.info(f"导航到: {search_url}")

            nav_result = self.mcp.call_tool_result("navigate", {
                "url": search_url,
                "timeout": 45000,
                "waitUntil": "domcontentloaded"
            })

            if nav_result.get("error"):
                logger.error(f"导航失败: {nav_result['error']}")
                return self._get_empty_data(keyword, cn_name)

            logger.info(f"导航成功: {nav_result.get('title', '')}")

            # 3. 等待页面渲染完成
            time.sleep(2)

            # 4. 滚动页面以触发懒加载
            logger.info("滚动页面加载更多商品...")
            for scroll_step in range(3):
                self.mcp.call_tool_result("evaluate", {
                    "script": f"window.scrollTo({{top: document.body.scrollHeight * {(scroll_step + 1) / 3}, behavior: 'smooth'}})"
                })
                time.sleep(1.5)
            time.sleep(1)

            # 5. 提取商品数据
            logger.info("提取商品数据...")
            eval_result = self.mcp.call_tool_result("evaluate", {
                "script": self.EXTRACT_JS
            })

            products = self._parse_mcp_data(eval_result)
            logger.info(f"首次提取到 {len(products)} 个商品")

            # 6. 如果结果太少，尝试扩展关键词搜索
            if len(products) < 8:
                # 从关键词中提取核心词（去掉限定词）
                core_keywords = self._expand_keywords(keyword)
                for core_kw in core_keywords:
                    if core_kw == keyword:
                        continue
                    logger.info(f"扩展搜索: {core_kw}")
                    search_url2 = f"{self.base_url}/search/?text={core_kw.replace(' ', '+')}&from_global=true"
                    self.mcp.call_tool_result("navigate", {
                        "url": search_url2, "timeout": 30000, "waitUntil": "domcontentloaded"
                    })
                    time.sleep(2)
                    # 滚动
                    for step in range(2):
                        self.mcp.call_tool_result("evaluate", {
                            "script": f"window.scrollTo({{top: document.body.scrollHeight * {(step + 1) / 2}, behavior: 'smooth'}})"
                        })
                        time.sleep(1.5)
                    # 提取
                    extra = self.mcp.call_tool_result("evaluate", {"script": self.EXTRACT_JS})
                    extra_products = self._parse_mcp_data(extra)
                    logger.info(f"扩展搜索 '{core_kw}' 获取到 {len(extra_products)} 个商品")
                    # 合并（去重）
                    existing_ids = {p.get("id") for p in products}
                    for p in extra_products:
                        if p.get("id") not in existing_ids:
                            products.append(p)
                            existing_ids.add(p.get("id"))
                    if len(products) >= max_products:
                        break

            logger.info(f"最终合并后共 {len(products)} 个商品")

            # ─── 数据质量检查 ───
            quality_warnings = []
            if len(products) < 5:
                quality_warnings.append(f"竞品数量极少({len(products)}个)，市场数据可能不具备统计意义")
            if len(products) < 10:
                quality_warnings.append(f"竞品数量偏少({len(products)}个)，均价和竞争度分析仅供参考")

            prices_check = [p.get("price", 0) for p in products if p.get("price", 0) > 0]
            if prices_check:
                price_range = max(prices_check) - min(prices_check)
                avg_p = sum(prices_check) / len(prices_check)
                if avg_p > 0 and price_range / avg_p > 3:
                    quality_warnings.append(f"价格跨度异常({min(prices_check):.0f}-{max(prices_check):.0f}₽)，可能包含不同品类商品")

            empty_sellers = sum(1 for p in products if not p.get("seller", "").strip())
            if products and empty_sellers / len(products) > 0.5:
                quality_warnings.append(f"超过50%的商品未提取到卖家名称，建议检查DOM选择器")

            if quality_warnings:
                for w in quality_warnings:
                    logger.warning(f"[数据质量] {w}")
            result.data_quality_warnings = quality_warnings

            if not products:
                logger.warning("未提取到商品数据，使用模拟数据")
                return self._get_empty_data(keyword, cn_name)

            # 5. 处理每个商品
            prices = []
            ratings = []
            reviews_list = []

            for i, prod in enumerate(products[:max_products]):
                if not isinstance(prod, dict):
                    continue

                comp = CompetitorProduct(
                    product_id=str(prod.get("id", "")),
                    title=prod.get("title", ""),
                    price_rub=float(prod.get("price", 0)),
                    original_price_rub=float(prod.get("originalPrice", 0)),
                    product_url=self.base_url + prod.get("url", ""),
                    image_url=prod.get("image", ""),
                    seller_name=prod.get("seller", ""),
                    rating=float(prod.get("rating", 0)),
                    review_count=int(prod.get("reviews", 0)),
                )

                if comp.price_rub > 0:
                    prices.append(comp.price_rub)

                # 销量估算 - 修正版：月销量 ≈ 总评论数 / 上架月数 / 评论率
                if comp.review_count > 0:
                    avg_monthly_reviews = comp.review_count / 12  # 假设上架12个月
                    comp.sales_estimate = int(avg_monthly_reviews / 0.03)
                    ratings.append(comp.rating)
                    reviews_list.append(comp.review_count)

                result.competitors.append(comp)

                # 添加到TOP列表
                if len(result.top_sellers) < 5:
                    result.top_sellers.append({
                        "title": comp.title[:50],
                        "price": comp.price_rub,
                        "rating": comp.rating,
                        "reviews": comp.review_count,
                        "sales_estimate": comp.sales_estimate,
                        "seller": comp.seller_name,
                    })

            # 6. 统计数据
            result.competitor_count = len(result.competitors)
            if prices:
                result.min_price_rub = min(prices)
                result.max_price_rub = max(prices)
                result.avg_price_rub = sum(prices) / len(prices)
                sorted_prices = sorted(prices)
                result.median_price_rub = sorted_prices[len(sorted_prices) // 2]

            if ratings:
                result.avg_rating = round(sum(ratings) / len(ratings), 1)
            if reviews_list:
                result.avg_reviews = int(sum(reviews_list) / len(reviews_list))
                if result.avg_reviews > 0:
                    # 修正版：月销量 ≈ 平均评论数 / 上架月数 / 评论率
                    result.avg_sales = int(result.avg_reviews / 12 / 0.03)

            # 7. 标记数据来源
            result.data_source = "playwright_mcp"

            # 8. 竞争度评估
            if result.competitor_count < 15:
                result.competition_level = "low"
            elif result.competitor_count < 40:
                result.competition_level = "medium"
            else:
                result.competition_level = "high"

            logger.info(
                f"竞品分析完成: {keyword}, "
                f"{result.competitor_count}个竞品, "
                f"均价{result.avg_price_rub:.0f}₽, "
                f"竞争度{result.competition_level}"
            )

        except Exception as e:
            logger.error(f"爬取失败: {e}")
            import traceback
            traceback.print_exc()
            return self._get_empty_data(keyword, cn_name)

        return result

    def _get_empty_data(self, keyword: str, cn_name: str) -> CompetitorAnalysis:
        """爬虫不可用时返回空数据（不生成假数据）"""
        logger.error(f"Ozon竞品爬虫不可用，无法获取关键词 '{keyword}' 的真实数据")

        return CompetitorAnalysis(
            keyword=keyword,
            keyword_cn=cn_name,
            competitor_count=0,
            avg_price_rub=0,
            median_price_rub=0,
            min_price_rub=0,
            max_price_rub=0,
            avg_rating=0,
            avg_reviews=0,
            avg_sales=0,
            competition_level="unknown",
            data_source="unavailable",
            analyzed_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
            data_quality_warnings=["Ozon竞品数据采集不可用，无法获取真实市场数据"]
        )

    def close(self):
        """关闭爬虫"""
        if self.mcp:
            self.mcp.close()


async def quick_scrape(keyword: str, cn_name: str = "", max_products: int = 20) -> CompetitorAnalysis:
    """快速爬取Ozon竞品"""
    scraper = OzonMCPScraper()
    try:
        return await scraper.scrape(keyword, cn_name, max_products)
    finally:
        scraper.close()


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    async def test():
        print("=" * 60)
        print("测试 Ozon 竞品爬虫 (Patchright MCP)")
        print("=" * 60)

        result = await quick_scrape("когтеточка", "猫抓板", max_products=10)

        print(f"\n关键词: {result.keyword} ({result.keyword_cn})")
        print(f"数据来源: {result.data_source}")
        print(f"竞品数量: {result.competitor_count}")
        print(f"竞争度: {result.competition_level}")
        print(f"价格区间: {result.min_price_rub:.0f} - {result.max_price_rub:.0f}₽")
        print(f"市场均价: {result.avg_price_rub:.0f}₽")
        print(f"中位价: {result.median_price_rub:.0f}₽")
        print(f"平均评分: {result.avg_rating}")
        print(f"平均评论: {result.avg_reviews}")

        if result.top_sellers:
            print(f"\nTOP竞品:")
            for i, s in enumerate(result.top_sellers[:5], 1):
                print(f"  {i}. {s.get('title', '')[:40]:40s} {s.get('price', 0):>6.0f}₽  ⭐{s.get('rating', 0):.1f}  💬{s.get('reviews', 0):,}")

        if result.competitors:
            print(f"\n竞品价格分布:")
            for comp in result.competitors[:8]:
                bar = "█" * max(1, int(comp.price_rub / 50))
                print(f"  {comp.price_rub:>6.0f}₽ {bar} {comp.title[:50]}")

        print("\n" + "=" * 60)

    asyncio.run(test())
