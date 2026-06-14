"""
Prometheus Metrics Service
提供系统级指标暴露给Prometheus抓取
"""

import time
from typing import Dict, Optional
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

# 请求指标
http_requests_total = Counter(
    'ozon_http_requests_total',
    'Total HTTP requests',
    ['method', 'endpoint', 'status']
)

http_request_duration_seconds = Histogram(
    'ozon_http_request_duration_seconds',
    'HTTP request duration in seconds',
    ['method', 'endpoint'],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.5, 0.75, 1.0, 2.5, 5.0, 7.5, 10.0)
)

# 业务指标
active_tasks_gauge = Gauge(
    'ozon_active_tasks',
    'Number of active scheduled tasks'
)

cache_hits_total = Counter(
    'ozon_cache_hits_total',
    'Total cache hits'
)

cache_misses_total = Counter(
    'ozon_cache_misses_total',
    'Total cache misses'
)

# 选品指标
selection_requests_total = Counter(
    'ozon_selection_requests_total',
    'Total selection scoring requests',
    ['source']
)

# 物流指标
logistics_tracked_total = Counter(
    'ozon_logistics_tracked_total',
    'Total logistics packages tracked',
    ['status']
)

# 数据质量指标
data_quality_score = Gauge(
    'ozon_data_quality_score',
    'Current data quality score (0-100)'
)

# API调用指标
ozon_api_calls_total = Counter(
    'ozon_ozon_api_calls_total',
    'Total Ozon API calls',
    ['endpoint', 'status']
)

external_api_calls_total = Counter(
    'ozon_external_api_calls_total',
    'Total external API calls',
    ['provider', 'status']
)

# 错误指标
errors_total = Counter(
    'ozon_errors_total',
    'Total errors',
    ['type', 'module']
)


class MetricsCollector:
    """指标收集器"""

    _instance: Optional['MetricsCollector'] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._request_count = 0
            cls._instance._cache_hits = 0
            cls._instance._cache_misses = 0
            cls._instance._active_tasks = 0
        return cls._instance

    def record_request(self, method: str, endpoint: str, status: int, duration: float):
        """记录HTTP请求"""
        # 清理endpoint路径参数
        clean_endpoint = self._clean_endpoint(endpoint)
        http_requests_total.labels(method=method, endpoint=clean_endpoint, status=str(status)).inc()
        http_request_duration_seconds.labels(method=method, endpoint=clean_endpoint).observe(duration)

    def _clean_endpoint(self, endpoint: str) -> str:
        """清理endpoint路径，移除动态参数"""
        parts = endpoint.split('/')
        cleaned = []
        for part in parts:
            # 如果是数字或UUID，替换为placeholder
            if part.isdigit() or self._is_uuid(part):
                cleaned.append('{id}')
            else:
                cleaned.append(part)
        return '/'.join(cleaned)

    def _is_uuid(self, s: str) -> bool:
        """检查是否是UUID"""
        return len(s) == 36 and '-' in s

    def record_cache_hit(self):
        """记录缓存命中"""
        self._cache_hits += 1
        cache_hits_total.inc()

    def record_cache_miss(self):
        """记录缓存未命中"""
        self._cache_misses += 1
        cache_misses_total.inc()

    def set_active_tasks(self, count: int):
        """设置活跃任务数"""
        self._active_tasks = count
        active_tasks_gauge.set(count)

    def record_selection_request(self, source: str):
        """记录选品请求"""
        selection_requests_total.labels(source=source).inc()

    def record_logistics_update(self, status: str):
        """记录物流状态更新"""
        logistics_tracked_total.labels(status=status).inc()

    def set_data_quality_score(self, score: float):
        """设置数据质量分数"""
        data_quality_score.set(score)

    def record_ozon_api_call(self, endpoint: str, status: str):
        """记录Ozon API调用"""
        ozon_api_calls_total.labels(endpoint=endpoint, status=status).inc()

    def record_external_api_call(self, provider: str, status: str):
        """记录外部API调用"""
        external_api_calls_total.labels(provider=provider, status=status).inc()

    def record_error(self, error_type: str, module: str):
        """记录错误"""
        errors_total.labels(type=error_type, module=module).inc()

    def get_cache_hit_rate(self) -> float:
        """获取缓存命中率"""
        total = self._cache_hits + self._cache_misses
        if total == 0:
            return 0.0
        return self._cache_hits / total

    def get_stats(self) -> Dict:
        """获取统计信息"""
        return {
            "requests_total": self._request_count,
            "cache_hits": self._cache_hits,
            "cache_misses": self._cache_misses,
            "cache_hit_rate": round(self.get_cache_hit_rate() * 100, 2),
            "active_tasks": self._active_tasks,
        }


# 全局指标收集器
metrics_collector = MetricsCollector()


async def metrics_endpoint() -> Response:
    """Prometheus指标端点"""
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )


# 中间件函数用于记录请求
async def track_request_middleware(request, call_next):
    """请求追踪中间件"""
    start_time = time.time()
    response = await call_next(request)
    duration = time.time() - start_time

    metrics_collector.record_request(
        method=request.method,
        endpoint=request.url.path,
        status=response.status_code,
        duration=duration
    )
    return response


def get_metrics_stats() -> Dict:
    """获取指标统计"""
    return metrics_collector.get_stats()