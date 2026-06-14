# -*- coding: utf-8 -*-
"""
缓存层优化 - Redis支持
"""
import json
import time
from typing import Optional, Any
from functools import wraps
import logging

logger = logging.getLogger("cache")

# 内存缓存（默认）
_memory_cache: dict = {}
_cache_timestamps: dict = {}


class CacheLayer:
    """缓存层"""

    def __init__(self, ttl: int = 900, max_size: int = 1000):
        self.ttl = ttl
        self.max_size = max_size
        self._cache: dict = {}
        self._timestamps: dict = {}
        self._hits = 0
        self._misses = 0

    def get(self, key: str) -> Optional[Any]:
        """获取缓存"""
        if key in self._cache:
            timestamp = self._timestamps.get(key, 0)
            if time.time() - timestamp < self.ttl:
                self._hits += 1
                return self._cache[key]
            else:
                # 过期，删除
                del self._cache[key]
                del self._timestamps[key]

        self._misses += 1
        return None

    def set(self, key: str, value: Any) -> None:
        """设置缓存"""
        # 检查大小限制
        if len(self._cache) >= self.max_size:
            # 删除最旧的
            oldest_key = min(self._timestamps, key=self._timestamps.get)
            del self._cache[oldest_key]
            del self._timestamps[oldest_key]

        self._cache[key] = value
        self._timestamps[key] = time.time()

    def delete(self, key: str) -> None:
        """删除缓存"""
        if key in self._cache:
            del self._cache[key]
            del self._timestamps[key]

    def clear(self) -> None:
        """清空缓存"""
        self._cache.clear()
        self._timestamps.clear()

    def get_stats(self) -> dict:
        """获取统计"""
        total = self._hits + self._misses
        hit_rate = self._hits / total if total > 0 else 0

        return {
            "size": len(self._cache),
            "max_size": self.max_size,
            "ttl": self.ttl,
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": round(hit_rate, 2),
        }


# 全局缓存实例
_cache = CacheLayer()


def get_cache() -> CacheLayer:
    """获取缓存实例"""
    return _cache


def cached(ttl: int = 900, key_prefix: str = ""):
    """缓存装饰器"""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            # 构建缓存键
            cache_key = f"{key_prefix}:{func.__name__}:{str(args)}:{str(kwargs)}"

            # 尝试从缓存获取
            cached_value = _cache.get(cache_key)
            if cached_value is not None:
                logger.debug(f"缓存命中: {cache_key}")
                return cached_value

            # 执行函数
            result = func(*args, **kwargs)

            # 存入缓存
            _cache.set(cache_key, result)
            logger.debug(f"缓存存储: {cache_key}")

            return result
        return wrapper
    return decorator


# Redis缓存（可选）
class RedisCache:
    """Redis缓存"""

    def __init__(self, redis_url: str = "redis://localhost:6379/0"):
        try:
            import aioredis
            self.redis = aioredis.from_url(redis_url)
            self._available = True
        except ImportError:
            logger.warning("Redis未安装，使用内存缓存")
            self._available = False
            self._memory_cache = CacheLayer()

    async def get(self, key: str) -> Optional[Any]:
        """获取缓存"""
        if not self._available:
            return self._memory_cache.get(key)

        try:
            value = await self.redis.get(key)
            if value:
                return json.loads(value)
        except Exception as e:
            logger.error(f"Redis获取失败: {e}")
        return None

    async def set(self, key: str, value: Any, ttl: int = 900) -> None:
        """设置缓存"""
        if not self._available:
            self._memory_cache.set(key, value)
            return

        try:
            await self.redis.setex(key, ttl, json.dumps(value))
        except Exception as e:
            logger.error(f"Redis设置失败: {e}")
            self._memory_cache.set(key, value)

    async def delete(self, key: str) -> None:
        """删除缓存"""
        if not self._available:
            self._memory_cache.delete(key)
            return

        try:
            await self.redis.delete(key)
        except Exception as e:
            logger.error(f"Redis删除失败: {e}")