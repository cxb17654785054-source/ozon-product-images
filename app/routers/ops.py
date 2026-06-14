# -*- coding: utf-8 -*-
"""Ops API Router"""

import logging
import subprocess
import asyncio
from datetime import datetime
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
import httpx

from app.config import settings
from app.services.wecom_notifier import wecom_notifier
from app.services.metabase_client import MetabaseClient

logger = logging.getLogger("ops_router")
router = APIRouter(prefix="/api/ops", tags=["ops"])


def _redact_url_token(url: str) -> str:
    if not url or "token=" not in url:
        return url
    prefix = url.split("token=", 1)[0]
    return f"{prefix}token=REDACTED"


class WeComNotifyRequest(BaseModel):
    content: str
    title: Optional[str] = None
    level: str = "info"
    mentioned_list: Optional[List[str]] = None


# ============================================================
# Chrome/Edge CDP 管理（支持双浏览器）
# ============================================================

CDP_PORT = 9222
CDP_URL = f"http://localhost:{CDP_PORT}"

# 浏览器配置
BROWSER_CONFIGS = {
    "chrome": {
        "exe_paths": [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ],
        "profile_dir": "chrome_cdp_profile",
        "process_name": "chrome.exe",
    },
    "edge": {
        "exe_paths": [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        ],
        "profile_dir": "edge_cdp_profile",
        "process_name": "msedge.exe",
    },
}


@router.get("/chrome-cdp/status")
async def get_chrome_cdp_status():
    """检查浏览器 CDP 状态（支持 Chrome 和 Edge）"""
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            resp = await client.get(f"{CDP_URL}/json/version")
            if resp.status_code == 200:
                data = resp.json()
                browser_version = data.get("Browser", "unknown")
                # 判断是 Chrome 还是 Edge
                browser_type = "edge" if "Edg" in browser_version else "chrome"
                return {
                    "running": True,
                    "port": CDP_PORT,
                    "version": browser_version,
                    "browser_type": browser_type,
                    "websocket": data.get("webSocketDebuggerUrl", ""),
                }
    except Exception:
        pass

    return {
        "running": False,
        "port": CDP_PORT,
        "version": None,
        "browser_type": None,
        "websocket": None,
    }


@router.get("/test-nodejs")
async def test_nodejs_connection():
    """测试与 Node.js 服务的连接"""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get("http://localhost:8001/api/ozon-session")
            return {"status": "connected", "response": resp.json()}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.get("/market-data/diagnostics")
async def get_market_data_diagnostics(
    keyword: str = Query(..., min_length=1, max_length=200),
):
    """Diagnose why a keyword cannot produce usable selection market data."""
    from app.services.market_data_diagnostics import diagnose_market_data_sources

    return await diagnose_market_data_sources(keyword.strip())


@router.get("/ozon-seller/session")
async def get_ozon_seller_session():
    """
    检查 Ozon Seller 登录状态

    返回:
    - has_page: 是否有 Ozon Seller 页面
    - is_logged_in: 是否已登录
    - needs_login: 是否需要重新登录
    - message: 状态说明
    """
    try:
        from app.services.ozon_session_manager import check_ozon_session

        status = await check_ozon_session()
        status["page_url"] = _redact_url_token(status.get("page_url", ""))
        logger.info(f"Session check result from Chrome CDP: {status}")
        return status
    except Exception as e:
        logger.error(f"Failed to check session via Chrome CDP: {e}")
        return {
            "has_page": False,
            "is_logged_in": False,
            "page_url": "",
            "needs_login": True,
            "message": f"会话检查服务不可用: {str(e)}"
        }


