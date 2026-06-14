# -*- coding: utf-8 -*-
"""
竞品采集服务 - 统一入口

整合多种爬虫策略，提供统一接口
支持缓存、降级、并发优化
"""
import asyncio
import logging
from typing import List, Optional
from datetime import datetime

from app.models.competitor import (
    CompetitorProduct,
    CompetitorAnalysis,
    CompetitionLevel,
    DataSource,
)
from app.services.competitor_analytics import (
    analyze_competitors,
    CompetitorCache,
    estimate_monthly_sales,
)

logger = logging.getLogger("services.competitor_service")


class CompetitorService:
    """
    竞品采集服务 - 统一入口

    使用方法:
        service = CompetitorService()
        result = await service.search("когтеточка", "猫抓板")
        print(f"市场均价: {result.avg_price_rub}₽")
        print(f"蓝海评分: {result.blue_ocean_score}")
    """

    def __init__(self, use_cache: bool = True):
        self.use_cache = use_cache
        self.cache = CompetitorCache() if use_cache else None
        self._ai_scraper = None
        self._mcp_scraper = None

    async def search(
        self,
        keyword: str,
        keyword_cn: str = "",
        max_products: int = 20,
        force_refresh: bool = False,
        category: str = "default",
        with_search_volume: bool = True,
    ) -> CompetitorAnalysis:
        """
        搜索竞品并分析

        Args:
            keyword: 俄文关键词
            keyword_cn: 中文关键词
            max_products: 最大采集数量
            force_refresh: 强制刷新（忽略缓存）
            category: 品类（用于缓存TTL）
            with_search_volume: 是否获取搜索量（用于蓝海评分）

        Returns:
            CompetitorAnalysis 分析结果
        """
        # 1. 检查缓存
        if self.use_cache and not force_refresh:
            cached = self.cache.get(keyword, category)
            if cached:
                return cached

        # 2. 获取搜索量（并行）- 跳过以避免 OAuth 问题
        search_volume = 0
        # if with_search_volume:
        #     try:
        #         from app.services.keyword_researcher import KeywordResearcher
        #         researcher = KeywordResearcher()
        #         kw_result = await researcher.research(keyword, category=category)
        #         if kw_result and kw_result.keywords:
        #             # 取搜索量最高的关键词
        #             best_kw = max(kw_result.keywords, key=lambda x: x.search_volume or 0)
        #             search_volume = best_kw.search_volume or 0
        #             logger.info(f"搜索量: {keyword} -> {search_volume}")
        #     except Exception as e:
        #         logger.debug(f"获取搜索量失败: {e}")

        # 3. 尝试多种采集方式
        competitors = []
        data_source = DataSource.UNAVAILABLE
        keyword_ru_used = keyword  # 实际用于搜索的俄语关键词

        # 方式1: AI爬虫（CDP操作本地Chrome）
        try:
            competitors, data_source, keyword_ru_used = await self._scrape_with_ai(keyword, max_products)
            if competitors:
                logger.info(f"AI爬虫成功: {len(competitors)}个竞品, 使用关键词: {keyword_ru_used}")
        except Exception as e:
            logger.warning(f"AI爬虫失败: {e}")

        # 方式2: MCP爬虫（备选）
        if not competitors:
            try:
                competitors, data_source, kw_used = await self._scrape_with_mcp(keyword, keyword_cn, max_products)
                if competitors:
                    if kw_used:
                        keyword_ru_used = kw_used
                    logger.info(f"MCP爬虫成功: {len(competitors)}个竞品")
            except Exception as e:
                logger.warning(f"MCP爬虫失败: {e}")

        # 方式3: 本地Playwright（最后备选）
        if not competitors:
            try:
                competitors, data_source, kw_used = await self._scrape_with_playwright(keyword, keyword_cn, max_products)
                if competitors:
                    if kw_used:
                        keyword_ru_used = kw_used
                    logger.info(f"Playwright爬虫成功: {len(competitors)}个竞品")
            except Exception as e:
                logger.warning(f"Playwright爬虫失败: {e}")

        # 4. 分析数据 - 使用翻译后的俄语关键词
        result = analyze_competitors(
            competitors=competitors,
            keyword=keyword_ru_used or keyword,  # 使用实际用于搜索的关键词
            keyword_cn=keyword_cn,
            search_volume=search_volume,
            data_source=data_source,
        )

        # 5. 缓存结果
        if self.use_cache and result.is_data_available:
            self.cache.set(keyword, result)

        # 6. 保存历史记录
        if result.is_data_available:
            try:
                from app.services.competitor_history_service import save_competitor_analysis
                save_competitor_analysis(result)
            except Exception as e:
                logger.debug(f"保存历史记录失败: {e}")

        return result

    async def _scrape_with_ai(self, keyword: str, max_products: int) -> tuple:
        """
        使用AI爬虫（CDP操作本地Chrome）

        Returns:
            (competitors_list, data_source, keyword_ru_used)
        """
        try:
            from app.services.ozon_ai_scraper import search_ozon_competitors

            result = await search_ozon_competitors(
                keyword_ru=keyword,
                max_products=max_products,
            )

            if result.get("success") and result.get("competitors"):
                competitors = []
                for i, c in enumerate(result["competitors"]):
                    comp = CompetitorProduct(
                        product_id=str(i),
                        title=c.get("title", "")[:100],
                        price_rub=c.get("price_rub", 0),
                        product_url=c.get("product_url", ""),
                    )
                    competitors.append(comp)

                # 返回翻译后实际使用的俄语关键词
                keyword_ru_used = result.get("keyword_ru_used", keyword)
                return competitors, DataSource.PLAYWRIGHT_CDP, keyword_ru_used

        except ImportError:
            logger.debug("AI爬虫模块未安装")
        except Exception as e:
            logger.debug(f"AI爬虫异常: {e}")

        return [], DataSource.UNAVAILABLE, None

    async def _scrape_with_mcp(self, keyword: str, keyword_cn: str, max_products: int) -> tuple:
        """
        使用MCP爬虫

        Returns:
            (competitors_list, data_source, keyword_ru_used)
        """
        try:
            from app.services.ozon_mcp_scraper import OzonMCPScraper

            scraper = OzonMCPScraper()
            try:
                result = await scraper.scrape(keyword, keyword_cn, max_products)

                if result.competitor_count > 0:
                    competitors = []
                    for c in result.competitors:
                        comp = CompetitorProduct(
                            product_id=c.product_id,
                            title=c.title,
                            price_rub=c.price_rub,
                            rating=c.rating,
                            review_count=c.review_count,
                            seller_name=c.seller_name,
                            product_url=c.product_url,
                        )
                        # 重新估算销量
                        comp.sales_estimate = estimate_monthly_sales(comp)
                        competitors.append(comp)

                    # MCP 爬虫不处理翻译，返回 None 表示无翻译
                    return competitors, DataSource.PLAYWRIGHT_MCP, None

            finally:
                scraper.close()

        except ImportError:
            logger.debug("MCP爬虫模块未安装")
        except Exception as e:
            logger.debug(f"MCP爬虫异常: {e}")

        return [], DataSource.UNAVAILABLE, None

    async def _scrape_with_playwright(self, keyword: str, keyword_cn: str, max_products: int) -> tuple:
        """
        使用本地Playwright爬虫

        Returns:
            (competitors_list, data_source, keyword_ru_used)
        """
        try:
            from app.services.ozon_competitor import OzonCompetitorService

            service = OzonCompetitorService()
            try:
                result = await service.search_competitors(keyword, keyword_cn, max_products)

                if result.competitor_count > 0:
                    competitors = []
                    for c in result.competitors:
                        comp = CompetitorProduct(
                            product_id=c.product_id,
                            title=c.title,
                            price_rub=c.price_rub,
                            rating=c.rating,
                            review_count=c.review_count,
                            seller_name=c.seller_name,
                            product_url=c.product_url,
                        )
                        # 重新估算销量
                        comp.sales_estimate = estimate_monthly_sales(comp)
                        competitors.append(comp)

                    # Playwright 本地爬虫不处理翻译，返回 None 表示无翻译
                    return competitors, DataSource.PLAYWRIGHT_LOCAL, None

            finally:
                service.close()

        except ImportError:
            logger.debug("Playwright爬虫模块未安装")
        except Exception as e:
            logger.debug(f"Playwright爬虫异常: {e}")

        return [], DataSource.UNAVAILABLE, None

    async def get_price_recommendation(
        self,
        keyword: str,
        your_cost_rub: float,
        target_margin: float = 0.15,
        keyword_cn: str = "",
    ) -> dict:
        """
        获取定价建议

        Args:
            keyword: 关键词
            your_cost_rub: 你的成本（卢布）
            target_margin: 目标利润率
            keyword_cn: 中文关键词

        Returns:
            {
                "analysis": CompetitorAnalysis,
                "pricing": PriceRecommendation,
            }
        """
        from app.services.competitor_analytics import get_price_recommendation

        # 获取竞品分析
        analysis = await self.search(keyword, keyword_cn)

        if not analysis.is_data_available:
            return {
                "analysis": analysis,
                "pricing": None,
                "error": "竞品数据不可用",
            }

        # 计算定价建议
        pricing = get_price_recommendation(
            your_cost_rub=your_cost_rub,
            target_margin=target_margin,
            market_median=analysis.median_price_rub,
            market_avg=analysis.avg_price_rub,
            market_min=analysis.min_price_rub,
            blue_ocean_score=analysis.blue_ocean_score,
            competitor_count=analysis.competitor_count,
        )

        return {
            "analysis": analysis,
            "pricing": pricing,
        }

    def clear_cache(self, keyword: str = None):
        """清除缓存"""
        if self.cache:
            self.cache.clear(keyword)


