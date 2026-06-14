# -*- coding: utf-8 -*-
"""
定时任务调度器 — 汇率监控、价格检查、选品日报、预警生成、竞品监控
"""
import asyncio
import logging
from datetime import datetime
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger

from app.config import settings
from app.services.exchange_rate import fetch_exchange_rate, check_exchange_alert
from app.services.notifier import send_alert, format_exchange_alert

logger = logging.getLogger("scheduler")

scheduler = AsyncIOScheduler()
_previous_exchange_rate: float = 0
_last_pricing_report: dict = {}


async def check_exchange_rate_job():
    """汇率监控任务 — 每4小时执行"""
    global _previous_exchange_rate
    try:
        data = await fetch_exchange_rate()
        current = data["cny_to_rub"]

        if _previous_exchange_rate > 0:
            alert = check_exchange_alert(current, _previous_exchange_rate)
            if alert["alert"]:
                title, content = format_exchange_alert(
                    alert["change_pct"], alert["direction"],
                    _previous_exchange_rate, current
                )
                await send_alert(title, content)
                logger.info(f"汇率告警已推送: {alert['change_pct']:.2f}%")

        _previous_exchange_rate = current
    except Exception as e:
        logger.error(f"汇率检查任务失败: {e}")


async def daily_selection_report_job():
    """每日选品报告 — 早8点执行"""
    try:
        from selection.daily_report import run_daily_report
        from app.services.notifier import send_feishu_card

        logger.info("开始生成每日选品报告...")
        result = run_daily_report()
        strong = len(result["strong_blue"])
        total = result["total_candidates"]
        top1 = result["top30"][0] if result["top30"] else None

        logger.info(
            f"日报生成完成: 候选{total}个, "
            f"强蓝海{strong}个, Top1: {top1.category_cn if top1 else 'N/A'}"
        )

        # 推送飞书卡片
        if result.get("feishu_payload"):
            ok = await send_feishu_card(result["feishu_payload"])
            if ok:
                logger.info("选品日报飞书推送成功")
            else:
                logger.warning("选品日报飞书推送失败，可能未配置Webhook")
    except Exception as e:
        logger.error(f"选品日报任务失败: {e}")


async def multi_dim_selection_job():
    """多维度选品任务 — 每天早8:30执行"""
    try:
        from selection.multi_dimension_selector import multi_dimension_selector

        logger.info("开始多维度选品分析...")

        # 批量分析多个品类
        categories = ["pet", "home", "beauty", "kids", "electronics"]
        results = await multi_dimension_selector.batch_recommend(
            categories=categories,
            min_score=65,
        )

        total_products = sum(len(products) for products in results.values())

        logger.info(f"多维度选品完成: {len(results)} 个品类, {total_products} 个蓝海商品")

        # 生成推荐报告
        recommendations = []
        for category, products in results.items():
            for p in products[:3]:  # 每个品类取前3
                recommendations.append({
                    "category": category,
                    "product_name": p["product_name"],
                    "score": p["blue_ocean_score"],
                    "margin": p["margin_pct"],
                })

        # 按评分排序
        recommendations.sort(key=lambda x: x["score"], reverse=True)

        # 推送飞书通知
        title = "🎯 多维度选品日报"
        content = f"**日期**: {datetime.now().strftime('%Y-%m-%d')}\n"
        content += f"**分析品类**: {', '.join(categories)}\n"
        content += f"**蓝海商品**: {total_products} 个\n\n"

        if recommendations:
            content += "**Top 5 推荐**:\n"
            for i, rec in enumerate(recommendations[:5], 1):
                content += f"{i}. [{rec['category']}] {rec['product_name']}\n"
                content += f"   评分: {rec['score']:.1f} | 毛利: {rec['margin']:.0%}\n"

        from app.services.notifier import send_alert
        await send_alert(title, content)
        logger.info("多维度选品日报推送成功")

    except Exception as e:
        logger.error(f"多维度选品任务失败: {e}")


async def daily_summary_job():
    """每日运营摘要 — 工作日早9点"""
    try:
        title = "Ozon每日运营摘要"
        content = (
            f"**日期**: {datetime.now().strftime('%Y-%m-%d')}\n"
            f"**当前汇率**: 1 CNY = {_previous_exchange_rate:.2f} RUB\n"
            f"**系统状态**: 正常运行\n\n"
            f"可登录 [Ozon运营平台](http://localhost:8000) 查看详细数据"
        )
        await send_alert(title, content)
    except Exception as e:
        logger.error(f"每日摘要任务失败: {e}")


