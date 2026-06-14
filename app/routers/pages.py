from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from jinja2 import Environment, FileSystemLoader
from pathlib import Path

router = APIRouter(tags=["pages"])

TEMPLATE_DIR = Path(__file__).parent.parent / "templates"


def format_number(value, decimals=0):
    """Format number with locale"""
    try:
        return f"{int(value):,}"
    except:
        return str(value)


jinja_env = Environment(
    loader=FileSystemLoader(str(TEMPLATE_DIR)),
    autoescape=True
)
jinja_env.filters['format_number'] = format_number
jinja_env.filters['round'] = lambda v, n=0: round(float(v), n) if v else 0


def render_template(name: str, context: dict) -> str:
    """Render Jinja2 template"""
    template = jinja_env.get_template(name)
    return template.render(**context)


def get_base_context(request: Request, title: str = ""):
    """Get base context for all pages"""
    return {
        "request": request,
        "now": "",
        "exchange_rate": 12.5,
        "engine_status": "stopped",
        "page_title": title,
        "steps": [
            {'name': '数据分析', 'icon': 'fa-chart-pie', 'desc': 'VK+Yandex+抖音'},
            {'name': '1688供应', 'icon': 'fa-box', 'desc': '采购价获取'},
            {'name': '市场过滤', 'icon': 'fa-filter', 'desc': '竞品数量过滤'},
            {'name': '蓝海推荐', 'icon': 'fa-star', 'desc': 'TOP 5 候选'},
            {'name': '内容生成', 'icon': 'fa-wand-magic-sparkles', 'desc': '俄语本地化'},
            {'name': '图片处理', 'icon': 'fa-image', 'desc': '白底化+优化'},
            {'name': '批量上架', 'icon': 'fa-upload', 'desc': '提交到Ozon'},
        ],
    }


# === 主页和仪表盘 ===

@router.get("/")
async def index(request: Request):
    """主页 - 运营仪表盘"""
    context = {
        "request": request,
        "now": "",
        "exchange_rate": 12.5,
        "engine_status": "stopped",
        "stats": {
            "today_revenue_rub": 0,
            "today_orders": 0,
            "today_profit_rub": 0,
            "total_products": 0,
            "new_today": 0,
            "low_stock_alerts": 0,
            "pending_shipment": 0,
            "avg_margin": 0,
            "avg_acos": 0,
            "active_alerts": 0,
        },
        "top_candidates": [],
        "recent_orders": [],
        "active_alerts": [],
    }
    return HTMLResponse(content=render_template("dashboard.html", context), media_type="text/html; charset=utf-8")


@router.get("/selection")
async def selection_page():
    """Redirect selection entry to the maintained semi-automatic listing workbench."""
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/selection/manual", status_code=302)


@router.get("/dashboard")
async def dashboard_page(request: Request):
    """运营仪表盘"""
    context = {
        "request": request,
        "now": "",
        "exchange_rate": 12.5,
        "engine_status": "stopped",
        "stats": {
            "today_revenue_rub": 0,
            "today_orders": 0,
            "today_profit_rub": 0,
            "total_products": 0,
            "new_today": 0,
            "low_stock_alerts": 0,
            "pending_shipment": 0,
            "avg_margin": 0,
            "avg_acos": 0,
            "active_alerts": 0,
        },
        "top_candidates": [],
        "recent_orders": [],
        "active_alerts": [],
    }
    return HTMLResponse(content=render_template("dashboard.html", context), media_type="text/html; charset=utf-8")


# === 选品流水线 ===

@router.get("/pipeline")
async def pipeline_page():
    """Redirect legacy pipeline page to the maintained semi-automatic listing workbench."""
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/selection/manual", status_code=302)


# === 商品管理 ===

@router.get("/products")
async def products_list_page(request: Request):
    """商品列表页面"""
    context = get_base_context(request, "商品列表")
    return HTMLResponse(content=render_template("products/list.html", context), media_type="text/html; charset=utf-8")


@router.get("/products/create")
async def products_create_page(request: Request):
    """上架新品页面"""
    context = get_base_context(request, "上架新品")
    return HTMLResponse(content=render_template("products/create.html", context), media_type="text/html; charset=utf-8")


# === 运营管理 ===

@router.get("/orders")
async def orders_page(request: Request):
    """订单管理页面"""
    context = get_base_context(request, "订单管理")
    return HTMLResponse(content=render_template("orders/list.html", context), media_type="text/html; charset=utf-8")


@router.get("/inventory")
async def inventory_page(request: Request):
    """库存管理页面"""
    context = get_base_context(request, "库存管理")
    return HTMLResponse(content=render_template("inventory/index.html", context), media_type="text/html; charset=utf-8")


@router.get("/logistics")
async def logistics_page(request: Request):
    """物流追踪页面"""
    context = get_base_context(request, "物流追踪")
    return HTMLResponse(content=render_template("logistics/tracking.html", context), media_type="text/html; charset=utf-8")


@router.get("/ads")
async def ads_page(request: Request):
    """广告投放页面"""
    context = get_base_context(request, "广告投放")
    return HTMLResponse(content=render_template("ads/campaigns.html", context), media_type="text/html; charset=utf-8")


# === 数据分析 ===

@router.get("/reports")
async def reports_page(request: Request):
    """销售报表页面"""
    context = get_base_context(request, "销售报表")
    return HTMLResponse(content=render_template("reports/sales.html", context), media_type="text/html; charset=utf-8")


@router.get("/reports/financial")
async def financial_reports_page(request: Request):
    """财务报表页面"""
    context = get_base_context(request, "财务报表")
    return HTMLResponse(content=render_template("reports/financial.html", context), media_type="text/html; charset=utf-8")


@router.get("/trends")
async def trends_page(request: Request):
    """市场趋势页面"""
    context = get_base_context(request, "市场趋势")
    return HTMLResponse(content=render_template("trends/index.html", context), media_type="text/html; charset=utf-8")


# === 系统 ===

@router.get("/settings")
async def settings_page(request: Request):
    """系统设置页面"""
    context = get_base_context(request, "系统设置")
    return HTMLResponse(content=render_template("settings/index.html", context), media_type="text/html; charset=utf-8")


@router.get("/alerts")
async def alerts_page(request: Request):
    """告警中心页面"""
    context = get_base_context(request, "告警中心")
    return HTMLResponse(content=render_template("alerts/index.html", context), media_type="text/html; charset=utf-8")


# === 半自动选品 ===

@router.get("/selection-test")
async def selection_test_redirect():
    """旧链接重定向到新页面"""
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/selection/manual", status_code=301)


@router.get("/selection/manual")
async def selection_manual_page(request: Request):
    """半自动选品系统 - 手动采集 + 全自动链路"""
    context = get_base_context(request, "半自动选品")
    return HTMLResponse(content=render_template("selection/manual.html", context), media_type="text/html; charset=utf-8")