@router.post("/ozon-seller/refresh")
async def refresh_ozon_seller_session():
    """
    刷新 Ozon Seller 页面以保持会话活跃

    如果会话已过期，返回需要重新登录的提示
    """
    from app.services.ozon_session_manager import ozon_session_manager

    # 找到 Ozon Seller 页面并刷新
    try:
        pages = await ozon_session_manager._get_cdp_pages()
        for page in pages:
            if "seller.ozon.ru" in page.get("url", ""):
                # 使用 webSocketDebuggerUrl 而不是 page id
                ws_url = page.get("webSocketDebuggerUrl")
                if ws_url:
                    import websockets
                    import json as json_module

                    async with websockets.connect(ws_url) as ws:
                        # 刷新页面
                        await ws.send(json_module.dumps({
                            "id": 1,
                            "method": "Page.reload",
                            "params": {"ignoreCache": False}
                        }))

                    # 等待页面加载
                    await asyncio.sleep(2)
                    # 重新检查登录状态
                    status = await ozon_session_manager.check_session()
                    return {
                        "success": True,
                        "message": "页面已刷新",
                        **status
                    }

        return {
            "success": False,
            "message": "未找到 Ozon Seller 页面，请先打开 seller.ozon.ru"
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"刷新失败: {str(e)}"
        }


@router.get("/ozon-seller/instructions")
async def get_ozon_login_instructions():
    """获取 Ozon Seller 登录操作指引"""
    from app.services.ozon_session_manager import ozon_session_manager
    return {
        "instructions": ozon_session_manager.get_login_instructions()
    }


@router.get("/browser/available")
async def get_available_browsers():
    """获取可用的浏览器列表"""
    import os
    available = []
    for browser_type, config in BROWSER_CONFIGS.items():
        for path in config["exe_paths"]:
            if os.path.exists(path):
                available.append({
                    "type": browser_type,
                    "path": path,
                })
                break
    return {"browsers": available}


class StartBrowserRequest(BaseModel):
    browser_type: str = "chrome"  # chrome 或 edge