async def competitor_price_monitor_job():
    """竞品价格监控 — 每6小时执行"""
    global _last_pricing_report
    try:
        from scraper.competitor_analyzer import CompetitorAnalyzer
        from pricing.dynamic_pricing import DynamicPricingEngine

        logger.info("开始竞品价格监控...")

        analyzer = CompetitorAnalyzer()
        engine = DynamicPricingEngine()

        # 获取市场汇总
        summary = analyzer.get_market_summary()

        alerts = []
        for market in summary[:5]:  # 只检查前5个品类
            category = market.get("category", "")
            cn_name = market.get("cn_name", "")
            competitor_count = market.get("competitor_count", 0)
            avg_price = market.get("avg_price", 0)

            # 检查价格异常
            analysis = analyzer.analyze_category(category)

            # 如果市场过热（竞品过多）或价格过低，发出警告
            if analysis.get("market_heat") == "hot":
                alerts.append(f"🔥 **{cn_name}**: 市场过热，{competitor_count}个竞品")

            # 检测蓝海机会
            if analysis.get("blue_ocean"):
                alerts.append(f"💎 **{cn_name}**: 蓝海机会，仅{competitor_count}个竞品")

        _last_pricing_report = {
            "timestamp": datetime.now().isoformat(),
            "markets_checked": len(summary),
            "alerts": alerts,
        }

        # 推送告警
        if alerts:
            title = "📊 竞品价格监控报告"
            content = f"**时间**: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
            content += "\n".join(alerts)
            await send_alert(title, content)
            logger.info(f"竞品监控告警已推送: {len(alerts)}条")

    except Exception as e:
        logger.error(f"竞品价格监控任务失败: {e}")


async def auto_pricing_adjustment_job(auto_execute: bool = False):
    """
    自动调价检查 — 每天早7点

    Args:
        auto_execute: 是否自动执行调价
            - False (默认): 仅推送建议，人工确认后执行
            - True: 在熔断保护下自动执行调价
    """
    from app.config import settings
    from app.services.metrics_service import metrics_collector

    try:
        from app.services.ozon_api import OzonAPIClient
        from pricing.dynamic_pricing import DynamicPricingEngine
        from data.connectors.composite_fetcher import CompositeDataFetcher

        logger.info(f"开始自动调价检查... (auto_execute={auto_execute})")

        ozon = OzonAPIClient()

        if not ozon.is_configured():
            logger.warning("Ozon API未配置，跳过自动调价")
            return {"status": "skipped", "reason": "Ozon API not configured"}

        # 获取商品列表
        products_resp = await ozon.get_products(limit=50, visibility="ALL")

        if "error" in products_resp:
            logger.error(f"获取商品列表失败: {products_resp['error']}")
            return {"status": "error", "reason": products_resp['error']}

        items = products_resp.get("result", {}).get("items", [])

        if not items:
            logger.info("无商品数据，跳过调价")
            return {"status": "skipped", "reason": "No products"}

        engine = DynamicPricingEngine()
        fetcher = CompositeDataFetcher()

        adjustments_needed = []
        auto_executed = []
        auto_failed = []

        for item in items[:10]:  # 限制10个
            product_id = item.get("product_id", 0)
            offer_id = item.get("offer_id", "")

            info_resp = await ozon.get_product_info(product_id)
            if "error" in info_resp:
                continue

            info = info_resp.get("result", {})
            current_price = float(info.get("price", 0) or 0)
            title_ru = info.get("name", "")

            if current_price <= 0:
                continue

            # 获取采购价
            cat_data = fetcher.get_category_data(title_ru, "")

            # 分析定价
            analysis = engine.analyze_sku(
                sku=offer_id or str(product_id),
                title_ru=title_ru,
                current_price=current_price,
                purchase_price_cny=cat_data.get("purchase_price_cny", 20),
                logistics_cny=20,
                commission_rate=0.12,
            )

            adjustment_info = {
                "sku": analysis.sku,
                "title": title_ru[:30],
                "current": analysis.current_price,
                "suggested": analysis.suggested_price,
                "action": analysis.action,
                "pct": analysis.adjustment_pct,
            }

            if analysis.action != "hold" and not analysis.circuit_breaker:
                # 检查熔断保护
                safe_margin = 0.15  # 最大调整15%
                if abs(analysis.adjustment_pct) <= safe_margin:
                    adjustments_needed.append(adjustment_info)

                    # 自动执行模式
                    if auto_execute:
                        try:
                            # 执行调价
                            price_updates = [{
                                "sku": analysis.sku,
                                "price": analysis.suggested_price,
                            }]
                            result = await ozon.update_prices(price_updates)

                            if result.get("result"):
                                auto_executed.append(adjustment_info)
                                metrics_collector.record_request(
                                    method="AUTO",
                                    endpoint="/api/pricing/auto-adjust",
                                    status=200,
                                    duration=0,
                                )
                                logger.info(f"自动调价成功: {analysis.sku}")
                            else:
                                auto_failed.append(adjustment_info)
                                logger.warning(f"自动调价失败: {analysis.sku}")

                        except Exception as e:
                            auto_failed.append({**adjustment_info, "error": str(e)})
                            logger.error(f"自动调价异常: {e}")
                else:
                    # 调整幅度过大，跳过
                    logger.warning(f"调价幅度过大({analysis.adjustment_pct:.0%})，跳过: {analysis.sku}")

        # 推送调价报告
        if adjustments_needed or auto_executed:
            title = "💰 定价调整报告"
            content = f"**时间**: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
            content += f"**模式**: {'自动执行' if auto_execute else '人工确认'}\n\n"

            if auto_executed:
                content += f"✅ **已自动执行**: {len(auto_executed)} 个\n"
                for a in auto_executed[:5]:
                    content += f"   • {a['title']}: {a['current']:.0f}₽ → {a['suggested']:.0f}₽\n"
                content += "\n"

            if adjustments_needed:
                content += f"📋 **待确认调整**: {len(adjustments_needed)} 个\n"
                for a in adjustments_needed[:5]:
                    emoji = "🔺" if a["action"] == "raise" else "🔻"
                    content += f"{emoji} {a['title']}\n"
                    content += f"   现价 {a['current']:.0f}₽ → 建议 {a['suggested']:.0f}₽ ({a['pct']:+.1f}%)\n"

                if not auto_execute:
                    content += "\n\n请登录系统确认是否执行调价"

            if auto_failed:
                content += f"\n\n❌ **执行失败**: {len(auto_failed)} 个"
                for f in auto_failed[:3]:
                    content += f"\n   • {f['title']}: {f.get('error', 'Unknown error')}"

            await send_alert(title, content)

        result_summary = {
            "status": "completed",
            "auto_execute": auto_execute,
            "total_analyzed": len(items),
            "adjustments_needed": len(adjustments_needed),
            "auto_executed": len(auto_executed),
            "auto_failed": len(auto_failed),
        }

        logger.info(f"调价检查完成: {result_summary}")
        return result_summary

    except Exception as e:
        logger.error(f"自动调价检查任务失败: {e}")
        return {"status": "error", "error": str(e)}


