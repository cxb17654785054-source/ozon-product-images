# -*- coding: utf-8 -*-
"""
Ozon竞品采集服务
=====================================
半自动选品系统 - 环节3

功能:
1. 根据关键词搜索Ozon竞品
2. 提取竞品价格、评分、销量数据
3. 计算市场均价和竞争度
4. 获取TOP竞品详细分析（评分/评论数/销量）
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from dataclasses import dataclass, field
from typing import Dict, List, Optional
from datetime import datetime
import logging
import time
import random

logger = logging.getLogger("services.ozon_competitor")


@dataclass
class CompetitorProduct:
    """竞品数据"""
    product_id: str
    title: str
    price_rub: float
    original_price_rub: float = 0.0  # 黑标价（原价）
    rating: float = 0.0               # 评分 0-5
    review_count: int = 0             # 评论数
    sales_estimate: int = 0           # 月销量估算
    image_url: str = ""
    product_url: str = ""
    seller_name: str = ""
    is_fbp: bool = False             # 是否FBP


@dataclass
class CompetitorAnalysis:
    """竞品分析结果"""
    keyword: str
    keyword_cn: str
    competitor_count: int = 0
    avg_price_rub: float = 0.0
    median_price_rub: float = 0.0
    min_price_rub: float = 0.0
    max_price_rub: float = 0.0
    avg_rating: float = 0.0           # 竞品平均评分
    avg_reviews: int = 0             # 竞品平均评论数
    avg_sales: int = 0                # 竞品平均月销量
    total_reviews: int = 0
    competition_level: str = "low"   # low/medium/high
    market_concentration: float = 0.0  # 头部集中度
    data_source: str = "unknown"  # 数据来源：playwright_mcp, playwright_local, mock
    competitors: List[CompetitorProduct] = field(default_factory=list)
    top_sellers: List[dict] = field(default_factory=list)  # TOP卖家详情
    analyzed_at: str = ""
    data_quality_warnings: List[str] = field(default_factory=list)


class OzonCompetitorService:
    """
    Ozon竞品采集服务

    使用方法:
        service = OzonCompetitorService()
        result = await service.analyze_competitors("когтеточка", "猫抓板")
        print(f"市场均价: {result.avg_price_rub}₽")
        print(f"竞争度: {result.competition_level}")
        print(f"TOP卖家平均评分: {result.avg_rating}")
    """

    # 竞争度阈值
    LOW_COMPETITION = 10      # <10个竞品 = 低竞争
    MEDIUM_COMPETITION = 30   # 10-30个竞品 = 中等
    HIGH_COMPETITION = 50    # >50个竞品 = 高竞争

    def __init__(self, use_playwright: bool = True):
        self.use_playwright = use_playwright
        self.scraper = None

    def _init_scraper(self):
        """初始化爬虫"""
        if self.scraper:
            return True

        try:
            from scraper.ozon_scraper import OzonScraper
            self.scraper = OzonScraper()
            return self.scraper.init_browser()
        except ImportError as e:
            logger.error(f"爬虫模块导入失败: {e}")
            return False
        except Exception as e:
            logger.error(f"爬虫初始化失败: {e}")
            return False

    def _close_scraper(self):
        """关闭爬虫"""
        if self.scraper:
            self.scraper.close_browser()
            self.scraper = None

    async def search_competitors(
        self,
        keyword: str,
        keyword_cn: str = "",
        max_products: int = 20,
    ) -> CompetitorAnalysis:
        """
        搜索竞品并分析

        Args:
            keyword: 俄文关键词
            keyword_cn: 中文关键词
            max_products: 最大采集数量

        Returns:
            CompetitorAnalysis: 竞品分析结果
        """
        result = CompetitorAnalysis(
            keyword=keyword,
            keyword_cn=keyword_cn,
            analyzed_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
        )

        try:
            # 方法1: 尝试使用Playwright MCP爬虫
            try:
                from app.services.ozon_mcp_scraper import OzonMCPScraper
                logger.info("使用Playwright MCP爬虫...")

                mcp_scraper = OzonMCPScraper()
                try:
                    mcp_result = await mcp_scraper.scrape(keyword, keyword_cn, max_products)

                    # 转换数据格式
                    result.competitor_count = mcp_result.competitor_count
                    result.avg_price_rub = mcp_result.avg_price_rub
                    result.median_price_rub = mcp_result.median_price_rub
                    result.min_price_rub = mcp_result.min_price_rub
                    result.max_price_rub = mcp_result.max_price_rub
                    result.avg_rating = mcp_result.avg_rating
                    result.avg_reviews = mcp_result.avg_reviews
                    result.avg_sales = mcp_result.avg_sales
                    result.competition_level = mcp_result.competition_level
                    result.competitors = mcp_result.competitors
                    result.top_sellers = mcp_result.top_sellers
                    result.data_source = mcp_result.data_source
                    result.data_quality_warnings = mcp_result.data_quality_warnings

                    if mcp_result.data_quality_warnings:
                        for w in mcp_result.data_quality_warnings:
                            logger.warning(f"[MCP数据质量] {w}")

                    logger.info(f"MCP爬虫成功: {result.competitor_count}个竞品, 均价{result.avg_price_rub:.0f}₽")
                    return result

                finally:
                    mcp_scraper.close()

            except ImportError:
                logger.warning("MCP爬虫模块未找到")
            except Exception as e:
                logger.warning(f"MCP爬虫失败: {e}")

            # 方法2: 尝试使用本地Playwright爬虫
            if not self._init_scraper():
                logger.error("Ozon爬虫不可用，无法获取竞品数据")
                return self._get_empty_analysis(keyword, keyword_cn, "爬虫初始化失败")

            # 抓取竞品数据
            scrape_result = self.scraper.scrape_category(keyword, keyword_cn, max_products)

            if not scrape_result or "error" in scrape_result:
                logger.warning(f"抓取失败，尝试直接抓取: {scrape_result.get('error', 'unknown')}")

                # 备选方案：直接使用scraper的页面抓取
                try:
                    from urllib.parse import quote

                    search_url = f"https://www.ozon.ru/search/?text={quote(keyword)}"
                    self.scraper.page.goto(search_url, timeout=30000, wait_until='networkidle')
                    time.sleep(3)

                    # 从页面提取价格和商品链接
                    page_data = self.scraper.page.evaluate('''
                        () => {
                            const seen = new Set();
                            const products = [];
                            const prices = [];

                            // 获取商品链接和价格
                            document.querySelectorAll('a[href*="/product/"]').forEach(a => {
                                const href = a.getAttribute('href') || '';
                                const m = href.match(/-(\\d+)/);
                                if (!m || seen.has(m[1])) return;
                                seen.add(m[1]);

                                // 获取价格
                                let price = 0;
                                const parent = a.closest('[class*="widget"]') || a.closest('[class*="product"]') || a.parentElement;
                                if (parent) {
                                    const text = parent.textContent || '';
                                    const priceMatch = text.match(/(\\d{2,4})\\s*₽/);
                                    if (priceMatch) price = parseInt(priceMatch[1]);
                                }

                                if (price > 0) {
                                    prices.push(price);
                                    products.push({
                                        pid: m[1],
                                        href: href.split('?')[0],
                                        price: price
                                    });
                                }
                            });

                            // 获取页面可见价格
                            document.querySelectorAll('span').forEach(s => {
                                const text = s.textContent?.trim() || '';
                                const match = text.match(/^(\\d{2,4})\\s*₽/);
                                if (match) {
                                    const price = parseInt(match[1]);
                                    if (price > 100 && price < 100000) {
                                        prices.push(price);
                                    }
                                }
                            });

                            return {
                                products: products.slice(0, 20),
                                prices: [...new Set(prices)]
                            };
                        }
                    ''')

                    prices = page_data.get('prices', [])
                    product_links = page_data.get('products', [])

                    if prices:
                        result.competitor_count = len(prices)
                        result.min_price_rub = min(prices)
                        result.max_price_rub = max(prices)
                        result.avg_price_rub = sum(prices) / len(prices)
                        result.median_price_rub = sorted(prices)[len(prices)//2]

                        # 竞争度评估
                        if result.competitor_count > 50:
                            result.competition_level = "high"
                        elif result.competitor_count > 20:
                            result.competition_level = "medium"
                        else:
                            result.competition_level = "low"

                        # 获取TOP竞品详情（评分/评论数）
                        await self._enrich_top_competitors(result, product_links)

                        logger.info(f"竞品分析完成: {keyword}, {result.competitor_count}个竞品, 均价{result.avg_price_rub:.0f}₽")
                        return result

                except Exception as e2:
                    logger.error(f"备选抓取也失败: {e2}")
                    return self._get_empty_analysis(keyword, keyword_cn, f"抓取失败: {e2}")

            # 解析竞品列表
            competitors = []
            for item in scrape_result.get("items", []):
                comp = CompetitorProduct(
                    product_id=item.get("product_id", ""),
                    title=item.get("title", ""),
                    price_rub=item.get("price_rub", 0),
                    original_price_rub=0,
                    image_url=item.get("image_url", ""),
                    product_url=item.get("url", ""),
                )
                competitors.append(comp)

            result.competitors = competitors
            result.competitor_count = len(competitors)

            # 计算统计数据
            prices = [c.price_rub for c in competitors if c.price_rub > 0]
            if prices:
                result.min_price_rub = min(prices)
                result.max_price_rub = max(prices)
                result.avg_price_rub = sum(prices) / len(prices)
                result.median_price_rub = sorted(prices)[len(prices) // 2]

            # 判断竞争度
            if result.competitor_count < self.LOW_COMPETITION:
                result.competition_level = "low"
            elif result.competitor_count < self.MEDIUM_COMPETITION:
                result.competition_level = "medium"
            else:
                result.competition_level = "high"

            logger.info(f"竞品分析完成: {keyword}, {result.competitor_count}个竞品, 均价{result.avg_price_rub:.0f}₽")

        except Exception as e:
            logger.error(f"竞品分析异常: {e}")
            return self._get_empty_analysis(keyword, keyword_cn, f"异常: {e}")

        finally:
            pass

        return result

    async def _enrich_top_competitors(self, result: CompetitorAnalysis, product_links: List[dict]):
        """
        获取TOP竞品的详细信息（评分、评论数、销量估算）

        优化：并发访问详情页，减少总耗时
        """
        top_products = product_links[:5]  # 只取前5个，减少请求时间
        top_sellers_data = []

        ratings = []
        review_counts = []
        sales_estimates = []

        # 并发访问详情页
        async def fetch_detail(p: dict) -> Optional[dict]:
            """单个商品详情获取"""
            try:
                href = p.get('href', '')
                if not href:
                    return None

                full_url = 'https://www.ozon.ru' + href
                self.scraper.page.goto(full_url, timeout=15000, wait_until='domcontentloaded')
                time.sleep(1.0)  # 减少等待时间

                # 从详情页提取数据
                detail = self.scraper.page.evaluate('''
                    () => {
                        const r = {
                            rating: 0,
                            reviews: 0,
                            seller: '',
                            sales_estimate: 0
                        };

                        // 评分 - 多种选择器
                        const ratingSelectors = [
                            '[data-widget="webRating"] span',
                            '[class*="rating"] span',
                            '[class*="stars"]',
                            'svg[class*="rating"]',
                        ];

                        for (const sel of ratingSelectors) {
                            const el = document.querySelector(sel);
                            if (el) {
                                const text = el.textContent || '';
                                const match = text.match(/(\\d[.,]\\d)/);
                                if (match) {
                                    r.rating = parseFloat(match[1].replace(',', '.'));
                                    break;
                                }
                            }
                        }

                        // 如果没找到，尝试从SVG获取
                        if (r.rating === 0) {
                            const svgEl = document.querySelector('[class*="rating"] svg');
                            if (svgEl) {
                                const style = svgEl.getAttribute('style') || '';
                                const widthMatch = style.match(/width:\\s*(\\d+)%/);
                                if (widthMatch) {
                                    r.rating = Math.round((parseInt(widthMatch[1]) / 100) * 5 * 10) / 10;
                                }
                            }
                        }

                        // 评论数
                        const reviewSelectors = [
                            '[data-widget="webComments"] a',
                            '[class*="reviews"]',
                            'a[href*="reviews"]',
                        ];

                        for (const sel of reviewSelectors) {
                            const el = document.querySelector(sel);
                            if (el) {
                                const text = el.textContent || '';
                                const match = text.match(/(\\d[\\d\\s]*)\\s*(отзыв|review|отзыва)/i);
                                if (match) {
                                    r.reviews = parseInt(match[1].replace(/\\s/g, ''));
                                    break;
                                }
                            }
                        }

                        // 卖家名称
                        const sellerEl = document.querySelector('[data-widget="webSeller"] a, [class*="seller"] a, a[href*="/seller/"]');
                        if (sellerEl) {
                            r.seller = sellerEl.textContent.trim().substring(0, 50);
                        }

                        // 销量估算 - 修正版
                        // 月销量 ≈ 总评论数 / 上架月数 / 评论率
                        // 假设平均上架12个月，评论率3%
                        if (r.reviews > 0) {
                            const avgMonthlyReviews = r.reviews / 12;  // 假设上架12个月
                            r.sales_estimate = Math.round(avgMonthlyReviews / 0.03);
                        }

                        return r;
                    }
                ''')

                return {
                    'product': p,
                    'detail': detail,
                }

            except Exception as e:
                logger.debug(f"获取商品详情失败: {e}")
                return None

        # 由于Playwright单页面限制，改为批量处理但减少等待
        # 注意：Playwright单浏览器实例不支持真正并发，但可以减少等待时间
        for p in top_products:
            try:
                fetch_result = await fetch_detail(p)
                if fetch_result and fetch_result.get('detail'):
                    detail = fetch_result['detail']
                    ratings.append(detail.get('rating', 0) or 0)
                    review_counts.append(detail.get('reviews', 0) or 0)
                    sales_estimates.append(detail.get('sales_estimate', 0) or 0)

                    top_sellers_data.append({
                        'title': p.get('title', '')[:50],
                        'price': p.get('price', 0),
                        'rating': detail.get('rating', 0) or 0,
                        'reviews': detail.get('reviews', 0) or 0,
                        'seller': detail.get('seller', ''),
                        'sales_estimate': detail.get('sales_estimate', 0) or 0,
                        'href': p.get('href', ''),
                    })

            except Exception as e:
                logger.debug(f"获取商品详情失败: {e}")
                continue

        # 计算平均值
        if ratings:
            result.avg_rating = round(sum(r for r in ratings if r > 0) / len([r for r in ratings if r > 0]), 1) if any(r > 0 for r in ratings) else 0

        if review_counts:
            result.avg_reviews = int(sum(c for c in review_counts if c > 0) / len([c for c in review_counts if c > 0])) if any(c > 0 for c in review_counts) else 0

        if sales_estimates:
            result.avg_sales = int(sum(s for s in sales_estimates if s > 0) / len([s for s in sales_estimates if s > 0])) if any(s > 0 for s in sales_estimates) else 0

        result.top_sellers = top_sellers_data

        # 计算市场集中度（TOP3销量占比）- 修正版
        # 需要TOP3的实际销量，不是平均值
        if sales_estimates and len(sales_estimates) >= 3:
            sorted_sales = sorted([s for s in sales_estimates if s > 0], reverse=True)
            if sorted_sales:
                top3_sales = sum(sorted_sales[:3])
                total_sales = sum(sorted_sales)
                if total_sales > 0:
                    result.market_concentration = round(top3_sales / total_sales * 100, 1)
                else:
                    result.market_concentration = 0
            else:
                result.market_concentration = 0

    def _get_empty_analysis(self, keyword: str, keyword_cn: str, reason: str = "") -> CompetitorAnalysis:
        """
        返回空竞品数据（采集不可用时）

        明确标记数据不可用，不生成假数据欺骗用户
        """
        warning = f"Ozon 竞品数据采集不可用: {reason}" if reason else "Ozon 竞品数据采集不可用"
        logger.error(warning)

        return CompetitorAnalysis(
            keyword=keyword,
            keyword_cn=keyword_cn,
            competitor_count=0,
            avg_price_rub=0,
            median_price_rub=0,
            min_price_rub=0,
            max_price_rub=0,
            avg_rating=0,
            avg_reviews=0,
            avg_sales=0,
            competition_level="unknown",
            market_concentration=0,
            data_source="unavailable",
            analyzed_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
            data_quality_warnings=[warning],
        )

    async def get_market_price_range(
        self,
        keyword: str,
        category: str = "",
    ) -> Dict:
        """
        获取市场价格区间

        Returns:
            {
                "min_price": float,
                "max_price": float,
                "avg_price": float,
                "recommended_price": float,  # 建议定价
            }
        """
        result = await self.search_competitors(keyword, category)

        if result.competitor_count == 0:
            return {
                "min_price": 0,
                "max_price": 0,
                "avg_price": 0,
                "recommended_price": 0,
            }

        # 建议定价 = 市场均价 * 0.9 (略低于均价)
        recommended = result.avg_price_rub * 0.9

        return {
            "min_price": result.min_price_rub,
            "max_price": result.max_price_rub,
            "avg_price": result.avg_price_rub,
            "median_price": result.median_price_rub,
            "recommended_price": round(recommended, 0),
            "competitor_count": result.competitor_count,
            "competition_level": result.competition_level,
        }

    def close(self):
        """关闭服务"""
        self._close_scraper()


# ============================================================
# 快速函数
# ============================================================

async def quick_competitor_analysis(
    keyword: str,
    keyword_cn: str = "",
    max_products: int = 10,
) -> CompetitorAnalysis:
    """
    快速竞品分析

    示例:
        result = await quick_competitor_analysis("когтеточка", "猫抓板")
        print(f"市场均价: {result.avg_price_rub}₽")
    """
    service = OzonCompetitorService()
    try:
        return await service.search_competitors(keyword, keyword_cn, max_products)
    finally:
        service.close()


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    import asyncio

    async def test():
        print("=" * 60)
        print("Ozon竞品采集测试")
        print("=" * 60)

        result = await quick_competitor_analysis("когтеточка", "猫抓板", max_products=5)

        print(f"\n关键词: {result.keyword} ({result.keyword_cn})")
        print(f"竞品数量: {result.competitor_count}")
        print(f"竞争度: {result.competition_level}")
        print(f"价格区间: {result.min_price_rub:.0f} - {result.max_price_rub:.0f}₽")
        print(f"市场均价: {result.avg_price_rub:.0f}₽")
        print(f"中位价: {result.median_price_rub:.0f}₽")

        if result.competitors:
            print(f"\n竞品列表 (前5个):")
            for i, comp in enumerate(result.competitors[:5]):
                print(f"  [{i+1}] {comp.price_rub:.0f}₽ - {comp.title[:40]}...")

        print("\n" + "=" * 60)

    asyncio.run(test())
