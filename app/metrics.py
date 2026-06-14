# -*- coding: utf-8 -*-
"""
Prometheus指标暴露端点
"""
from prometheus_client import Counter, Histogram, Gauge, generate_latest
from fastapi import Response
import time

# 定义指标
REQUEST_COUNT = Counter(
    'http_requests_total',
    'Total HTTP requests',
    ['method', 'endpoint', 'status']
)

REQUEST_LATENCY = Histogram(
    'http_request_duration_seconds',
    'HTTP request latency',
    ['method', 'endpoint']
)

ACTIVE_REQUESTS = Gauge(
    'http_requests_active',
    'Active HTTP requests'
)

EXCHANGE_RATE = Gauge(
    'exchange_rate_cny_rub',
    'Current CNY to RUB exchange rate'
)

SCHEDULER_JOB_ERRORS = Counter(
    'scheduler_job_errors_total',
    'Total scheduler job errors',
    ['job_name']
)

LOGISTICS_ANOMALY = Counter(
    'logistics_anomaly_total',
    'Total logistics anomalies detected',
    ['type']
)

DB_CONNECTION_ERRORS = Counter(
    'db_connection_errors_total',
    'Total database connection errors'
)


async def metrics_endpoint():
    """Prometheus指标端点"""
    return Response(
        content=generate_latest(),
        media_type="text/plain"
    )


class MetricsMiddleware:
    """指标收集中间件"""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope["method"]
        path = scope["path"]

        # 排除metrics端点自身
        if path == "/metrics":
            await self.app(scope, receive, send)
            return

        ACTIVE_REQUESTS.inc()
        start_time = time.time()

        try:
            await self.app(scope, receive, send)
        finally:
            ACTIVE_REQUESTS.dec()
            duration = time.time() - start_time

            REQUEST_LATENCY.labels(method=method, endpoint=path).observe(duration)
            # 注意：status需要从response中获取，这里简化处理
            REQUEST_COUNT.labels(method=method, endpoint=path, status="200").inc()
