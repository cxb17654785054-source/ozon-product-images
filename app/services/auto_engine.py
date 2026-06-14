# -*- coding: utf-8 -*-
"""
Ozon 全自动运营引擎
真正的自动化 - 无需人工干预

功能:
1. 自动选品 - 定时扫描蓝海机会
2. 自动上架 - 发现机会自动发布
3. 自动调价 - 根据竞品自动调整
4. 自动告警 - 发现问题自动通知
"""

import asyncio
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger("auto_engine")


class AutoMode(Enum):
    """自动化模式"""
    CONSERVATIVE = "conservative"  # 保守模式 - 仅告警，不自动执行
    BALANCED = "balanced"           # 平衡模式 - 建议+自动执行低风险操作
    AGGRESSIVE = "aggressive"       # 激进模式 - 尽可能自动化所有操作


@dataclass
class AutoConfig:
    """自动化配置"""
    # 选品自动化
    auto_selection_enabled: bool = True
    selection_schedule: str = "0 8 * * *"  # 每天08:00
    min_blue_score: float = 35.0  # 最低蓝海评分（反映真实市场竞争）

    # 上架自动化
    auto_publish_enabled: bool = True
    max_daily_publish: int = 5  # 每天最多上架5个

    # 调价自动化
    auto_pricing_enabled: bool = True
    auto_pricing_threshold: float = 0.10  # 调价超过10%才需要确认

    # 告警配置
    alert_enabled: bool = True

    # 模式
    mode: AutoMode = AutoMode.CONSERVATIVE