# ============================================================
# 快速函数
# ============================================================

async def quick_competitor_analysis(
    keyword: str,
    keyword_cn: str = "",
    max_products: int = 15,
) -> CompetitorAnalysis:
    """
    快速竞品分析

    示例:
        result = await quick_competitor_analysis("когтеточка", "猫抓板")
        print(f"市场均价: {result.avg_price_rub}₽")
        print(f"蓝海评分: {result.blue_ocean_score}")
    """
    service = CompetitorService()
    return await service.search(keyword, keyword_cn, max_products)


async def quick_price_recommendation(
    keyword: str,
    your_cost_rub: float,
    target_margin: float = 0.15,
) -> dict:
    """
    快速定价建议

    示例:
        result = await quick_price_recommendation("когтеточка", cost_rub=500, target_margin=0.2)
        print(f"建议售价: {result['pricing'].recommended}₽")
    """
    service = CompetitorService()
    return await service.get_price_recommendation(keyword, your_cost_rub, target_margin)


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    import asyncio

    async def test():
        print("=" * 60)
        print("竞品采集服务测试")
        print("=" * 60)

        result = await quick_competitor_analysis("когтеточка", "猫抓板", max_products=10)

        print(f"\n关键词: {result.keyword} ({result.keyword_cn})")
        print(f"竞品数量: {result.competitor_count}")
        print(f"竞争度: {result.competition_level}")
        print(f"数据来源: {result.data_source}")
        print(f"价格区间: {result.min_price_rub:.0f} - {result.max_price_rub:.0f}₽")
        print(f"市场均价: {result.avg_price_rub:.0f}₽")
        print(f"中位价: {result.median_price_rub:.0f}₽")
        print(f"蓝海评分: {result.blue_ocean_score}")
        print(f"TOP3集中度: {result.top3_sales_share}%")
        print(f"建议: {result.recommendation}")

        if result.competitors:
            print(f"\n竞品列表 (前5个):")
            for i, comp in enumerate(result.competitors[:5]):
                print(f"  [{i+1}] {comp.price_rub:.0f}₽ - {comp.title[:40]}...")

        print("\n" + "=" * 60)

    asyncio.run(test())
