# app/services/topvisor_client.py
"""Topvisor API Client for Yandex Wordstat search volume data.

API Documentation:
- Base URL: https://api.topvisor.com/v2
- Headers required: User-Id, Authorization (Bearer token)
- API format: Direct JSON parameters (no method wrapper)
"""
import logging
from typing import List, Optional, Dict, Any
from dataclasses import dataclass
import httpx

logger = logging.getLogger(__name__)

@dataclass
class KeywordItem:
    word: str
    search_volume: Optional[int] = 0
    competition: float = 0.0
    cpc: float = 0.0
    exact_match: bool = True
    status: str = "topvisor_exact"

@dataclass
class KeywordReport:
    seed_keywords_ru: List[str] = None  # type: ignore
    high_volume: List[KeywordItem] = None  # type: ignore
    long_tail: List[KeywordItem] = None  # type: ignore
    related: List[KeywordItem] = None  # type: ignore

    def __post_init__(self):
        if self.seed_keywords_ru is None: self.seed_keywords_ru = []
        if self.high_volume is None: self.high_volume = []
        if self.long_tail is None: self.long_tail = []
        if self.related is None: self.related = []

    def top_keywords(self, n: int = 10) -> List[KeywordItem]:
        """返回搜索量最高的 N 个词"""
        all_kw = sorted(self.high_volume + self.long_tail + self.related,
                       key=lambda x: x.search_volume or 0, reverse=True)
        return all_kw[:n]