async def logistics_monitor_job():
    """物流异常监控 — 每4小时执行"""
    try:
        from app.services.ozon_api import OzonAPIClient
        from logistics import LogisticsTracker, format_tracking_alert
        from app.services.notifier import send_feishu_card

        logger.info("开始物流异常监控...")

        ozon = OzonAPIClient()

        if not ozon.is_configured():
            logger.warning("Ozon API未配置，跳过物流监控")
            return

        tracker = LogisticsTracker()

        # 获取FBS订单列表
        postings_resp = await ozon.get_fbs_postings(limit=50)

        if "error" in postings_resp:
            logger.error(f"获取订单列表失败: {postings_resp['error']}")
            return

        postings = postings_resp.get("result", {}).get("postings", [])

        # 检查每个订单的物流状态
        alerts_sent = 0

        for posting in postings:
            tracking_number = posting.get("tracking_number", "")
            posting_number = posting.get("posting_number", "")

            if not tracking_number:
                continue

            # 追踪物流
            shipment = await tracker.track(tracking_number)
            if not shipment:
                continue

            # 检测异常
            alerts = tracker.detect_anomalies(shipment)

            if alerts:
                # 只推送critical级别的告警
                critical_alerts = [a for a in alerts if a.severity == "critical"]

                if critical_alerts:
                    logger.warning(f"订单 {posting_number} 物流异常: {[a.name for a in critical_alerts]}")

                    # 推送飞书告警
                    try:
                        card = format_tracking_alert(shipment, critical_alerts)
                        await send_feishu_card(card)
                        alerts_sent += 1
                    except Exception as e:
                        logger.warning(f"飞书推送失败: {e}")

        logger.info(f"物流监控完成，发送 {alerts_sent} 条告警")

    except Exception as e:
        logger.error(f"物流监控任务失败: {e}")


