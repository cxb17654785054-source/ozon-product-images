# -*- coding: utf-8 -*-
"""
关键词研究服务
=====================================
半自动选品系统 - 关键词优化模块

功能:
1. MiniMax 生成关键词候选 (25-30个)
2. Ozon 搜索查询 API 验证 (Level 1 - 推荐)
3. Yandex Wordstat 验证搜索量 (Level 2 - 补充)
4. Topvisor API 验证搜索量 (Level 3 - 补充)
5. 综合评分排序 → Top 10输出

数据源优先级:
  Level 1: Ozon 搜索查询 API (推荐，有转化数据)
  Level 2: Yandex Wordstat API (补充，有搜索量)
  Level 3: Topvisor API (补充，有搜索量)
  Level 4: Yandex Suggest (验证关键词有效性)
  Level 5: 规则评分 (最终降级)

关键词验证流程:
  ┌─ AI生成候选 ─→ Ozon搜索查询验证 ─→ Yandex搜索量验证 ─→ 排序输出
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from dataclasses import dataclass, field
from typing import Dict, List, Optional
from datetime import datetime
import logging
import asyncio
import json

logger = logging.getLogger("services.keyword_researcher")


@dataclass
class KeywordData:
    """单个关键词的完整数据"""
    keyword: str                           # 俄语关键词
    keyword_type: str = "main"             # main|attribute|scenario|synonym|longtail
    relevance: str = "medium"              # high|medium|low (AI评估)
    search_volume: int = 0                 # 月搜索量 (Yandex Wordstat)
    competition_count: int = 0             # Ozon搜索结果数
    competition_level: str = "unknown"     # low|medium|high
    trend: str = "stable"                  # rising|stable|falling
    score: float = 0.0                     # 综合评分 0-100
    confidence: str = "low"                # high|medium|low
    source: str = "rule_based"             # ozon_api|wordstat_api|topvisor|yandex_estimate|rule_based

    # Ozon 搜索查询数据 (Level 1 专属)
    ozon_search_count: int = 0             # Ozon 搜索热度
    ozon_orders: int = 0                   # 订单数
    ozon_revenue: int = 0                  # 销售额 (卢布)
    ozon_seller_count: int = 0             # 竞争者数量
    ozon_conversion_rate: float = 0.0      # 转化率 (%)
    ozon_avg_price: int = 0                # 平均客单价
    ozon_add_to_cart_rate: float = 0.0     # 加购率 (%)
    ozon_no_action_rate: float = 0.0       # 无操作率 (%)
    opportunity_score: float = 0.0         # Ozon 机会评分 (0-100)


@dataclass
class KeywordResearchResult:
    """关键词研究结果"""
    candidates_generated: int = 0
    keywords: List[KeywordData] = field(default_factory=list)
    search_volume_source: str = "none"     # wordstat_api|yandex_estimate|rule_based
    generated_at: str = ""


class KeywordResearcher:
    """
    关键词研究者

    用法:
        researcher = KeywordResearcher()
        result = await researcher.research(
            product_name="宠物自动饮水机 静音水泵",
            category="宠物用品",
            competitor_titles=["Автоматическая поилка для кошек"],
        )
        for kw in result.keywords:
            print(f"{kw.keyword}: 搜索量={kw.search_volume}, 竞争度={kw.competition_level}")
    """

    # 竞争度阈值
    COMPETITION_LOW = 500      # <500个结果 = 低竞争
    COMPETITION_MEDIUM = 2000  # 500-2000 = 中等
    # >2000 = 高竞争

    # 搜索量阈值
    VOLUME_HIGH = 5000      # >5000 = 高搜索量
    VOLUME_MEDIUM = 1000    # 1000-5000 = 中等
    # <1000 = 低搜索量

    def __init__(self):
        self.yandex_oauth = None
        self.yandex_connector = None
        self.minimax = None
        self.ozon_search_client = None

    def _get_ozon_search_client(self):
        """懒加载 Ozon 搜索查询客户端"""
        if self.ozon_search_client is None:
            from app.services.ozon_search_query import OzonSearchQueryClient
            self.ozon_search_client = OzonSearchQueryClient()
        return self.ozon_search_client

    def _get_minimax(self):
        """懒加载 MiniMax 客户端"""
        if self.minimax is None:
            from app.services.minimax_client import minimax_client
            self.minimax = minimax_client
        return self.minimax

    def _get_yandex_oauth(self):
        """懒加载 Yandex OAuth (有credentials才初始化)"""
        if self.yandex_oauth is None:
            from app.config import settings
            if settings.yandex_client_id and settings.yandex_client_secret:
                from data.connectors.yandex_oauth import YandexOAuth
                self.yandex_oauth = YandexOAuth()
        return self.yandex_oauth

    def _get_yandex_connector(self):
        """懒加载 Yandex Connector (带crdentials检查，避免无效log)"""
        if self.yandex_connector is None:
            from app.config import settings
            if not settings.yandex_client_id:
                logger.info("Yandex 未配置凭据，关键词搜索量将使用规则估算")
                return None
            from data.connectors.yandex_connector import YandexConnector
            self.yandex_connector = YandexConnector()
        return self.yandex_connector

    async def research(
        self,
        product_name: str,
        category: str = "",
        features: List[str] = None,
        competitor_titles: List[str] = None,
    ) -> KeywordResearchResult:
        """
        完整关键词研究流程

        1. MiniMax生成候选
        2. Yandex Wordstat验证搜索量 (有token) / 估算 (无token)
        3. 检查Ozon竞争度
        4. 排序 → Top 10
        """
        result = KeywordResearchResult(
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
        )

        # ── Step 1: MiniMax 生成候选关键词 ──
        try:
            mm = self._get_minimax()
            candidates = await mm.generate_keyword_candidates(
                product_name=product_name,
                category=category,
                features=features,
                competitor_titles=competitor_titles,
            )
            logger.info(f"MiniMax生成 {len(candidates)} 个关键词候选")
        except Exception as e:
            logger.warning(f"MiniMax关键词生成失败: {e}")
            candidates = self._rule_based_candidates(product_name, category, competitor_titles)

        result.candidates_generated = len(candidates)

        # 如果候选太少，用规则补充
        if len(candidates) < 10:
            candidates += self._rule_based_candidates(product_name, category, competitor_titles)
            # 去重
            seen = set()
            deduped = []
            for c in candidates:
                kw = c.get("keyword", "").lower().strip()
                if kw and kw not in seen:
                    seen.add(kw)
                    deduped.append(c)
            candidates = deduped

        if not candidates:
            logger.warning("无任何关键词候选，返回空结果")
            return result

        # ── Step 2: 验证搜索量 (多层降级) ──
        # Level 1: Ozon 搜索查询 API (推荐 - 有转化数据)
        validated = await self._validate_with_ozon_api(candidates)
        if validated:
            result.search_volume_source = "ozon_api"
        else:
            # Level 2: Yandex Wordstat API (需要OAuth token + Direct审批通过)
            validated = await self._validate_with_wordstat(candidates)
            if validated:
                result.search_volume_source = "wordstat_api"
            else:
                # Level 3: Topvisor API (需要用户注册 topvisor.com)
                validated = await self._validate_with_topvisor(candidates)
                if validated:
                    result.search_volume_source = "topvisor"
                else:
                    # Level 4: YandexConnector 估算
                    validated = await self._validate_with_estimator(candidates)
                    result.search_volume_source = "yandex_estimate"
                    if not validated:
                        # Level 5: 规则评分 (最终降级)
                        validated = self._validate_with_rules(candidates)
                        result.search_volume_source = "rule_based"

        # ── Step 3: 检查Ozon竞争度 ──
        validated = await self._check_ozon_competition(validated)

        # ── Step 4: 排序筛选 ──
        ranked = self._rank_keywords(validated)

        result.keywords = ranked[:10]
        logger.info(f"关键词研究完成: {len(result.keywords)}个 (数据源={result.search_volume_source})")
        return result

    async def _validate_with_ozon_api(
        self,
        candidates: List[Dict],
    ) -> Optional[List[KeywordData]]:
        """
        Level 1: 使用 Ozon 搜索查询 API 验证关键词

        优势:
        - 直接来自 Ozon 平台，与销售数据关联
        - 包含完整转化漏斗: 搜索量、加购率、转化率、销售额
        - 包含竞争度: 卖家数量、商品数量
        - 无需额外注册/付费 (只要登录卖家后台)

        需要:
        - Ozon Seller 后台登录状态的 cookies
        - 通过 CDP 从浏览器获取或手动配置
        """
        client = self._get_ozon_search_client()
        if client is None:
            logger.debug("Ozon 搜索查询客户端不可用")
            return None

        # 检查是否已设置 cookies
        if not client.cookies:
            # 尝试从浏览器获取 cookies
            try:
                cookies = await self._get_ozon_cookies_from_browser()
                if cookies:
                    client.set_cookies_from_dict(cookies)
                    logger.info(f"从浏览器获取 {len(cookies)} 个 Ozon cookies")
                else:
                    logger.info("无法从浏览器获取 Ozon cookies，跳过 Ozon API 验证")
                    return None
            except Exception as e:
                logger.warning(f"获取 Ozon cookies 失败: {e}")
                return None

        try:
            results = []
            keywords = [c.get("keyword", "") for c in candidates if c.get("keyword")]

            # 批量搜索关键词
            for kw in keywords[:30]:  # 限制30个关键词避免超时
                try:
                    # 搜索该关键词在 Ozon 平台的数据
                    ozon_queries = await client.search_by_keyword(
                        keyword=kw,
                        limit=10,
                        period="days_7",
                    )

                    if ozon_queries:
                        # 找到精确匹配或最相关的结果
                        best_match = self._find_best_ozon_match(ozon_queries, kw)
                        if best_match:
                            kd = self._ozon_query_to_keyword(best_match, kw, candidates)
                            results.append(kd)
                        else:
                            # 未找到精确匹配，使用第一个结果估算
                            kd = self._ozon_query_to_keyword(ozon_queries[0], kw, candidates, exact_match=False)
                            results.append(kd)
                    else:
                        # Ozon 上无此关键词数据
                        results.append(self._candidate_to_keyword(
                            candidates[keywords.index(kw)],
                            search_volume=0,
                            source="ozon_api_no_data",
                        ))

                    await asyncio.sleep(0.3)  # 避免请求过快

                except Exception as e:
                    logger.debug(f"Ozon API 查询 [{kw}] 失败: {e}")
                    results.append(self._candidate_to_keyword(
                        candidates[keywords.index(kw)] if kw in keywords else {},
                        search_volume=0,
                        source="ozon_api_failed",
                    ))

            # 检查是否有有效数据
            valid_count = sum(1 for r in results if r.ozon_search_count > 0)
            if valid_count > 0:
                logger.info(f"Ozon API 验证成功: {valid_count}/{len(results)} 个关键词有数据")
                await client.close()
                return results

            await client.close()
            return None

        except Exception as e:
            logger.warning(f"Ozon API 验证失败: {e}")
            await client.close()
            return None

    async def _get_ozon_cookies_from_browser(self) -> Optional[Dict[str, str]]:
        """通过 CDP 从已登录的浏览器获取 Ozon cookies"""
        try:
            from app.services.ozon_search_query import get_cookies_from_browser_cdp
            cookies = await get_cookies_from_browser_cdp()
            return cookies
        except Exception as e:
            logger.debug(f"CDP 获取 cookies 失败: {e}")
            return None

    def _find_best_ozon_match(self, ozon_queries, keyword: str) -> Optional[Any]:
        """在 Ozon 查询结果中找到最佳匹配"""
        kw_lower = keyword.lower().strip()
        for q in ozon_queries:
            if q.query.lower().strip() == kw_lower:
                return q
        # 未找到精确匹配，找包含关键词的
        for q in ozon_queries:
            if kw_lower in q.query.lower() or q.query.lower() in kw_lower:
                return q
        return None

    def _ozon_query_to_keyword(
        self,
        ozon_query: Any,
        keyword: str,
        candidates: List[Dict],
        exact_match: bool = True,
    ) -> KeywordData:
        """将 Ozon SearchQueryData 转换为 KeywordData"""
        # 找到对应的候选信息
        candidate = {}
        for c in candidates:
            if c.get("keyword", "").lower() == keyword.lower():
                candidate = c
                break

        # 计算竞争级别
        if ozon_query.seller_count < 10:
            comp_level = "low"
        elif ozon_query.seller_count < 60:
            comp_level = "medium"
        else:
            comp_level = "high"

        return KeywordData(
            keyword=keyword,
            keyword_type=candidate.get("type", "main"),
            relevance=candidate.get("relevance", "medium"),
            search_volume=ozon_query.search_count,  # 用 Ozon 搜索量替代 Yandex
            competition_count=ozon_query.seller_count,
            competition_level=comp_level,
            confidence="high" if exact_match else "medium",
            source="ozon_api",
            # Ozon 专属数据
            ozon_search_count=ozon_query.search_count,
            ozon_orders=ozon_query.orders,
            ozon_revenue=ozon_query.revenue_rub,
            ozon_seller_count=ozon_query.seller_count,
            ozon_conversion_rate=ozon_query.conversion_rate,
            ozon_avg_price=ozon_query.avg_price_rub,
            ozon_add_to_cart_rate=ozon_query.add_to_cart_rate,
            ozon_no_action_rate=ozon_query.no_action_rate,
            opportunity_score=ozon_query.opportunity_score,
        )

    async def _validate_with_wordstat(
        self,
        candidates: List[Dict],
    ) -> Optional[List[KeywordData]]:
        """
        使用 Yandex Wordstat API 验证搜索量

        需要有效的 OAuth token (wordstat:read 权限)
        权限申请: https://yandex.ru/dev/wordstat/
        """
        oauth = self._get_yandex_oauth()
        if not oauth:
            return None

        token = oauth.get_valid_token()
        if not token:
            logger.info("Yandex Wordstat 无有效token，跳过Wordstat验证")
            return None

        try:
            # Wordstat API: POST /wordstat
            # 每次最多查10个词
            import requests

            results = []
            batch_size = 10
            for i in range(0, len(candidates), batch_size):
                batch = candidates[i:i+batch_size]
                phrases = [c["keyword"] for c in batch]

                headers = {
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                }
                data = {
                    "PhraseList": phrases,
                    "GeoID": [225],  # 俄罗斯
                }

                resp = requests.post(
                    f"{oauth.WORDSTAT_API_URL}/topRequests",
                    headers=headers,
                    json=data,
                    timeout=30,
                )

                if resp.status_code == 200:
                    wordstat_data = resp.json()
                    # 解析Wordstat返回
                    for idx, phrase in enumerate(phrases):
                        kw_data = self._parse_wordstat_result(wordstat_data, phrase, batch[idx])
                        results.append(kw_data)
                else:
                    logger.warning(f"Wordstat API返回 {resp.status_code}: {resp.text[:100]}")
                    # 用估算补充
                    for c in batch:
                        results.append(self._candidate_to_keyword(
                            c, search_volume=0, source="wordstat_api_fallback"
                        ))

                # 避免限流
                if i + batch_size < len(candidates):
                    await asyncio.sleep(0.5)

            return results

        except Exception as e:
            logger.warning(f"Wordstat API调用失败: {e}")
            return None

    def _parse_wordstat_result(self, wordstat_data: dict, phrase: str, candidate: dict) -> KeywordData:
        """解析 Wordstat API 返回结果"""
        try:
            data = wordstat_data.get("data", [])
            for item in data:
                if item.get("Phrase", "").lower() == phrase.lower():
                    shows = item.get("Shows", 0) or 0
                    return KeywordData(
                        keyword=phrase,
                        keyword_type=candidate.get("type", "main"),
                        relevance=candidate.get("relevance", "medium"),
                        search_volume=shows,
                        confidence="high",
                        source="wordstat_api",
                    )
        except Exception:
            pass
        return KeywordData(
            keyword=phrase,
            keyword_type=candidate.get("type", "main"),
            relevance=candidate.get("relevance", "medium"),
            search_volume=0,
            confidence="low",
            source="wordstat_api_no_data",
        )

    async def _validate_with_estimator(
        self,
        candidates: List[Dict],
    ) -> List[KeywordData]:
        """降级: 用 YandexConnector 估算搜索趋势 (并发执行)"""
        connector = self._get_yandex_connector()
        if connector is None:
            # 无凭据，直接走规则估算
            return self._validate_with_rules(candidates)
        sem = asyncio.Semaphore(5)

        async def _estimate_one(candidate: Dict) -> KeywordData:
            kw = candidate.get("keyword", "")
            if not kw:
                return None
            async with sem:
                try:
                    # YandexConnector 是同步的，用 loop.run_in_executor 避免阻塞
                    loop = asyncio.get_event_loop()
                    trend = await loop.run_in_executor(
                        None, connector.get_search_trend, kw, ""
                    )
                    return KeywordData(
                        keyword=kw,
                        keyword_type=candidate.get("type", "main"),
                        relevance=candidate.get("relevance", "medium"),
                        search_volume=trend.get("search_count", 0),
                        trend=trend.get("trend_direction", "stable"),
                        confidence=trend.get("confidence", "low"),
                        source=trend.get("source", "yandex_estimate"),
                    )
                except Exception as e:
                    logger.debug(f"估算失败 [{kw}]: {e}")
                    return self._candidate_to_keyword(
                        candidate, search_volume=0, source="estimate_failed"
                    )

        tasks = [_estimate_one(c) for c in candidates]
        results = await asyncio.gather(*tasks)
        return [r for r in results if r is not None]

    async def _validate_with_topvisor(self, candidates: List[Dict]) -> Optional[List[KeywordData]]:
        """
        Layer 2: 通过 Topvisor API 获取 Yandex 真实搜索量

        需要用户在 topvisor.com 注册免费账号并配置 API Key
        费用: XS 套餐 $0/月 + 每词 $0.00052
        """
        from app.config import settings

        user_id = getattr(settings, "topvisor_user_id", "") or os.environ.get("TOPVISOR_USER_ID", "")
        api_key = getattr(settings, "topvisor_api_key", "") or os.environ.get("TOPVISOR_API_KEY", "")

        if not user_id or not api_key:
            logger.info("Topvisor 未配置凭据，跳过")
            return None

        try:
            from app.services.topvisor_client import TopvisorClient

            project_id = getattr(settings, "topvisor_project_id", 0) or 0
            client = TopvisorClient(user_id, api_key, project_id or None)
            keywords = [c.get("keyword", "") for c in candidates if c.get("keyword")]
            volumes = client.batch_get_volume(keywords)

            if not volumes:
                return None

            results = []
            for c in candidates:
                kw = c.get("keyword", "")
                if not kw:
                    continue
                # 查找对应搜索量
                vol = 0
                for v in volumes:
                    if v.word == kw:
                        vol = v.search_volume
                        break
                results.append(KeywordData(
                    keyword=kw,
                    keyword_type=c.get("type", "main"),
                    relevance=c.get("relevance", "medium"),
                    search_volume=vol,
                    confidence="high" if vol > 0 else "low",
                    source="topvisor",
                ))

            if any(r.search_volume > 0 for r in results):
                logger.info(f"Topvisor 获取到 {sum(1 for r in results if r.search_volume > 0)} 个关键词的真实搜索量")
                return results

            return None

        except ImportError:
            logger.debug("topvisor_client 模块不可用")
            return None
        except Exception as e:
            logger.warning(f"Topvisor 验证失败: {e}")
            return None

    async def _validate_with_cdp(self, candidates: List[Dict]) -> Optional[List[KeywordData]]:
        """
        Layer 3: 通过 Chrome CDP 桥接获取真实 Wordstat 搜索量

        需要用户 Chrome 已通过调试模式启动
        """
        try:
            from app.services.wordstat_bridge import WordstatBridge

            bridge = WordstatBridge()

            # 先检查连接
            if not bridge._connect():
                logger.info("Chrome CDP 不可用，跳过 CDP 桥接")
                return None

            results = []
            for c in candidates[:10]:  # CDP 较慢，只查前10个
                kw = c.get("keyword", "")
                if not kw:
                    continue

                result = bridge.search(kw)
                if result and result.search_volume > 0:
                    results.append(KeywordData(
                        keyword=kw,
                        keyword_type=c.get("type", "main"),
                        relevance=c.get("relevance", "medium"),
                        search_volume=result.search_volume,
                        confidence="high",
                        source="cdp_bridge",
                    ))
                else:
                    results.append(self._candidate_to_keyword(
                        c, search_volume=0, source="cdp_bridge_failed"
                    ))

            bridge.close()

            if results and any(r.search_volume > 0 for r in results):
                logger.info(f"CDP 桥接获取到 {sum(1 for r in results if r.search_volume > 0)} 个关键词的真实搜索量")
                return results

            return None

        except ImportError:
            logger.debug("wordstat_bridge 模块不可用")
            return None
        except Exception as e:
            logger.warning(f"CDP 桥接验证失败: {e}")
            return None

    def _validate_with_rules(self, candidates: List[Dict]) -> List[KeywordData]:
        """最终降级: 基于规则的评分"""
        results = []
        for c in candidates:
            kw = c.get("keyword", "")
            if not kw:
                continue
            # 规则评分: 基于关键词长度、特征
            base_vol = self._estimate_volume_by_rules(kw)
            results.append(self._candidate_to_keyword(
                c, search_volume=base_vol, source="rule_based",
                confidence="low",
            ))
        return results

    async def _check_ozon_competition(
        self,
        keywords: List[KeywordData],
    ) -> List[KeywordData]:
        """
        估算每个关键词的竞争度

        基于关键词特征做快速估算（无需外部API调用）：
        - 短词/通用词 → 高竞争
        - 长尾词/组合词 → 低竞争
        - 品类核心词 → 中等竞争
        """
        for kw_data in keywords:
            kw = kw_data.keyword.lower()
            word_count = len(kw.split())

            # 短词（1-2个词）且非品类核心词 → 高竞争
            short_generic = word_count <= 2 and len(kw) < 20
            # 品类核心词 → 中等竞争
            core_cats = ["когтеточка", "лежанка", "поилка", "миска", "чехол",
                         "наушники", "игрушка", "кормушка", "переноска",
                         "одежда", "обувь", "сумка"]
            is_core = any(c in kw for c in core_cats)
            # 长尾词（4+词）→ 低竞争
            is_long_tail = word_count >= 4 or len(kw) > 30

            if is_long_tail:
                kw_data.competition_level = "low"
                kw_data.competition_count = 200 + word_count * 50
            elif is_core:
                kw_data.competition_level = "medium"
                kw_data.competition_count = 1500 + word_count * 200
            elif short_generic:
                kw_data.competition_level = "high"
                kw_data.competition_count = 3000 + word_count * 500
            else:
                kw_data.competition_level = "medium"
                kw_data.competition_count = 800 + word_count * 100

        return keywords

    def _check_yandex_suggest(self, keywords: List[KeywordData]) -> set:
        """
        用 Yandex Suggest 验证关键词是否真实存在

        如果关键词出现在 Yandex 搜索建议中，说明是真实搜索词。
        返回出现在建议中的关键词集合。
        """
        import requests
        confirmed = set()
        try:
            for kw_data in keywords:
                kw = kw_data.keyword
                if not kw:
                    continue
                try:
                    r = requests.get(
                        f"https://suggest.yandex.net/suggest?part={kw}&uil=ru&v=4",
                        headers={"User-Agent": "Mozilla/5.0"},
                        timeout=5,
                    )
                    if r.status_code == 200:
                        suggestions = r.json()
                        if len(suggestions) >= 2 and len(suggestions[1]) > 0:
                            confirmed.add(kw.lower())
                    continue
                except Exception:
                    continue
                finally:
                    pass  # rate limit not needed for suggests
        except Exception:
            pass
        return confirmed

    def _rank_keywords(self, keywords: List[KeywordData]) -> List[KeywordData]:
        """
        综合评分排序

        评分公式 (Ozon API 数据优先):
          score = ozon_opportunity_score * 0.50   # Ozon 机会评分 (最高权重)
                + search_volume_score    * 0.20
                + relevance_score        * 0.15
                + competition_score      * 0.10
                + trend_score            * 0.05
        """
        # 检查 Yandex Suggest 确认的搜索词
        confirmed_keywords = self._check_yandex_suggest(keywords)
        if confirmed_keywords:
            logger.info(f"Yandex Suggest 确认 {len(confirmed_keywords)} 个关键词为真实搜索词")

        for kw in keywords:
            # 1. Ozon 机会评分 (0-50分) - 最高权重
            if kw.opportunity_score > 0:
                ozon_score = min(kw.opportunity_score * 0.5, 50)
            else:
                ozon_score = 0

            # 2. 搜索量评分 (0-20分)
            if kw.search_volume >= self.VOLUME_HIGH:
                vol_score = 20
            elif kw.search_volume >= self.VOLUME_MEDIUM:
                vol_score = 12 + (kw.search_volume - 1000) / 4000 * 8
            elif kw.search_volume > 0:
                vol_score = 5 + kw.search_volume / 1000 * 7
            else:
                vol_score = 2

            # 3. 相关性评分 (0-15分)
            relevance_map = {"high": 15, "medium": 9, "low": 3}
            rel_score = relevance_map.get(kw.relevance, 6)

            # 4. 竞争度评分 (0-10分) - 竞争越低分越高
            comp_map = {"low": 10, "medium": 6, "high": 2, "unknown": 5}
            comp_score = comp_map.get(kw.competition_level, 5)

            # 5. 趋势评分 (0-5分)
            trend_map = {"rising": 5, "stable": 3, "falling": 1}
            trend_score = trend_map.get(kw.trend, 2)

            # 6. Yandex Suggest 验证加分 (最高5分)
            suggest_bonus = 5 if kw.keyword.lower() in confirmed_keywords else 0
            if suggest_bonus and kw.confidence == "low":
                kw.confidence = "medium"

            kw.score = round(ozon_score + vol_score + rel_score + comp_score + trend_score + suggest_bonus, 1)

        # 按分数降序排列
        keywords.sort(key=lambda x: x.score, reverse=True)
        return keywords

    def _candidate_to_keyword(
        self,
        candidate: Dict,
        search_volume: int = 0,
        source: str = "rule_based",
        confidence: str = "medium",
    ) -> KeywordData:
        """将候选字典转为 KeywordData"""
        return KeywordData(
            keyword=candidate.get("keyword", ""),
            keyword_type=candidate.get("type", "main"),
            relevance=candidate.get("relevance", "medium"),
            search_volume=search_volume,
            confidence=confidence,
            source=source,
        )

    def _rule_based_candidates(
        self,
        product_name: str,
        category: str,
        competitor_titles: List[str] = None,
    ) -> List[Dict]:
        """规则生成候选关键词 (MiniMax不可用时的降级)"""
        candidates = []

        # 1. 从竞品标题提取词
        if competitor_titles:
            words = set()
            for t in competitor_titles[:5]:
                for w in t.split():
                    w_clean = w.strip(" ,.!?()[]{}「」『』【】")
                    if len(w_clean) > 2:
                        words.add(w_clean)
            for w in list(words)[:10]:
                candidates.append({"keyword": w, "type": "main", "relevance": "medium"})

        # 2. 从品类生成
        category_map = {
            "宠物用品": "товары для животных",
            "猫抓板": "когтеточка",
            "猫窝": "лежанка для кошек",
            "狗窝": "лежанка для собак",
            "手机壳": "чехол для телефона",
            "宠物玩具": "игрушки для животных",
        }
        if category and category in category_map:
            cat_kw = category_map[category]
            candidates.append({"keyword": cat_kw, "type": "main", "relevance": "high"})

        # 3. 基础SEO词
        seo_base = [
            "качественный", "популярный", "недорогой",
            "бестселлер", "хит продаж",
        ]
        for w in seo_base:
            candidates.append({"keyword": w, "type": "synonym", "relevance": "low"})

        # 去重
        seen = set()
        deduped = []
        for c in candidates:
            kw = c["keyword"].lower().strip()
            if kw and kw not in seen:
                seen.add(kw)
                deduped.append(c)
        return deduped

    def _estimate_volume_by_rules(self, keyword: str) -> int:
        """基于规则的搜索量估算 (无任何API时的最终降级)"""
        kw = keyword.lower()

        # 品类核心词 → 高搜索量
        high_vol_keywords = [
            "когтеточка", "лежанка", "миска", "поилка",
            "чехол", "наушники", "зарядка", "кабель",
        ]
        for hk in high_vol_keywords:
            if hk in kw:
                return 3000 + len(kw) * 50

        # 组合词 → 中等搜索量
        if any(c in kw for c in ["для", "с", "и"]):
            return 1500 + len(kw) * 30

        # 长尾/专业词 → 低搜索量
        if len(kw) > 20:
            return 500 + len(kw) * 10

        # 默认
        return 1000


# ============================================================
# 快速函数
# ============================================================

async def quick_keyword_research(
    product_name: str,
    category: str = "",
    features: List[str] = None,
    competitor_titles: List[str] = None,
) -> KeywordResearchResult:
    """
    快速关键词研究

    示例:
        result = await quick_keyword_research(
            "猫抓板 瓦楞纸 可折叠",
            "猫抓板",
            competitor_titles=["Когтеточка картонная"],
        )
        for kw in result.keywords[:5]:
            print(f"{kw.keyword}: {kw.search_volume}次/月")
    """
    researcher = KeywordResearcher()
    return await researcher.research(
        product_name=product_name,
        category=category,
        features=features,
        competitor_titles=competitor_titles,
    )


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    import asyncio

    async def test():
        print("=" * 60)
        print("关键词研究服务测试")
        print("=" * 60)

        result = await quick_keyword_research(
            "宠物自动饮水机 静音水泵",
            "宠物用品",
            features=["静音", "大容量", "活性炭过滤"],
            competitor_titles=[
                "Автоматическая поилка для кошек тихая",
                "Поилка для животных с насосом",
            ],
        )

        print(f"\n数据源: {result.search_volume_source}")
        print(f"候选数: {result.candidates_generated}")
        print(f"\nTop 10 关键词:")
        print(f"{'#':>2} {'关键词':<40} {'搜索量':<8} {'竞争':<8} {'趋势':<8} {'评分':<6}")
        print("-" * 75)
        for i, kw in enumerate(result.keywords, 1):
            print(f"{i:>2} {kw.keyword:<40} {kw.search_volume:<8} {kw.competition_level:<8} {kw.trend:<8} {kw.score:<6}")

    asyncio.run(test())