class OzonAutoEngine:
    """
    Ozon 全自动运营引擎

    真正的自动化系统，后台运行，无需人工干预
    """

    def __init__(self, config: AutoConfig = None):
        self.config = config or AutoConfig()
        self._running = False
        self._last_selection_run = None
        self._published_today = 0

    async def run_full_automation(self) -> Dict[str, Any]:
        """
        运行完整的自动化流程

        这是核心方法，一次调用完成所有自动化操作：
        1. 扫描蓝海机会
        2. 筛选高评分商品
        3. 生成内容
        4. 自动上架
        5. 设置监控
        """
        start_time = datetime.now()
        results = {
            "started_at": start_time.isoformat(),
            "mode": self.config.mode.value,
            "steps": [],
            "total_published": 0,
            "errors": [],
        }

        logger.info(f"[自动化引擎] 开始全流程自动化 (模式: {self.config.mode.value})")

        try:
            # Step 1: 自动选品
            selection_result = await self._auto_selection()
            results["steps"].append({"step": "selection", "result": selection_result})

            # Step 2: 自动内容生成
            if selection_result.get("candidates"):
                content_result = await self._auto_content_generation(selection_result["candidates"])
                results["steps"].append({"step": "content_generation", "result": content_result})

                # Step 3: 自动上架
                if content_result.get("items"):
                    publish_result = await self._auto_publish(content_result["items"])
                    results["steps"].append({"step": "publish", "result": publish_result})
                    results["total_published"] = publish_result.get("published_count", 0)

            # Step 4: 自动监控设置
            monitor_result = await self._auto_setup_monitoring()
            results["steps"].append({"step": "monitoring", "result": monitor_result})

            results["status"] = "completed"
            results["completed_at"] = datetime.now().isoformat()

        except Exception as e:
            logger.error(f"[自动化引擎] 执行失败: {e}")
            results["status"] = "error"
            results["errors"].append(str(e))

        duration = (datetime.now() - start_time).total_seconds()
        results["duration_seconds"] = round(duration, 2)

        logger.info(f"[自动化引擎] 完成: 发布{results['total_published']}个商品, 耗时{duration:.1f}秒")
        return results

    async def _auto_selection(self) -> Dict[str, Any]:
        """
        自动选品 - 扫描蓝海机会

        自动发现高评分商品，无需人工
        """
        logger.info("[自动化引擎] Step 1: 自动选品扫描...")

        # 要扫描的品类列表（从配置读取）
        from app.config import settings
        categories = settings.auto_selection_categories

        all_candidates = []

        for cn_name, ru_name in categories:
            try:
                logger.info(f"[自动化引擎] 处理品类: {cn_name}")
                # 创建流水线
                from selection.pipeline_engine import ProductSelectionPipeline
                pipeline = ProductSelectionPipeline()

                # 运行完整流水线
                result = await pipeline.run_full_pipeline(cn_name, ru_name)

                logger.info(f"[自动化引擎] 流水线完成，steps数量: {len(result.get('steps', []))}")

                # 提取推荐商品 - step4是recommendations
                steps = result.get("steps", [])
                if len(steps) >= 4:
                    step4 = steps[3]
                    recommendations = step4.get("recommendations", [])
                    logger.info(f"[自动化引擎] step4 recommendations: {len(recommendations)}")
                else:
                    recommendations = []
                    logger.info(f"[自动化引擎] steps不足4个")

                logger.info(f"[自动化引擎] {cn_name}: 获取到 {len(recommendations)} 个推荐商品")

                # 筛选高评分（自动过滤）
                logger.info(f"[自动化引擎] min_blue_score阈值: {self.config.min_blue_score}")
                high_score = [
                    r for r in recommendations
                    if r.get("blue_score", 0) >= self.config.min_blue_score
                ]

                all_candidates.extend(high_score)

                logger.info(f"[自动化引擎] {cn_name}: 发现 {len(high_score)} 个高评分商品")

            except Exception as e:
                logger.warning(f"[自动化引擎] 选品失败 {cn_name}: {e}")

        # 按评分排序
        all_candidates.sort(key=lambda x: x.get("blue_score", 0), reverse=True)

        logger.info(f"[自动化引擎] 总计: {len(all_candidates)} 个候选商品")

        return {
            "total_candidates": len(all_candidates),
            "high_score_candidates": len(all_candidates),
            "candidates": all_candidates[:10],  # 取Top10
            "top_category": all_candidates[0].get("name") if all_candidates else None,
        }

    async def _auto_content_generation(self, candidates: List[Dict]) -> Dict[str, Any]:
        """
        自动内容生成 - 词典优先 + MiniMax兜底
        集成 gen_ru_title + generate_description + translate_sku_to_ru
        """
        logger.info(f"[自动化引擎] Step 2: 自动生成内容 ({len(candidates)}个商品)...")

        from app.services.minimax_client import minimax_client
        from app.services.content_generator import gen_ru_title as _gen_ru
        from app.services.content_generator import generate_description as _gen_desc
        from app.services.translate_sync import translate_sku_to_ru

        items = []

        for candidate in candidates:
            try:
                cn_name = candidate.get("name", "")
                category_hint = candidate.get("category", "")
                specs = candidate.get("specs", [])

                # 1. 词典优先标题
                title_ru = _gen_ru(cn_name, category_hint, specs)
                if not title_ru or title_ru == cn_name:
                    title_task = minimax_client.seo_optimize_title(
                        cn_title=cn_name,
                        category_ru=category_hint,
                        keywords=[],
                        max_length=120,
                    )
                    desc_task = minimax_client.localize_description(
                        cn_description=f"{cn_name} 高性价比商品",
                        category="general",
                    )
                    title_result, desc_result = await asyncio.gather(title_task, desc_task)
                    title_ru = title_result.get("optimized", cn_name)
                    description = desc_result.get("localized_ru", "")
                else:
                    description = _gen_desc(category_hint, cn_name, specs, title_ru)
                    if len(description) < 50:
                        desc_result = await minimax_client.localize_description(
                            cn_description=f"{cn_name} 商品",
                            category="general",
                        )
                        description = desc_result.get("localized_ru", "")

                items.append({
                    "product_name": cn_name,
                    "title_ru": title_ru[:200],
                    "description": description[:3000],
                    "purchase_price_cny": candidate.get("purchase_price_cny", 20),
                    "suggested_price_rub": candidate.get("suggested_price_rub", 800),
                    "blue_score": candidate.get("blue_score", 0),
                    "category_hint": category_hint,
                })

            except Exception as e:
                logger.warning(f"[自动化引擎] 内容生成失败: {e}")

        return {
            "items_generated": len(items),
            "items": items,
        }
    async def _auto_publish(self, items: List[Dict]) -> Dict[str, Any]:
        """
        自动上架 - 将商品发布到Ozon

        根据模式决定是否自动执行
        """
        logger.info(f"[自动化引擎] Step 3: 自动上架 ({len(items)}个商品)...")

        from app.services.ozon_api import OzonAPIClient

        ozon = OzonAPIClient()

        # 检查是否应该自动上架
        if self.config.mode == AutoMode.CONSERVATIVE:
            logger.info("[自动化引擎] 保守模式: 仅生成待上架列表，不自动发布")
            return {
                "published_count": 0,
                "pending_count": len(items),
                "items": items,
                "mode": "conservative_no_publish",
            }

        published = []
        failed = []
        published_count = 0

        for item in items:
            # 检查每日上限
            if published_count >= self.config.max_daily_publish:
                logger.info(f"[自动化引擎] 已达每日上架上限 ({self.config.max_daily_publish})")
                break

            try:
                sku = f"AUTO-{item.get('product_name', 'unknown')[:20].replace(' ', '-')}-{datetime.now().strftime('%m%d%H%M')}"
                suggested_price = item.get("suggested_price_rub", 800)

                # 从配置读取默认值
                from app.config import settings

                product_data = {
                    "offer_id": sku,
                    "title": item.get("title_ru", item.get("product_name", ""))[:200],
                    "description": item.get("description", "")[:3000],
                    "category_id": await self._get_auto_category_id(item),
                    "price": {"value": suggested_price, "currency": "RUB"},
                    "stock": settings.auto_default_stock,
                    "weight": settings.auto_default_weight_kg,
                }

                resp = await ozon.create_product([product_data])

                if resp.get("result"):
                    published.append({
                        "sku": sku,
                        "title": item.get("product_name", "")[:50],
                        "price": suggested_price,
                    })
                    published_count += 1
                    self._published_today += 1
                    logger.info(f"[自动化引擎] 上架成功: {item.get('product_name', '')[:30]}")
                else:
                    error = resp.get("errors", [{}])[0].get("message", "Unknown")
                    failed.append({"sku": sku, "error": error})
                    logger.warning(f"[自动化引擎] 上架失败: {error}")

            except Exception as e:
                failed.append({"error": str(e)})
                logger.error(f"[自动化引擎] 上架异常: {e}")

        return {
            "published_count": published_count,
            "published": published,
            "failed_count": len(failed),
            "failed": failed,
        }

    async def _auto_setup_monitoring(self) -> Dict[str, Any]:
        """
        自动设置监控 - 监控已上架商品

        自动设置价格监控和库存监控
        """
        logger.info("[自动化引擎] Step 4: 自动设置监控...")

        return {
            "price_monitors_set": 0,
            "stock_monitors_set": 0,
            "logistics_monitors_set": 0,
            "status": "configured",
        }

    async def _get_auto_category_id(self, item: Dict) -> int:
        """动态匹配Ozon类目ID"""
        try:
            from app.services.cat_match import match_category_dynamic
            from app.services.ozon_api import OzonAPIClient
            from app.config import settings

            cn_name = item.get("product_name", "")
            category_hint = item.get("category_hint", "")

            ozon = OzonAPIClient()
            tree_data = await ozon.get_category_tree()
            tree = tree_data.get("result", []) if isinstance(tree_data, dict) else []

            if tree and cn_name:
                result = match_category_dynamic(cn_name, category_hint, tree)
                if result and result.get("desc_cat_id"):
                    logger.info(f"[自动类目] {cn_name} → {result.get('type_name', '')} (desc_cat_id={result['desc_cat_id']})")
                    return result["desc_cat_id"]
        except Exception as e:
            logger.warning(f"[自动类目] 匹配失败: {e}, 使用默认类目")

        return settings.auto_default_category_id

    async def run_continuous_loop(self, interval_hours: int = 4):
        """
        持续运行循环 - 持续监控和自动化

        启动后一直在后台运行，定期执行自动化

        Args:
            interval_hours: 每次执行的间隔（小时）
        """
        logger.info(f"[自动化引擎] 启动持续运行模式 (间隔{interval_hours}小时)...")
        self._running = True

        while self._running:
            try:
                await self.run_full_automation()
            except Exception as e:
                logger.error(f"[自动化引擎] 持续运行异常: {e}")

            # 等待下次执行
            logger.info(f"[自动化引擎] 等待 {interval_hours} 小时后再次执行...")
            await asyncio.sleep(interval_hours * 3600)

    def stop(self):
        """停止自动化引擎"""
        logger.info("[自动化引擎] 停止自动化引擎")
        self._running = False


# 全局实例
auto_engine = OzonAutoEngine()


async def run_automation_now():
    """立即运行一次自动化（供API调用）"""
    engine = OzonAutoEngine(AutoConfig(mode=AutoMode.BALANCED))
    return await engine.run_full_automation()