async def delivery_summary_job():
    """每日物流摘要 — 每天晚6点"""
    try:
        from app.services.ozon_api import OzonAPIClient
        from logistics import LogisticsTracker, STATUS_LABELS, ShipmentStatus

        logger.info("生成每日物流摘要...")

        ozon = OzonAPIClient()

        if not ozon.is_configured():
            return

        tracker = LogisticsTracker()

        # 获取订单列表
        postings_resp = await ozon.get_fbs_postings(limit=100)

        postings = postings_resp.get("result", {}).get("postings", [])

        # 统计
        stats = {
            "total": len(postings),
            "in_transit": 0,
            "delivered": 0,
            "exception": 0,
            "avg_days": 0,
        }

        days_list = []

        for posting in postings:
            tracking_number = posting.get("tracking_number", "")
            if not tracking_number:
                continue

            shipment = await tracker.track(tracking_number)
            if not shipment:
                continue

            if shipment.status == ShipmentStatus.IN_TRANSIT:
                stats["in_transit"] += 1
            elif shipment.status == ShipmentStatus.DELIVERED:
                stats["delivered"] += 1
            elif shipment.has_exception:
                stats["exception"] += 1

            if shipment.actual_days > 0:
                days_list.append(shipment.actual_days)

        if days_list:
            stats["avg_days"] = round(sum(days_list) / len(days_list), 1)

        # 推送摘要
        title = "📦 每日物流摘要"
        content = f"**日期**: {datetime.now().strftime('%Y-%m-%d')}\n\n"
        content += f"**订单总数**: {stats['total']}\n"
        content += f"**运输中**: {stats['in_transit']}\n"
        content += f"**已签收**: {stats['delivered']}\n"
        content += f"**异常订单**: {stats['exception']}\n"
        content += f"**平均时效**: {stats['avg_days']}天\n"

        await send_alert(title, content)
        logger.info("物流摘要已推送")

    except Exception as e:
        logger.error(f"物流摘要任务失败: {e}")


async def full_automation_job(mode: str = "conservative"):
    """
    全自动化运营任务 — 真正的自动化

    自动完成：选品 → 内容生成 → 上架 → 监控

    Args:
        mode: 运行模式
            - conservative: 保守模式，仅生成报告不自动上架
            - balanced: 平衡模式，自动执行低风险操作
            - aggressive: 激进模式，尽可能自动化所有操作
    """
    from app.services.auto_engine import OzonAutoEngine, AutoConfig, AutoMode
    from app.services.metrics_service import metrics_collector

    try:
        logger.info(f"开始全自动化运营任务 (模式: {mode})...")

        # 解析模式
        mode_map = {
            "conservative": AutoMode.CONSERVATIVE,
            "balanced": AutoMode.BALANCED,
            "aggressive": AutoMode.AGGRESSIVE,
        }
        auto_mode = mode_map.get(mode.lower(), AutoMode.CONSERVATIVE)

        # 创建配置
        config = AutoConfig(mode=auto_mode)

        # 运行自动化
        engine = OzonAutoEngine(config)
        result = await engine.run_full_automation()

        # 记录指标
        metrics_collector.record_request(
            method="AUTO",
            endpoint="/api/ops/automation/run",
            status=200 if result.get("status") == "completed" else 500,
            duration=result.get("duration_seconds", 0),
        )

        # 推送报告
        title = "🤖 全自动化运营报告"
        content = f"**时间**: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
        content += f"**模式**: {mode}\n"
        content += f"**状态**: {'✅ 成功' if result.get('status') == 'completed' else '❌ 失败'}\n"
        content += f"**耗时**: {result.get('duration_seconds', 0):.1f}秒\n\n"

        if result.get("total_published", 0) > 0:
            content += f"**上架商品**: {result['total_published']} 个\n"

        if result.get("errors"):
            content += f"\n**错误**: {len(result['errors'])} 个\n"
            for err in result["errors"][:3]:
                content += f"  • {err}\n"

        await send_alert(title, content)

        logger.info(f"全自动化任务完成: 发布{result.get('total_published', 0)}个商品")
        return result

    except Exception as e:
        logger.error(f"全自动化任务失败: {e}")
        return {"status": "error", "error": str(e)}


