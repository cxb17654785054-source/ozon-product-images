# -*- coding: utf-8 -*-
"""
Ozon全自动运营平台 - FastAPI主应用
"""
import sys, io, os, subprocess, asyncio, socket, logging

# 强制UTF-8编码（解决Windows控制台中文乱码）
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

logger = logging.getLogger(__name__)

# Chrome CDP opt-in launch
_chrome_process = None

def _find_chrome():
    candidates = [
        os.path.expandvars(r'%PROGRAMFILES%\Google\Chrome\Application\chrome.exe'),
        os.path.expandvars(r'%PROGRAMFILES(X86)%\Google\Chrome\Application\chrome.exe'),
        os.path.expandvars(r'%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe'),
    ]
    for p in candidates:
        if os.path.isfile(p):
            return p
    import shutil
    return shutil.which('chrome') or shutil.which('google-chrome') or ''

def _is_port_open(port):
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=1):
            return True
    except: return False

async def _ensure_chrome_cdp():
    """Start Chrome CDP with persistent profile only when explicitly enabled."""
    global _chrome_process
    if not settings.auto_start_chrome_cdp:
        logger.info("Chrome CDP auto-start disabled; set AUTO_START_CHROME_CDP=true to enable it")
        return
    if _is_port_open(9222):
        logger.info('Chrome CDP already running on port 9222')
        return
    chrome_path = _find_chrome()
    if not chrome_path:
        logger.warning('Chrome not found, CDP scraper unavailable')
        return
    try:
        # Use persistent profile directory to keep login state
        profile_dir = Path(__file__).parent / 'data' / 'chrome_cdp_profile'
        profile_dir.mkdir(parents=True, exist_ok=True)

        # Extension path for browser automation
        extension_path = Path(__file__).parent.parent / 'browser-extension'

        args = [
            chrome_path,
            '--remote-debugging-port=9222',
            f'--user-data-dir={profile_dir}',
            '--remote-allow-origins=*',
            '--no-first-run',
            '--no-default-browser-check',
            '--new-window',
            'https://seller.ozon.ru/app/analytics/what-to-sell/all-queries',
        ]

        # Add extension if exists
        if extension_path.exists():
            args.append(f'--load-extension={extension_path}')

        _chrome_process = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(20):
            await asyncio.sleep(0.5)
            if _is_port_open(9222):
                logger.info(f'Chrome CDP auto-started with persistent profile (PID: {_chrome_process.pid})')
                return
        logger.warning('Chrome CDP start timeout')
    except Exception as e:
        logger.warning(f'Chrome CDP auto-start failed: {e}')

def _stop_chrome_cdp():
    global _chrome_process
    if _chrome_process:
        try:
            _chrome_process.terminate()
            _chrome_process.wait(timeout=3)
        except: _chrome_process.kill()
        _chrome_process = None
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import init_db
from app.routers import profit, pricing, exchange, products, pages, alerts, selection, ozon_api, logistics, automation, localization, image, trends, ops, pipeline, loss_prevention, collection, ali_direct, keyword, listing_preflight
from app.services.scheduler import start_scheduler, stop_scheduler
from app.services.metrics_service import metrics_endpoint, track_request_middleware
from app.services.ozon_api import close_shared_client
from app.security import verify_api_key

BASE_DIR = Path(__file__).parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await _ensure_chrome_cdp()
    start_scheduler()
    yield
    stop_scheduler()
    _stop_chrome_cdp()
    await close_shared_client()  # Close shared httpx client on shutdown


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
)

# 确保JSON响应使用UTF-8编码
from fastapi.responses import JSONResponse
class UTF8JSONResponse(JSONResponse):
    def render(self, content) -> bytes:
        return super().render(content).encode('utf-8')

# 注意：不要设置 default_response_class，否则 HTML 页面也会变成 JSON
# app.default_response_class = UTF8JSONResponse

# 请求追踪中间件
@app.middleware("http")
async def metrics_middleware(request, call_next):
    return await track_request_middleware(request, call_next)

# CORS配置 - 支持从配置文件读取
cors_origins = settings.cors_origins.split(",") if settings.cors_origins != "*" else ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API routes - 需要认证的路由
app.include_router(profit.router, dependencies=[Depends(verify_api_key)])
app.include_router(pricing.router, dependencies=[Depends(verify_api_key)])
app.include_router(exchange.router, dependencies=[Depends(verify_api_key)])
app.include_router(products.router, dependencies=[Depends(verify_api_key)])
app.include_router(alerts.router, dependencies=[Depends(verify_api_key)])
app.include_router(selection.router, dependencies=[Depends(verify_api_key)])
app.include_router(ozon_api.router, dependencies=[Depends(verify_api_key)])
app.include_router(logistics.router, dependencies=[Depends(verify_api_key)])
app.include_router(automation.router, dependencies=[Depends(verify_api_key)])
app.include_router(localization.router, dependencies=[Depends(verify_api_key)])
app.include_router(image.router, dependencies=[Depends(verify_api_key)])
app.include_router(trends.router, dependencies=[Depends(verify_api_key)])
app.include_router(ops.router)  # Chrome CDP 状态无需认证
app.include_router(pipeline.router, dependencies=[Depends(verify_api_key)])
app.include_router(loss_prevention.router, dependencies=[Depends(verify_api_key)])
app.include_router(collection.router, dependencies=[Depends(verify_api_key)])
app.include_router(ali_direct.router)
app.include_router(keyword.router, dependencies=[Depends(verify_api_key)])
app.include_router(listing_preflight.router, dependencies=[Depends(verify_api_key)])
app.include_router(pages.router)  # 前端页面无需认证

# Static files & frontend
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
app.mount(
    "/image-assets",
    StaticFiles(directory=str(BASE_DIR.parent / "data" / "collection_images")),
    name="image-assets",
)


@app.get("/api/health")
async def health_check():
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.app_version,
    }


@app.get("/metrics")
async def metrics():
    """Prometheus指标端点"""
    return await metrics_endpoint()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