@router.post("/browser/start")
async def start_browser(req: StartBrowserRequest = None):
    """
    启动浏览器调试模式（支持 Chrome 和 Edge）

    默认使用 Chrome，可指定 browser_type=edge 使用 Edge
    """
    browser_type = req.browser_type if req else "chrome"

    if browser_type not in BROWSER_CONFIGS:
        raise HTTPException(status_code=400, detail=f"不支持的浏览器类型: {browser_type}")

    config = BROWSER_CONFIGS[browser_type]

    # 先检查是否已运行
    try:
        async with httpx.AsyncClient(timeout=2) as client:
            resp = await client.get(f"{CDP_URL}/json/version")
            if resp.status_code == 200:
                return {
                    "success": True,
                    "message": f"{browser_type.capitalize()} 已在运行",
                    "browser_type": browser_type,
                    "already_running": True,
                }
    except Exception:
        pass

    # 查找浏览器可执行文件
    import os
    browser_exe = None
    for path in config["exe_paths"]:
        if os.path.exists(path):
            browser_exe = path
            break

    if not browser_exe:
        raise HTTPException(status_code=400, detail=f"未找到 {browser_type.capitalize()} 浏览器")

    try:
        # 先尝试关闭同类型浏览器进程（否则调试端口不生效）
        try:
            subprocess.run(["taskkill", "/F", "/IM", config["process_name"]],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
            await asyncio.sleep(1)
        except Exception:
            pass

        # 浏览器调试模式使用固定用户数据目录（保留扩展和登录状态）
        user_data_dir = os.path.join(os.path.dirname(__file__), "..", "..", "app", "data", config["profile_dir"])
        os.makedirs(user_data_dir, exist_ok=True)

        # 扩展路径
        extension_path = os.path.join(os.path.dirname(__file__), "..", "..", "browser-extension")
        extension_path = os.path.abspath(extension_path)

        # 启动浏览器调试模式
        subprocess.Popen([
            browser_exe,
            f"--remote-debugging-port={CDP_PORT}",
            f"--user-data-dir={user_data_dir}",
            "--remote-allow-origins=*",
            f"--load-extension={extension_path}",
            "--new-window",
            "https://detail.1688.com",
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        # 等待启动
        await asyncio.sleep(3)

        # 验证是否启动成功
        try:
            async with httpx.AsyncClient(timeout=3) as client:
                resp = await client.get(f"{CDP_URL}/json/version")
                if resp.status_code == 200:
                    return {
                        "success": True,
                        "message": f"{browser_type.capitalize()} 启动成功",
                        "browser_type": browser_type,
                        "already_running": False,
                    }
        except Exception:
            pass

        return {
            "success": True,
            "message": f"{browser_type.capitalize()} 启动命令已发送，请稍后刷新页面检查状态",
            "browser_type": browser_type,
            "already_running": False,
        }

    except Exception as e:
        logger.error(f"启动 {browser_type} 失败: {e}")
        raise HTTPException(status_code=500, detail=f"启动失败: {str(e)}")


@router.post("/chrome-cdp/start")
async def start_chrome_cdp():
    """启动 Chrome 调试模式（兼容旧接口）"""
    return await start_browser(StartBrowserRequest(browser_type="chrome"))


@router.post("/edge-cdp/start")
async def start_edge_cdp():
    """启动 Edge 调试模式"""
    return await start_browser(StartBrowserRequest(browser_type="edge"))


@router.post("/browser/open-ozon-seller")
async def open_ozon_seller_page():
    """在 CDP 浏览器中打开 Ozon Seller 登录页（新标签页）"""
    try:
        import websockets
        import json as json_module

        async with httpx.AsyncClient(timeout=3) as client:
            # 获取浏览器级别的 WebSocket URL（而不是页面级别的）
            resp = await client.get(f"{CDP_URL}/json/version")
            if resp.status_code != 200:
                return {"success": False, "message": "无法连接浏览器"}

            version_info = resp.json()
            ws_url = version_info.get("webSocketDebuggerUrl")
            if not ws_url:
                return {"success": False, "message": "无法获取浏览器 WebSocket 连接"}

            # 通过浏览器级别的 CDP 创建新标签页
            async with websockets.connect(ws_url) as ws:
                # 创建新标签页
                msg = {
                    "id": 1,
                    "method": "Target.createTarget",
                    "params": {
                        "url": "https://seller.ozon.ru/app/analytics/what-to-sell/all-queries"
                    }
                }
                await ws.send(json_module.dumps(msg))

                # 等待响应
                response = await asyncio.wait_for(ws.recv(), timeout=10)

            return {
                "success": True,
                "message": "已在新标签页打开 Ozon Seller",
                "url": "https://seller.ozon.ru/"
            }

    except Exception as e:
        logger.error(f"打开 Ozon Seller 失败: {e}")
        return {"success": False, "message": str(e)}


@router.post("/chrome-cdp/open-1688")
async def open_1688_page():
    """在 Chrome CDP 中打开 1688 页面（新标签页）"""
    try:
        import websockets
        import json as json_module

        async with httpx.AsyncClient(timeout=3) as client:
            # 获取浏览器级别的 WebSocket URL（而不是页面级别的）
            resp = await client.get(f"{CDP_URL}/json/version")
            if resp.status_code != 200:
                raise HTTPException(status_code=400, detail="无法连接浏览器")

            version_info = resp.json()
            ws_url = version_info.get("webSocketDebuggerUrl")
            if not ws_url:
                raise HTTPException(status_code=400, detail="无法获取浏览器 WebSocket 连接")

            # 通过浏览器级别的 CDP 创建新标签页
            async with websockets.connect(ws_url) as ws:
                msg = {
                    "id": 1,
                    "method": "Target.createTarget",
                    "params": {"url": "https://detail.1688.com"}
                }
                await ws.send(json_module.dumps(msg))

            return {"success": True, "message": "已在新标签页打开 1688 页面"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"打开页面失败: {str(e)}")


# ============================================================
# 企业微信通知
# ============================================================


@router.post("/wecom/notify")
async def send_wecom_notify(request: WeComNotifyRequest):
    if not settings.wecom_webhook_url and not settings.wecom_corp_id:
        raise HTTPException(status_code=400, detail="WeCom not configured")
    wecom_notifier.webhook_url = settings.wecom_webhook_url
    wecom_notifier.corp_id = settings.wecom_corp_id
    wecom_notifier.agent_id = settings.wecom_agent_id
    wecom_notifier.agent_secret = settings.wecom_agent_secret
    try:
        if request.title:
            success = await wecom_notifier.send_alert(request.title, request.content, request.level)
        else:
            success = await wecom_notifier.send_text(request.content, request.mentioned_list)
        return {"success": success}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/wecom/status")
async def get_wecom_status():
    return {
        "configured": bool(settings.wecom_webhook_url or settings.wecom_corp_id),
        "webhook_configured": bool(settings.wecom_webhook_url),
    }


@router.get("/dashboards")
async def list_dashboards():
    """列出所有看板，包括Metabase看板"""
    dashboards = [
        {"id": "sales", "name": "销售概览", "source": "internal", "url": "/api/ops/dashboards/sales"},
        {"id": "products", "name": "商品分析", "source": "internal", "url": "/api/ops/dashboards/products"},
        {"id": "ads", "name": "广告绩效", "source": "internal", "url": "/api/ops/dashboards/ads"},
        {"id": "logistics", "name": "物流追踪", "source": "internal", "url": "/api/ops/dashboards/logistics"},
        {"id": "profit", "name": "利润分析", "source": "internal", "url": "/api/ops/dashboards/profit"},
    ]

    # 如果配置了Metabase，添加Metabase看板
    if settings.metabase_url:
        try:
            client = MetabaseClient(
                metabase_url=settings.metabase_url,
                api_key=settings.metabase_api_key,
            )
            metabase_dashboards = await client.get_dashboards()
            for db in metabase_dashboards[:10]:  # 最多显示10个
                dashboards.append({
                    "id": f"metabase_{db.get('id')}",
                    "name": db.get('name', 'Unnamed'),
                    "source": "metabase",
                    "url": db.get('id'),
                    "description": db.get('description', ''),
                })
        except Exception as e:
            logger.warning(f"获取Metabase看板失败: {e}")

    return {
        "configured": bool(settings.metabase_url),
        "metabase_url": settings.metabase_url or None,
        "total": len(dashboards),
        "dashboards": dashboards,
    }


@router.get("/dashboards/{dashboard_id}")
async def get_dashboard_data(dashboard_id: str) -> Dict[str, Any]:
    """获取看板数据"""
    # 内置看板数据
    if dashboard_id == "sales":
        return await _get_sales_overview()
    elif dashboard_id == "products":
        return await _get_product_analysis()
    elif dashboard_id == "ads":
        return await _get_ad_performance()
    elif dashboard_id == "logistics":
        return await _get_logistics_overview()
    elif dashboard_id == "profit":
        return await _get_profit_analysis()
    elif dashboard_id.startswith("metabase_"):
        # Metabase看板
        try:
            mb_id = int(dashboard_id.split("_")[1])
            client = MetabaseClient(
                metabase_url=settings.metabase_url,
                api_key=settings.metabase_api_key,
            )
            return await client.get_dashboard(mb_id)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Metabase看板获取失败: {e}")
    else:
        raise HTTPException(status_code=404, detail="看板不存在")


@router.get("/dashboards/embed/{dashboard_id}")
async def get_dashboard_embed_url(dashboard_id: str, expiration: int = 3600):
    """获取看板嵌入链接"""
    client = MetabaseClient(
        metabase_url=settings.metabase_url,
        api_key=settings.metabase_api_key,
    )
    mb_id = int(dashboard_id.split("_")[1]) if dashboard_id.startswith("metabase_") else None

    if not mb_id:
        raise HTTPException(status_code=400, detail="无效的看板ID")

    embed_url = client.generate_embed_url(dashboard_id=mb_id, expiration=expiration)
    return {"embed_url": embed_url, "expires_in": expiration}


async def _get_sales_overview() -> Dict[str, Any]:
    """获取销售概览数据"""
    from datetime import timedelta
    from app.database import get_session

    async with get_session() as session:
        # 查询最近30天的订单统计
        thirty_days_ago = datetime.now() - timedelta(days=30)

        # 这里简化处理，实际应该查询数据库
        return {
            "title": "销售概览",
            "period": "最近30天",
            "metrics": {
                "total_orders": 0,
                "total_revenue_rub": 0,
                "avg_order_value": 0,
                "top_categories": [],
            },
            "charts": [],
        }


async def _get_product_analysis() -> Dict[str, Any]:
    """获取商品分析数据"""
    return {
        "title": "商品分析",
        "metrics": {
            "total_products": 0,
            "active_products": 0,
            "out_of_stock": 0,
            "avg_margin": 0,
        },
        "top_products": [],
    }


async def _get_ad_performance() -> Dict[str, Any]:
    """获取广告绩效数据"""
    return {
        "title": "广告绩效",
        "metrics": {
            "total_spend_rub": 0,
            "total_revenue_rub": 0,
            "avg_acos": 0,
            "avg_roas": 0,
        },
        "campaigns": [],
    }


async def _get_logistics_overview() -> Dict[str, Any]:
    """获取物流概览数据"""
    return {
        "title": "物流概览",
        "metrics": {
            "in_transit": 0,
            "delivered": 0,
            "exceptions": 0,
            "avg_delivery_days": 0,
        },
        "recent_tracking": [],
    }


async def _get_profit_analysis() -> Dict[str, Any]:
    """获取利润分析数据"""
    return {
        "title": "利润分析",
        "metrics": {
            "total_profit_rub": 0,
            "avg_profit_rate": 0,
            "profit_by_category": [],
        },
    }


@router.get("/system/status")
async def get_system_status():
    from app.services.ozon_api import OzonAPIClient
    from app.services.metrics_service import get_metrics_stats
    from data.cache.cache_layer import get_cache_stats

    ozon = OzonAPIClient()
    metrics_stats = get_metrics_stats()
    cache_stats = get_cache_stats()

    return {
        "app": {"name": settings.app_name, "version": settings.app_version},
        "api_keys": {
            "ozon": ozon.is_configured(),
            "minimax": bool(settings.minimax_api_key),
            "feishu": bool(settings.feishu_webhook_url),
            "metabase": bool(settings.metabase_url),
        },
        "metrics": metrics_stats,
        "cache": cache_stats,
        "config": {
            "use_postgres": settings.use_postgres,
            "debug": settings.debug,
        },
    }


@router.get("/scheduler/jobs")
async def list_scheduler_jobs():
    from app.services.scheduler import scheduler
    jobs = []
    for job in scheduler.get_jobs():
        jobs.append({
            "id": job.id,
            "name": job.name,
            "next_run": str(job.next_run_time) if hasattr(job, 'next_run_time') and job.next_run_time else None,
        })
    return {"total": len(jobs), "jobs": jobs}


@router.post("/scheduler/jobs/{job_id}/run")
async def run_scheduler_job(job_id: str):
    """手动触发定时任务"""
    from app.services.scheduler import run_job_now

    try:
        await run_job_now(job_id)
        return {"success": True, "job_id": job_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/data/import/status")
async def get_import_status():
    from pathlib import Path
    chanmama_dir = Path(__file__).parent.parent.parent / "data" / "chanmama_exports"
    files = list(chanmama_dir.glob("*.xlsx")) if chanmama_dir.exists() else []
    return {
        "chanmama": {
            "files_available": len(files),
            "files": [f.name for f in files[:10]],  # 最多显示10个
        }
    }


@router.get("/alerts/recent")
async def get_recent_alerts(limit: int = 10):
    """获取最近的告警记录"""
    from pathlib import Path
    import json

    alerts_file = Path(__file__).parent.parent.parent / "data" / "alerts.json"
    if alerts_file.exists():
        try:
            alerts = json.loads(alerts_file.read_text())
            return {"alerts": alerts[:limit]}
        except Exception:
            pass

    return {"alerts": []}


# ─────────────────────────────────────────────────────────────────────────────
# 全自动运营引擎 API
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/automation/run")
async def run_full_automation(
    mode: str = "conservative",
    auto_publish: bool = False,
) -> Dict[str, Any]:
    """
    一键运行完整自动化流程

    真正的自动化 - 无需人工干预

    Args:
        mode: 运行模式 (conservative/balanced/aggressive)
            - conservative: 仅告警，不自动执行
            - balanced: 建议+自动执行低风险操作
            - aggressive: 尽可能自动化所有操作
        auto_publish: 是否自动上架商品
    """
    from app.services.auto_engine import OzonAutoEngine, AutoConfig, AutoMode

    # 解析模式
    mode_map = {
        "conservative": AutoMode.CONSERVATIVE,
        "balanced": AutoMode.BALANCED,
        "aggressive": AutoMode.AGGRESSIVE,
    }
    auto_mode = mode_map.get(mode.lower(), AutoMode.CONSERVATIVE)

    # 创建配置
    config = AutoConfig(mode=auto_mode)
    if not auto_publish:
        config.auto_publish_enabled = False

    # 运行自动化
    engine = OzonAutoEngine(config)
    result = await engine.run_full_automation()

    return result


@router.post("/automation/start-continuous")
async def start_continuous_automation(
    interval_hours: int = 4,
    mode: str = "conservative",
) -> Dict[str, Any]:
    """
    启动持续自动化运行

    后台持续运行，定期执行自动化操作

    Args:
        interval_hours: 执行间隔（小时）
        mode: 运行模式
    """
    from app.services.auto_engine import OzonAutoEngine, AutoConfig, AutoMode
    import asyncio

    mode_map = {
        "conservative": AutoMode.CONSERVATIVE,
        "balanced": AutoMode.BALANCED,
        "aggressive": AutoMode.AGGRESSIVE,
    }
    auto_mode = mode_map.get(mode.lower(), AutoMode.CONSERVATIVE)

    config = AutoConfig(mode=auto_mode)
    engine = OzonAutoEngine(config)

    # 在后台启动持续运行
    asyncio.create_task(engine.run_continuous_loop(interval_hours))

    return {
        "success": True,
        "message": f"持续自动化已启动 (间隔{interval_hours}小时, 模式{mode})",
        "mode": mode,
        "interval_hours": interval_hours,
    }


@router.get("/automation/engine/status")
async def get_auto_engine_status() -> Dict[str, Any]:
    """获取自动化引擎状态"""
    from app.services.auto_engine import auto_engine

    return {
        "running": auto_engine._running,
        "last_selection_run": auto_engine._last_selection_run,
        "published_today": auto_engine._published_today,
        "config": {
            "auto_selection": auto_engine.config.auto_selection_enabled,
            "auto_publish": auto_engine.config.auto_publish_enabled,
            "auto_pricing": auto_engine.config.auto_pricing_enabled,
            "mode": auto_engine.config.mode.value,
            "max_daily_publish": auto_engine.config.max_daily_publish,
            "min_blue_score": auto_engine.config.min_blue_score,
        },
    }


@router.post("/automation/engine/stop")
async def stop_auto_engine() -> Dict[str, Any]:
    """停止自动化引擎"""
    from app.services.auto_engine import auto_engine

    auto_engine.stop()
    return {"success": True, "message": "自动化引擎已停止"}


@router.post("/automation/selection/run")
async def run_auto_selection() -> Dict[str, Any]:
    """单独运行自动选品"""
    from app.services.auto_engine import OzonAutoEngine, AutoConfig

    engine = OzonAutoEngine(AutoConfig())
    result = await engine._auto_selection()
    return result


@router.post("/automation/publish/run")
async def run_auto_publish(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    单独运行自动上架

    Args:
        items: 待上架商品列表
    """
    from app.services.auto_engine import OzonAutoEngine, AutoConfig, AutoMode

    config = AutoConfig(mode=AutoMode.BALANCED)
    engine = OzonAutoEngine(config)
    result = await engine._auto_publish(items)
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 自动化监控面板
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/automation/status")
async def get_automation_status() -> Dict[str, Any]:
    """
    获取自动化系统整体状态

    包含：
    - Pipeline执行状态
    - 广告优化器状态
    - 定时任务状态
    - 熔断保护状态
    """
    from app.services.ad_optimizer import OzonAdOptimizer
    from app.services.metrics_service import get_metrics_stats
    from data.cache.cache_layer import get_cache_stats

    optimizer = OzonAdOptimizer()
    metrics = get_metrics_stats()
    cache = get_cache_stats()
    cb_stats = optimizer.get_circuit_breaker_stats()

    return {
        "timestamp": datetime.now().isoformat(),
        "pipeline": {
            "status": "active",
            "last_run": None,  # TODO: 关联实际运行记录
        },
        "ad_optimizer": {
            "data_source": "real" if optimizer._use_real_api else "mock",
            "circuit_breaker": cb_stats,
        },
        "metrics": metrics,
        "cache": cache,
        "scheduler": {
            "active_jobs": len([j for j in _get_scheduler().get_jobs()]),
            "jobs": [
                {"id": j.id, "name": j.name, "next_run": str(j.next_run_time) if j.next_run_time else None}
                for j in _get_scheduler().get_jobs()[:8]
            ],
        },
    }


@router.get("/automation/audit-log")
async def get_automation_audit_log(limit: int = 50) -> Dict[str, Any]:
    """
    获取自动化操作审计日志

    包含所有自动化操作的执行记录
    """
    from pathlib import Path

    audit_file = Path(__file__).parent.parent.parent / "data" / "automation_audit.json"
    if audit_file.exists():
        try:
            import json
            logs = json.loads(audit_file.read_text())
            return {
                "total": len(logs),
                "logs": logs[:limit],
            }
        except Exception:
            pass

    return {"total": 0, "logs": []}


@router.post("/automation/audit-log")
async def add_audit_log_entry(
    action: str,
    details: Dict[str, Any],
    result: str = "success",
) -> Dict[str, Any]:
    """
    添加审计日志条目

    由自动化任务调用，记录所有操作
    """
    from pathlib import Path
    import json

    audit_file = Path(__file__).parent.parent.parent / "data" / "automation_audit.json"

    # 读取现有日志
    logs = []
    if audit_file.exists():
        try:
            logs = json.loads(audit_file.read_text())
        except Exception:
            pass

    # 添加新条目
    entry = {
        "timestamp": datetime.now().isoformat(),
        "action": action,
        "details": details,
        "result": result,
    }
    logs.insert(0, entry)

    # 保留最近1000条
    logs = logs[:1000]

    # 保存
    audit_file.parent.mkdir(parents=True, exist_ok=True)
    audit_file.write_text(json.dumps(logs, ensure_ascii=False, indent=2))

    return {"success": True, "entry": entry}


@router.get("/automation/ad-stats")
async def get_ad_optimizer_stats() -> Dict[str, Any]:
    """获取广告优化器统计数据"""
    from app.services.ad_optimizer import OzonAdOptimizer

    optimizer = OzonAdOptimizer()
    cb_stats = optimizer.get_circuit_breaker_stats()

    return {
        "circuit_breaker": cb_stats,
        "acos_threshold": optimizer.DEFAULT_ACOS_THRESHOLD,
        "excellent_acos": optimizer.EXCELLENT_ACOS,
        "bid_increase_pct": optimizer.BID_INCREASE_PCT,
        "bid_decrease_pct": optimizer.BID_DECREASE_PCT,
        "max_adjustment_pct": optimizer.MAX_BID_ADJUSTMENT_PCT,
    }


@router.post("/automation/ad-optimize")
async def trigger_ad_optimization(
    auto_apply: bool = False,
    campaign_ids: List[str] = None,
) -> Dict[str, Any]:
    """
    手动触发广告优化

    Args:
        auto_apply: 是否自动应用（默认False，仅生成报告）
        campaign_ids: 指定活动ID列表（可选）
    """
    from app.services.ad_optimizer import OzonAdOptimizer

    optimizer = OzonAdOptimizer()

    # 生成优化报告
    report = await optimizer.analyze_ad_performance(campaign_ids)

    # 如果auto_apply，执行优化
    if auto_apply:
        actions = await optimizer.auto_optimize_campaigns(
            threshold_acos=optimizer.DEFAULT_ACOS_THRESHOLD,
            dry_run=False,
        )

        return {
            "success": True,
            "mode": "auto_apply",
            "report": report,
            "actions_executed": len(actions.get("actions", [])),
            "actions": actions,
        }

    return {
        "success": True,
        "mode": "report_only",
        "report": report,
        "recommendations": report.get("problem_campaigns", [])[:5],
    }


@router.get("/pipeline/monitor")
async def get_pipeline_monitor() -> Dict[str, Any]:
    """获取选品流水线监控数据"""
    from selection.pipeline_engine import ProductSelectionPipeline

    # 获取最近的上架记录
    from pathlib import Path
    upload_dir = Path(__file__).parent.parent.parent / "data" / "uploads"
    recent_files = []
    if upload_dir.exists():
        files = sorted(upload_dir.glob("ozon_products_*.xlsx"), key=lambda x: x.stat().st_mtime, reverse=True)
        recent_files = [
            {"name": f.name, "created": f.stat().st_ctime}
            for f in files[:10]
        ]

    return {
        "recent_uploads": recent_files,
        "total_uploads": len(recent_files),
        "pipeline_status": "ready",
    }


def _get_scheduler():
    """延迟导入scheduler避免循环导入"""
    from app.services.scheduler import scheduler
    return scheduler