def start_scheduler():
    """启动所有定时任务"""
    # 汇率检查 — 每4小时
    scheduler.add_job(
        check_exchange_rate_job,
        IntervalTrigger(hours=4),
        id="exchange_check",
        name="汇率监控",
        replace_existing=True,
        next_run_time=datetime.now(),
    )

    # 选品日报 — 每天早8点
    scheduler.add_job(
        daily_selection_report_job,
        CronTrigger(hour=8, minute=0),
        id="daily_selection_report",
        name="每日选品日报",
        replace_existing=True,
    )

    # 多维度选品 — 每天早8:30
    scheduler.add_job(
        multi_dim_selection_job,
        CronTrigger(hour=8, minute=30),
        id="multi_dim_selection",
        name="多维度选品分析",
        replace_existing=True,
    )

    # 每日摘要 — 工作日早9点
    scheduler.add_job(
        daily_summary_job,
        CronTrigger(hour=9, minute=7, day_of_week="mon-fri"),
        id="daily_summary",
        name="每日运营摘要",
        replace_existing=True,
    )

    # 竞品价格监控 — 每6小时
    scheduler.add_job(
        competitor_price_monitor_job,
        IntervalTrigger(hours=6),
        id="competitor_price_monitor",
        name="竞品价格监控",
        replace_existing=True,
    )

    # 自动调价检查 — 每天早7点
    scheduler.add_job(
        auto_pricing_adjustment_job,
        CronTrigger(hour=7, minute=0),
        id="auto_pricing_adjustment",
        name="自动调价检查",
        replace_existing=True,
    )

    # 物流异常监控 — 每6小时
    scheduler.add_job(
        logistics_monitor_job,
        CronTrigger(hour="*/6", minute=0),
        id="logistics_monitor",
        name="物流异常监控",
        replace_existing=True,
    )

    # 每日物流摘要 — 每天晚6点
    scheduler.add_job(
        delivery_summary_job,
        CronTrigger(hour=18, minute=0),
        id="delivery_summary",
        name="每日物流摘要",
        replace_existing=True,
    )

    # 全自动化运营 — 每天早6点（选品上架）
    scheduler.add_job(
        full_automation_job,
        CronTrigger(hour=6, minute=0),
        id="full_automation",
        name="全自动化运营",
        replace_existing=True,
    )

    scheduler.start()
    logger.info("定时任务调度器已启动 (9个任务)")


def stop_scheduler():
    scheduler.shutdown(wait=False)


async def run_job_now(job_id: str, **kwargs) -> dict:
    """
    手动触发定时任务

    Args:
        job_id: 任务ID
        **kwargs: 任务参数（如 auto_execute=True）

    Returns:
        执行结果
    """
    job_functions = {
        "exchange_check": check_exchange_rate_job,
        "daily_selection_report": daily_selection_report_job,
        "multi_dim_selection": multi_dim_selection_job,
        "daily_summary": daily_summary_job,
        "competitor_price_monitor": competitor_price_monitor_job,
        "auto_pricing_adjustment": lambda: auto_pricing_adjustment_job(**kwargs),
        "logistics_monitor": logistics_monitor_job,
        "delivery_summary": delivery_summary_job,
        "full_automation": lambda: full_automation_job(**kwargs),
    }

    if job_id not in job_functions:
        raise ValueError(f"未知任务: {job_id}")

    logger.info(f"手动触发任务: {job_id} (参数: {kwargs})")
    start_time = datetime.now()

    try:
        # 调用任务函数
        result = job_functions[job_id]()

        # 如果是协程，等待完成
        if asyncio.iscoroutine(result):
            await result

        duration = (datetime.now() - start_time).total_seconds()
        return {
            "success": True,
            "job_id": job_id,
            "duration_seconds": round(duration, 2),
            "message": "任务执行成功",
            "params": kwargs,
        }
    except Exception as e:
        duration = (datetime.now() - start_time).total_seconds()
        logger.error(f"任务执行失败: {job_id} - {e}")
        return {
            "success": False,
            "job_id": job_id,
            "duration_seconds": round(duration, 2),
            "error": str(e),
        }


async def run_auto_pricing_with_execute() -> dict:
    """
    运行自动调价任务（自动执行模式）

    用于定时任务或手动触发，支持自动执行调价
    """
    return await auto_pricing_adjustment_job(auto_execute=False)


def get_job_status(job_id: str) -> dict:
    """获取任务状态"""
    job = scheduler.get_job(job_id)
    if not job:
        return {"status": "not_found", "job_id": job_id}

    return {
        "status": "scheduled",
        "job_id": job.id,
        "name": job.name,
        "next_run": job.next_run_time.isoformat() if job.next_run_time else None,
        "pending": scheduler.get_job(job_id) is not None,
    }