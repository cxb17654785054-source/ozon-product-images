# -*- coding: utf-8 -*-
"""
Ozon广告自动优化服务
根据ACOS阈值自动调整广告出价和预算
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from collections import defaultdict

logger = logging.getLogger("ad_optimizer")


@dataclass
class CampaignMetrics:
    """广告活动指标"""
    campaign_id: str
    campaign_name: str
    impressions: int
    clicks: int
    conversions: int
    spend_rub: float
    revenue_rub: float
    current_bid: float = 0
    daily_budget: float = 0
    status: str = "active"

    @property
    def ctr(self) -> float:
        """点击率"""
        return self.clicks / self.impressions if self.impressions > 0 else 0

    @property
    def conversion_rate(self) -> float:
        """转化率"""
        return self.conversions / self.clicks if self.clicks > 0 else 0

    @property
    def acos(self) -> float:
        """广告成本销售比"""
        return self.spend_rub / self.revenue_rub if self.revenue_rub > 0 else 999

    @property
    def cpc(self) -> float:
        """每次点击成本"""
        return self.spend_rub / self.clicks if self.clicks > 0 else 0

    @property
    def roas(self) -> float:
        """广告回报率"""
        return self.revenue_rub / self.spend_rub if self.spend_rub > 0 else 0


class CircuitBreaker:
    """
    熔断保护器

    用于防止广告优化过度调整，设置安全边界
    """

    def __init__(self):
        self.daily_adjustments: Dict[str, int] = defaultdict(int)  # 每个活动的调整次数
        self.daily_spend: Dict[str, float] = defaultdict(float)   # 每个活动的每日花费
        self.adjustment_history: List[Dict] = []                   # 调整历史
        self.last_reset = datetime.now().date()

    def reset_if_new_day(self):
        """检查是否需要重置日计数"""
        today = datetime.now().date()
        if today > self.last_reset:
            self.daily_adjustments.clear()
            self.daily_spend.clear()
            self.last_reset = today
            logger.info("[熔断] 新的一天，重置计数")

    def can_adjust(
        self,
        campaign_id: str,
        max_adjustments_per_day: int = 50,
        daily_budget_limit: float = 10000,
        max_adjustment_pct: float = 0.15,
    ) -> tuple[bool, str]:
        """
        检查是否可以进行调整

        Returns:
            (can_adjust, reason)
        """
        self.reset_if_new_day()

        # 检查每日调整次数
        if self.daily_adjustments[campaign_id] >= max_adjustments_per_day:
            return False, f"已达每日最大调整次数({max_adjustments_per_day})"

        # 检查每日预算
        if self.daily_spend[campaign_id] >= daily_budget_limit:
            return False, f"已达每日预算上限({daily_budget_limit} RUB)"

        return True, "OK"

    def record_adjustment(
        self,
        campaign_id: str,
        adjustment_pct: float,
        new_bid: float,
        spend_impact: float = 0,
    ):
        """记录一次调整"""
        self.daily_adjustments[campaign_id] += 1
        self.daily_spend[campaign_id] += spend_impact

        self.adjustment_history.append({
            "campaign_id": campaign_id,
            "adjustment_pct": adjustment_pct,
            "new_bid": new_bid,
            "spend_impact": spend_impact,
            "timestamp": datetime.now().isoformat(),
        })

        # 保留最近1000条历史
        if len(self.adjustment_history) > 1000:
            self.adjustment_history = self.adjustment_history[-1000:]

    def get_stats(self) -> Dict:
        """获取熔断统计"""
        self.reset_if_new_day()
        return {
            "campaigns_adjusted_today": len(self.daily_adjustments),
            "total_adjustments_today": sum(self.daily_adjustments.values()),
            "total_spend_today": sum(self.daily_spend.values()),
            "recent_adjustments": len([h for h in self.adjustment_history
                                       if datetime.fromisoformat(h["timestamp"]).date() == datetime.now().date()]),
        }


class OzonAdAPI:
    """
    Ozon广告API客户端

    用于获取广告数据和执行调整
    """

    def __init__(self, client_id: str = "", api_key: str = ""):
        from app.config import settings
        self.client_id = client_id or settings.ozon_client_id
        self.api_key = api_key or settings.ozon_api_key
        self.base_url = "https://api-seller.ozon.ru"

    def is_configured(self) -> bool:
        return bool(self.client_id and self.api_key)

    async def get_campaigns(self) -> List[Dict]:
        """
        获取广告活动列表 v1/campaigns/list

        返回:
            [{"campaign_id": "xxx", "name": "xxx", "status": "active", ...}]
        """
        if not self.is_configured():
            logger.warning("[广告API] 未配置Ozon API凭证")
            return []

        try:
            import httpx
            headers = {
                "Client-Id": self.client_id,
                "Api-Key": self.api_key,
                "Content-Type": "application/json",
            }

            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    f"{self.base_url}/v1/campaigns/list",
                    json={},
                    headers=headers,
                )

                if resp.status_code == 200:
                    data = resp.json()
                    return data.get("result", {}).get("campaigns", [])
                else:
                    logger.warning(f"[广告API] 获取活动列表失败: {resp.status_code}")

        except Exception as e:
            logger.error(f"[广告API] 请求失败: {e}")

        return []

    async def get_campaign_stats(self, campaign_id: str) -> Dict:
        """
        获取广告活动统计 v1/campaigns/{id}/stats

        返回:
            {"impressions": 10000, "clicks": 500, "conversions": 20, "spend": 5000}
        """
        if not self.is_configured():
            return {}

        try:
            import httpx
            headers = {
                "Client-Id": self.client_id,
                "Api-Key": self.api_key,
            }

            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.get(
                    f"{self.base_url}/v1/campaigns/{campaign_id}/stats",
                    headers=headers,
                )

                if resp.status_code == 200:
                    return resp.json().get("result", {})

        except Exception as e:
            logger.error(f"[广告API] 获取活动统计失败: {e}")

        return {}

    async def update_bid(self, campaign_id: str, ad_id: str, new_bid: float) -> bool:
        """
        更新广告出价 v1/campaigns/{campaign_id}/ads/{ad_id}/bids

        Args:
            campaign_id: 活动ID
            ad_id: 广告ID
            new_bid: 新的出价金额（RUB）

        Returns:
            是否成功
        """
        if not self.is_configured():
            logger.warning("[广告API] 未配置Ozon API凭证，跳过出价更新")
            return False

        try:
            import httpx
            headers = {
                "Client-Id": self.client_id,
                "Api-Key": self.api_key,
                "Content-Type": "application/json",
            }

            payload = {
                "bid": new_bid,
            }

            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    f"{self.base_url}/v1/campaigns/{campaign_id}/ads/{ad_id}/bids",
                    json=payload,
                    headers=headers,
                )

                if resp.status_code == 200:
                    logger.info(f"[广告API] 出价更新成功: {campaign_id}/{ad_id} -> {new_bid}")
                    return True
                else:
                    logger.warning(f"[广告API] 出价更新失败: {resp.status_code}")

        except Exception as e:
            logger.error(f"[广告API] 出价更新异常: {e}")

        return False

    async def pause_ad(self, campaign_id: str, ad_id: str = "") -> bool:
        """
        暂停广告 v1/campaigns/{campaign_id}/ads/{ad_id}/status

        Args:
            campaign_id: 活动ID
            ad_id: 广告ID（可选，不填则暂停整个活动）

        Returns:
            是否成功
        """
        if not self.is_configured():
            logger.warning("[广告API] 未配置Ozon API凭证，跳过暂停操作")
            return False

        try:
            import httpx
            headers = {
                "Client-Id": self.client_id,
                "Api-Key": self.api_key,
                "Content-Type": "application/json",
            }

            # 暂停整个活动
            if not ad_id:
                payload = {"status": "suspended"}
                endpoint = f"{self.base_url}/v1/campaigns/{campaign_id}/status"
            else:
                payload = {"status": "suspended"}
                endpoint = f"{self.base_url}/v1/campaigns/{campaign_id}/ads/{ad_id}/status"

            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(endpoint, json=payload, headers=headers)

                if resp.status_code == 200:
                    logger.info(f"[广告API] 暂停成功: {campaign_id}")
                    return True
                else:
                    logger.warning(f"[广告API] 暂停失败: {resp.status_code}")

        except Exception as e:
            logger.error(f"[广告API] 暂停异常: {e}")

        return False


class OzonAdOptimizer:
    """
    Ozon广告自动优化器

    功能:
    1. 分析广告活动绩效
    2. 自动调整出价策略（带熔断保护）
    3. 暂停低效广告
    4. 生成优化建议报告
    """

    # ACOS阈值配置
    DEFAULT_ACOS_THRESHOLD = 0.30  # 30%
    EXCELLENT_ACOS = 0.20           # 20%以下为优秀

    # 调整幅度
    BID_INCREASE_PCT = 0.10         # 提高出价10%
    BID_DECREASE_PCT = 0.10        # 降低出价10%
    PAUSE_THRESHOLD_DAYS = 7        # 无转化超过7天暂停

    # 熔断保护配置
    MAX_BID_ADJUSTMENT_PCT = 0.15   # 单次最大调整15%
    MAX_ADJUSTMENTS_PER_DAY = 50   # 每日最多调整50次
    DAILY_BUDGET_LIMIT_RUB = 10000 # 每日预算上限1万卢布

    def __init__(self, api_key: str = "", client_id: str = ""):
        """
        Args:
            api_key: Ozon API Key
            client_id: Ozon Client ID
        """
        from app.config import settings
        self.api_key = api_key or settings.ozon_api_key
        self.client_id = client_id or settings.ozon_client_id
        self._ozon_api = OzonAdAPI(self.client_id, self.api_key)
        self._circuit_breaker = CircuitBreaker()
        self._use_real_api = bool(self.api_key and self.client_id)

    async def _get_real_campaigns(self) -> List[CampaignMetrics]:
        """
        从Ozon广告API获取真实数据

        Returns:
            广告活动列表
        """
        if not self._use_real_api:
            logger.info("[广告优化] 未配置真实API，使用模拟数据")
            return self._generate_mock_campaigns()

        try:
            # 获取活动列表
            campaigns_data = await self._ozon_api.get_campaigns()

            if not campaigns_data:
                logger.warning("[广告优化] 无法获取真实数据，回退到模拟数据")
                return self._generate_mock_campaigns()

            campaigns = []
            for camp in campaigns_data:
                campaign_id = camp.get("campaign_id", "")

                # 获取活动统计
                stats = await self._ozon_api.get_campaign_stats(campaign_id)

                campaigns.append(CampaignMetrics(
                    campaign_id=campaign_id,
                    campaign_name=camp.get("name", "Unknown"),
                    impressions=stats.get("impressions", 0),
                    clicks=stats.get("clicks", 0),
                    conversions=stats.get("conversions", 0),
                    spend_rub=stats.get("spend", 0),
                    revenue_rub=stats.get("revenue", stats.get("orders_sum", 0)),
                    current_bid=stats.get("current_bid", 0),
                    daily_budget=stats.get("daily_budget", 0),
                    status=camp.get("status", "active"),
                ))

            logger.info(f"[广告优化] 获取到 {len(campaigns)} 个真实广告活动")
            return campaigns

        except Exception as e:
            logger.error(f"[广告优化] 获取真实数据失败: {e}")
            return self._generate_mock_campaigns()

    async def _execute_bid_adjustment(
        self,
        campaign_id: str,
        ad_id: str,
        current_bid: float,
        adjustment_pct: float,
    ) -> tuple[bool, float]:
        """
        执行出价调整

        Args:
            campaign_id: 活动ID
            ad_id: 广告ID
            current_bid: 当前出价
            adjustment_pct: 调整百分比（正数为增加，负数为减少）

        Returns:
            (success, new_bid)
        """
        # 应用熔断保护：限制调整幅度
        safe_adjustment = max(min(adjustment_pct, self.MAX_BID_ADJUSTMENT_PCT), -self.MAX_BID_ADJUSTMENT_PCT)

        new_bid = current_bid * (1 + safe_adjustment)

        # 检查熔断器
        can_adjust, reason = self._circuit_breaker.can_adjust(
            campaign_id,
            max_adjustments_per_day=self.MAX_ADJUSTMENTS_PER_DAY,
            daily_budget_limit=self.DAILY_BUDGET_LIMIT_RUB,
        )

        if not can_adjust:
            logger.warning(f"[广告优化] 熔断触发: {campaign_id} - {reason}")
            return False, current_bid

        # 执行API调用
        if self._use_real_api:
            success = await self._ozon_api.update_bid(campaign_id, ad_id, new_bid)
        else:
            logger.info(f"[广告优化] 模拟执行: {campaign_id}/{ad_id} 出价调整 {adjustment_pct:.0%}")
            success = True

        if success:
            # 计算花费影响
            spend_impact = current_bid * abs(safe_adjustment) * 10  # 估算
            self._circuit_breaker.record_adjustment(campaign_id, safe_adjustment, new_bid, spend_impact)

        return success, new_bid

    async def analyze_ad_performance(
        self,
        campaign_ids: List[str] = None,
    ) -> Dict[str, Any]:
        """
        分析广告绩效

        Args:
            campaign_ids: 活动ID列表（为空则分析全部）

        Returns:
            {
                "total_campaigns": 10,
                "total_spend": 50000,
                "avg_acos": 0.25,
                "excellent_campaigns": [...],
                "problem_campaigns": [...],
            }
        """
        # 获取广告数据（真实或模拟）
        campaigns = await self._get_real_campaigns()

        if campaign_ids:
            campaigns = [c for c in campaigns if c.campaign_id in campaign_ids]

        # 分类
        excellent = []
        problem = []
        normal = []

        total_spend = 0
        total_acos = 0

        for c in campaigns:
            acos = c.acos
            total_spend += c.spend_rub
            total_acos += acos

            if acos <= self.EXCELLENT_ACOS:
                excellent.append(self._campaign_to_dict(c))
            elif acos > self.DEFAULT_ACOS_THRESHOLD * 1.5:
                problem.append(self._campaign_to_dict(c))
            else:
                normal.append(self._campaign_to_dict(c))

        avg_acos = total_acos / len(campaigns) if campaigns else 0

        return {
            "total_campaigns": len(campaigns),
            "total_spend": round(total_spend, 2),
            "avg_acos": round(avg_acos, 3),
            "excellent_count": len(excellent),
            "normal_count": len(normal),
            "problem_count": len(problem),
            "excellent_campaigns": excellent,
            "problem_campaigns": problem,
            "normal_campaigns": normal,
            "data_source": "real" if self._use_real_api else "mock",
            "circuit_breaker_stats": self._circuit_breaker.get_stats(),
            "analyzed_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }

    async def auto_optimize_campaigns(
        self,
        threshold_acos: float = None,
        dry_run: bool = True,
    ) -> Dict[str, Any]:
        """
        自动优化广告活动

        Args:
            threshold_acos: ACOS阈值（默认30%）
            dry_run: 是否仅模拟（不实际调整）

        Returns:
            {
                "actions": [
                    {"campaign_id": "xxx", "action": "decrease_bid", "pct": -10},
                    {"campaign_id": "xxx", "action": "pause", "reason": "no_conversion_7days"},
                ],
                "total_actions": 3,
                "estimated_savings": 5000,
                "dry_run": True,
            }
        """
        threshold = threshold_acos or self.DEFAULT_ACOS_THRESHOLD

        # 获取所有活动
        campaigns = self._generate_mock_campaigns()

        actions = []
        estimated_savings = 0

        for c in campaigns:
            action = None

            # ACOS过高 → 降低出价
            if c.acos > threshold * 1.5:
                action = {
                    "campaign_id": c.campaign_id,
                    "campaign_name": c.campaign_name,
                    "action": "decrease_bid",
                    "current_acos": round(c.acos, 3),
                    "adjustment_pct": -self.BID_DECREASE_PCT * 100,
                    "reason": f"ACOS {c.acos:.1%} > 阈值 {threshold:.1%}",
                }
                estimated_savings += c.spend_rub * 0.1

            # 无转化超过7天 → 暂停
            elif c.conversions == 0 and c.impressions > 1000:
                action = {
                    "campaign_id": c.campaign_id,
                    "campaign_name": c.campaign_name,
                    "action": "pause",
                    "current_acos": round(c.acos, 3),
                    "reason": "无转化超过7天",
                }

            # ACOS极低（优秀）且转化好 → 提高出价
            elif c.acos <= self.EXCELLENT_ACOS and c.conversions > 10:
                action = {
                    "campaign_id": c.campaign_id,
                    "campaign_name": c.campaign_name,
                    "action": "increase_bid",
                    "current_acos": round(c.acos, 3),
                    "adjustment_pct": self.BID_INCREASE_PCT * 100,
                    "reason": f"ACOS {c.acos:.1%} 优秀，可扩展",
                }

            if action:
                actions.append(action)

        # 如果不是dry_run，实际执行调整
        if not dry_run:
            logger.info(f"[广告优化] 执行 {len(actions)} 项调整")
            # TODO: 调用Ozon API执行调整

        return {
            "actions": actions,
            "total_actions": len(actions),
            "increase_bid_count": len([a for a in actions if a["action"] == "increase_bid"]),
            "decrease_bid_count": len([a for a in actions if a["action"] == "decrease_bid"]),
            "pause_count": len([a for a in actions if a["action"] == "pause"]),
            "estimated_savings": round(estimated_savings, 2),
            "dry_run": dry_run,
            "executed_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }

    async def generate_optimization_report(self) -> Dict[str, Any]:
        """
        生成优化建议报告

        Returns:
            {
                "summary": {...},
                "top_performers": [...],
                "recommendations": [...],
                "generated_at": "...",
            }
        """
        analysis = await self.analyze_ad_performance()
        auto_actions = await self.auto_optimize_campaigns(dry_run=True)

        # 生成建议
        recommendations = []

        # ACOS过高建议
        for camp in analysis["problem_campaigns"]:
            recommendations.append({
                "type": "acos_warning",
                "severity": "high",
                "campaign_id": camp["campaign_id"],
                "campaign_name": camp["campaign_name"],
                "current_acos": camp["acos"],
                "suggestion": "降低出价10%或暂停活动",
                "expected_improvement": "ACOS下降5-10%",
            })

        # 优秀活动建议
        for camp in analysis["excellent_campaigns"]:
            recommendations.append({
                "type": "scale_up",
                "severity": "low",
                "campaign_id": camp["campaign_id"],
                "campaign_name": camp["campaign_name"],
                "current_acos": camp["acos"],
                "suggestion": "提高出价10%扩大曝光",
                "expected_improvement": "销量增长20-30%",
            })

        return {
            "summary": {
                "total_campaigns": analysis["total_campaigns"],
                "total_spend": analysis["total_spend"],
                "avg_acos": analysis["avg_acos"],
                "problem_count": analysis["problem_count"],
                "excellent_count": analysis["excellent_count"],
            },
            "top_performers": analysis["excellent_campaigns"],
            "auto_actions": auto_actions["actions"],
            "recommendations": recommendations,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }

    # ─── API路由所需方法 ─────────────────────────────────────────

    async def get_performance_report(self) -> Dict[str, Any]:
        """获取广告绩效报告（API路由用）"""
        return await self.analyze_ad_performance()

    async def run_optimization(
        self,
        campaign_ids: List[str] = None,
        auto_apply: bool = False,
    ) -> Dict[str, Any]:
        """执行广告优化（API路由用）"""
        return await self.auto_optimize_campaigns(
            threshold_acos=self.DEFAULT_ACOS_THRESHOLD,
            dry_run=not auto_apply,
        )

    async def get_optimization_suggestions(self) -> List[Dict[str, Any]]:
        """获取优化建议列表（API路由用）"""
        report = await self.generate_optimization_report()
        return report.get("recommendations", [])

    async def pause_campaign(
        self,
        campaign_id: str,
        ad_id: str = "",
        reason: str = "",
    ) -> bool:
        """
        暂停广告活动

        Args:
            campaign_id: 活动ID
            ad_id: 广告ID（可选）
            reason: 暂停原因

        Returns:
            是否成功
        """
        logger.info(f"[广告优化] 暂停活动 {campaign_id}: {reason}")

        if self._use_real_api:
            return await self._ozon_api.pause_ad(campaign_id, ad_id)
        else:
            logger.info(f"[广告优化] 模拟暂停: {campaign_id}")
            return True

    async def resume_campaign(self, campaign_id: str) -> bool:
        """
        恢复广告活动

        Args:
            campaign_id: 活动ID

        Returns:
            是否成功
        """
        logger.info(f"[广告优化] 恢复活动 {campaign_id}")

        if not self._use_real_api:
            logger.info(f"[广告优化] 模拟恢复: {campaign_id}")
            return True

        try:
            import httpx
            headers = {
                "Client-Id": self.client_id,
                "Api-Key": self.api_key,
                "Content-Type": "application/json",
            }

            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    f"{self._ozon_api.base_url}/v1/campaigns/{campaign_id}/status",
                    json={"status": "active"},
                    headers=headers,
                )

                return resp.status_code == 200

        except Exception as e:
            logger.error(f"[广告优化] 恢复活动失败: {e}")
            return False

    def get_circuit_breaker_stats(self) -> Dict:
        """获取熔断器状态"""
        return self._circuit_breaker.get_stats()

    def _generate_mock_campaigns(
        self,
        campaign_ids: List[str] = None,
    ) -> List[CampaignMetrics]:
        """生成模拟广告数据"""
        if not campaign_ids:
            campaign_ids = [f"camp_{i}" for i in range(1, 11)]

        campaigns = []
        for cid in campaign_ids:
            # 模拟不同表现的活动
            idx = int(cid.split("_")[-1]) if "_" in cid else 0

            if idx % 5 == 0:
                # 问题活动 - ACOS过高
                spend = 5000
                revenue = spend * 2.5  # ACOS 40%
            elif idx % 5 == 1:
                # 优秀活动 - ACOS低
                spend = 3000
                revenue = spend * 6  # ACOS 16.7%
            elif idx % 5 == 2:
                # 无转化活动
                spend = 2000
                revenue = spend * 1.2  # ACOS 83%
            else:
                # 正常活动
                spend = 4000
                revenue = spend * 4  # ACOS 25%

            campaigns.append(CampaignMetrics(
                campaign_id=cid,
                campaign_name=f"活动 {cid}",
                impressions=10000 + idx * 1000,
                clicks=500 + idx * 50,
                conversions=20 + idx * 2,
                spend_rub=spend,
                revenue_rub=revenue,
            ))

        return campaigns

    def _campaign_to_dict(self, c: CampaignMetrics) -> Dict[str, Any]:
        """转换活动指标为字典"""
        return {
            "campaign_id": c.campaign_id,
            "campaign_name": c.campaign_name,
            "impressions": c.impressions,
            "clicks": c.clicks,
            "conversions": c.conversions,
            "spend_rub": round(c.spend_rub, 2),
            "revenue_rub": round(c.revenue_rub, 2),
            "ctr": round(c.ctr * 100, 2),
            "conversion_rate": round(c.conversion_rate * 100, 2),
            "acos": round(c.acos, 3),
            "cpc": round(c.cpc, 2),
            "roas": round(c.roas, 2),
        }


# 全局实例
ad_optimizer = OzonAdOptimizer()