class TopvisorClient:
    """Topvisor API Client for Yandex Wordstat search volume data.

    Usage:
        client = TopvisorClient(
            user_id="498929",
            api_key="your_api_key",
            project_id=28492633
        )
        results = await client.get_search_volume(["когтеточка для кошек"])
    """

    # Yandex Wordstat searcher_key for volumes API
    # searcher_key values: 1=Yandex Wordstat, 2=Google Keyword Planner
    YANDEX_WORDSTAT_SEARCHER_KEY = 1
    # Moscow region_key (Yandex code 213)
    MOSCOW_REGION_KEY = 213
    # Russia region_key (general)
    RUSSIA_REGION_KEY = 225
    # Volume type: 3 = Wordstat frequency (总搜索量)
    # type values: 1=频率(不含"!"), 2=频率(含"!"), 3=Wordstat总搜索量
    VOLUME_TYPE = 3

    def __init__(
        self,
        user_id: str = "",
        api_key: str = "",
        project_id: int = None,
        base_url: str = "https://api.topvisor.com/v2"
    ):
        self.user_id = user_id
        self.api_key = api_key
        self.project_id = project_id
        self.base_url = base_url
        self._keyword_cache: Dict[str, int] = {}  # keyword name -> keyword_id

    def _get_headers(self) -> dict:
        """Get API headers with authentication."""
        return {
            "User-Id": self.user_id,
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

    async def _call(self, endpoint: str, data: dict) -> dict:
        """调用 Topvisor API.

        Args:
            endpoint: API endpoint (e.g., "get/keywords_2/keywords")
            data: Request data (direct JSON, no method wrapper)

        Returns:
            API response as dict
        """
        headers = self._get_headers()
        url = f"{self.base_url}/{endpoint}"

        async with httpx.AsyncClient(timeout=30) as client:
            try:
                resp = await client.post(url, json=data, headers=headers)
                resp.raise_for_status()
                result = resp.json()
                return result if result is not None else {}
            except httpx.HTTPStatusError as e:
                logger.error(f"Topvisor API error: {e.response.status_code} - {e.response.text}")
                raise
            except Exception as e:
                logger.error(f"Topvisor API call failed: {e}")
                raise

    async def get_project_keywords(
        self,
        project_id: int = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """获取项目中的所有关键词.

        Args:
            project_id: 项目ID (默认使用 self.project_id)
            limit: 返回数量限制
            offset: 偏移量

        Returns:
            关键词列表 [{"id": 123, "name": "关键词"}, ...]
        """
        pid = project_id or self.project_id
        if not pid:
            raise ValueError("project_id is required")

        data = {
            "project_id": pid,
            "limit": limit,
            "offset": offset
        }

        resp = await self._call("get/keywords_2/keywords", data)
        keywords = resp.get("result", [])

        # 缓存关键词 ID
        for kw in keywords:
            name = kw.get("name", "")
            kw_id = kw.get("id")
            if name and kw_id:
                self._keyword_cache[name.lower()] = kw_id

        return keywords

    async def get_keyword_volume(
        self,
        keyword_id: int,
        project_id: int = None,
        searcher_key: int = None,
        region_key: int = None,
        volume_type: int = None
    ) -> int:
        """获取单个关键词的搜索量.

        Args:
            keyword_id: 关键词ID
            project_id: 项目ID
            searcher_key: 搜索引擎key (默认 Yandex Wordstat)
            region_key: 地区key (默认 俄罗斯)
            volume_type: 搜索量类型 (默认 Wordstat)

        Returns:
            搜索量 (没有数据返回0)
        """
        data = {
            "project_id": project_id or self.project_id,
            "keyword_id": keyword_id,
            "searcher_key": searcher_key or self.YANDEX_WORDSTAT_SEARCHER_KEY,
            "region_key": region_key or self.RUSSIA_REGION_KEY,
            "type": volume_type or self.VOLUME_TYPE
        }

        try:
            resp = await self._call("get/keywords_2/volumes", data)
            # API returns {"result": 123, "total": 1} or {"result": 0, "total": 1}
            return resp.get("result", 0)
        except Exception as e:
            logger.warning(f"Failed to get volume for keyword_id {keyword_id}: {e}")
            return 0

    async def get_search_volume(
        self,
        keywords: List[str],
        region_id: int = 225
    ) -> List[KeywordItem]:
        """查询关键词搜索量.

        流程:
        1. 从项目中获取关键词列表和ID
        2. 用关键词ID查询搜索量

        Args:
            keywords: 要查询的关键词列表
            region_id: 地区ID (默认 225 = 俄罗斯)

        Returns:
            KeywordItem 列表
        """
        items: List[KeywordItem] = []

        if not self.project_id:
            # 没有 project_id，返回空搜索量
            logger.warning("Topvisor: No project_id configured, returning zero volumes")
            for kw in keywords:
                items.append(KeywordItem(word=kw, search_volume=0))
            return items

        try:
            # 获取项目中的所有关键词
            project_keywords = await self.get_project_keywords(self.project_id, limit=500)

            # 创建名称到关键词的映射
            keyword_map = {kw.get("name", "").lower(): kw for kw in project_keywords}

            # 查询每个关键词的搜索量
            for kw in keywords:
                kw_lower = kw.lower()
                if kw_lower in keyword_map:
                    kw_data = keyword_map[kw_lower]
                    kw_id = kw_data.get("id")

                    # 获取搜索量
                    volume = 0
                    if kw_id:
                        volume = await self.get_keyword_volume(
                            keyword_id=kw_id,
                            region_key=region_id
                        )

                    items.append(KeywordItem(
                        word=kw,
                        search_volume=volume,
                        competition=0,
                        cpc=0
                    ))
                else:
                    # 关键词不在项目中
                    logger.info(f"Keyword '{kw}' not found in project")
                    items.append(KeywordItem(
                        word=kw,
                        search_volume=None,
                        exact_match=False,
                        status="topvisor_exact_missing",
                    ))

        except Exception as e:
            logger.error(f"Topvisor get_search_volume failed: {e}")
            # 返回空搜索量
            for kw in keywords:
                items.append(KeywordItem(word=kw, search_volume=0))

        return items

    async def get_keyword_volume_batch(
        self,
        keyword_ids: List[int],
        project_id: int = None,
        searcher_key: int = None,
        region_key: int = None
    ) -> Dict[int, int]:
        """批量获取关键词搜索量.

        Args:
            keyword_ids: 关键词ID列表
            project_id: 项目ID
            searcher_key: 搜索引擎key
            region_key: 地区key

        Returns:
            {keyword_id: volume} 映射
        """
        results = {}

        # API 似乎不支持批量查询，逐个查询
        for kw_id in keyword_ids:
            volume = await self.get_keyword_volume(
                keyword_id=kw_id,
                project_id=project_id,
                searcher_key=searcher_key,
                region_key=region_key
            )
            results[kw_id] = volume

        return results

    def batch_get_volume(self, keywords: List[str], region_id: int = 225) -> List[KeywordItem]:
        """同步版本：查询关键词搜索量"""
        import asyncio
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor() as executor:
                    future = executor.submit(
                        asyncio.run,
                        self.get_search_volume(keywords, region_id)
                    )
                    return future.result()
            else:
                return loop.run_until_complete(self.get_search_volume(keywords, region_id))
        except RuntimeError:
            return asyncio.run(self.get_search_volume(keywords, region_id))

    async def get_related_keywords(
        self,
        keyword: str,
        region_id: int = 225
    ) -> List[KeywordItem]:
        """获取相关/长尾关键词

        注意: Topvisor API 似乎不支持直接搜索建议
        此方法返回项目中的相似关键词
        """
        items: List[KeywordItem] = []

        if not self.project_id:
            return items

        try:
            # 获取项目关键词，然后筛选相似的
            project_keywords = await self.get_project_keywords(self.project_id, limit=500)

            keyword_lower = keyword.lower()
            for kw_data in project_keywords:
                name = kw_data.get("name", "")
                # 简单的相似度检查
                if keyword_lower in name.lower() or name.lower() in keyword_lower:
                    if name.lower() != keyword_lower:  # 排除自身
                        kw_id = kw_data.get("id")
                        volume = 0
                        if kw_id:
                            volume = await self.get_keyword_volume(kw_id, region_key=region_id)
                        items.append(KeywordItem(
                            word=name,
                            search_volume=volume,
                            competition=0,
                            cpc=0
                        ))

        except Exception as e:
            logger.warning(f"Topvisor related failed for '{keyword}': {e}")

        return items[:30]  # 限制返回30个

    async def research(self, seed_keywords: List[str]) -> KeywordReport:
        """完整关键词研究流程"""
        report = KeywordReport(seed_keywords_ru=seed_keywords)

        # 1. 查搜索量
        all_kw = await self.get_search_volume(seed_keywords)
        report.high_volume = [kw for kw in all_kw if (kw.search_volume or 0) >= 100]
        report.long_tail = [kw for kw in all_kw if 0 < (kw.search_volume or 0) < 100]

        # 2. 长尾词扩展
        for seed in seed_keywords[:3]:
            related = await self.get_related_keywords(seed)
            report.related.extend(related)

        logger.info(f"Topvisor research: {len(report.high_volume)} HV, {len(report.long_tail)} LT, {len(report.related)} related")
        return report
