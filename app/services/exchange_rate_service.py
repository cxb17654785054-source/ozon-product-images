# -*- coding: utf-8 -*-
"""
实时汇率服务
支持多种数据源，带缓存和降级机制
"""

import requests
import logging
from datetime import datetime, timedelta
from typing import Optional
import os

logger = logging.getLogger("services.exchange_rate")

# 缓存文件路径
CACHE_FILE = os.path.join(os.path.dirname(__file__), "..", "..", "data", "exchange_rate_cache.json")


class ExchangeRateService:
    """
    实时汇率服务

    数据源优先级：
    1. exchangerate-api.com (免费，准确)
    2. open.er-api.com (免费备用)
    3. 本地缓存 (降级)
    4. 默认值 12.5 (最后降级)
    """

    # 数据源列表
    DATA_SOURCES = [
        {
            "name": "exchangerate-api",
            "url": "https://api.exchangerate-api.com/v4/latest/CNY",
            "parse": lambda data: data.get("rates", {}).get("RUB"),
        },
        {
            "name": "open.er-api",
            "url": "https://open.er-api.com/v6/latest/CNY",
            "parse": lambda data: data.get("rates", {}).get("RUB"),
        },
        {
            "name": "frankfurter",
            "url": "https://api.frankfurter.app/latest?from=CNY&to=RUB",
            "parse": lambda data: data.get("rates", {}).get("RUB"),
        },
    ]

    # 默认汇率（最后降级）
    DEFAULT_RATE = 12.5

    # 缓存有效期（小时）
    CACHE_HOURS = 6

    def __init__(self):
        self._cached_rate: Optional[float] = None
        self._cached_time: Optional[datetime] = None
        self._data_source: str = "unknown"
        self._confidence: str = "unknown"

    def get_rate(self, force_refresh: bool = False) -> dict:
        """
        获取CNY→RUB汇率

        Returns:
            {
                "rate": float,           # 汇率值
                "source": str,           # 数据来源
                "confidence": str,       # 可信度 high/medium/low
                "cached_at": str,        # 缓存时间
                "is_realtime": bool,     # 是否实时数据
            }
        """
        # 1. 检查内存缓存
        if not force_refresh and self._cached_rate and self._cached_time:
            age_hours = (datetime.now() - self._cached_time).total_seconds() / 3600
            if age_hours < self.CACHE_HOURS:
                return {
                    "rate": self._cached_rate,
                    "source": self._data_source,
                    "confidence": self._confidence,
                    "cached_at": self._cached_time.isoformat(),
                    "is_realtime": False,
                }

        # 2. 尝试从API获取
        for source in self.DATA_SOURCES:
            try:
                response = requests.get(source["url"], timeout=5)
                if response.status_code == 200:
                    data = response.json()
                    rate = source["parse"](data)
                    if rate and rate > 0:
                        self._cached_rate = rate
                        self._cached_time = datetime.now()
                        self._data_source = source["name"]
                        self._confidence = "high"

                        logger.info(f"[汇率] 从 {source['name']} 获取成功: {rate}")

                        return {
                            "rate": rate,
                            "source": source["name"],
                            "confidence": "high",
                            "cached_at": self._cached_time.isoformat(),
                            "is_realtime": True,
                        }
            except Exception as e:
                logger.warning(f"[汇率] {source['name']} 获取失败: {e}")
                continue

        # 3. 尝试从本地缓存文件读取
        cached = self._load_from_cache_file()
        if cached:
            logger.info(f"[汇率] 使用本地缓存: {cached['rate']}")
            return {
                "rate": cached["rate"],
                "source": "local_cache",
                "confidence": "medium",
                "cached_at": cached["time"],
                "is_realtime": False,
            }

        # 4. 使用默认值
        logger.warning(f"[汇率] 所有数据源不可用，使用默认值: {self.DEFAULT_RATE}")
        return {
            "rate": self.DEFAULT_RATE,
            "source": "default",
            "confidence": "low",
            "cached_at": datetime.now().isoformat(),
            "is_realtime": False,
        }

    def _load_from_cache_file(self) -> Optional[dict]:
        """从本地缓存文件读取"""
        try:
            if os.path.exists(CACHE_FILE):
                import json
                with open(CACHE_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    cached_time = datetime.fromisoformat(data["time"])
                    age_hours = (datetime.now() - cached_time).total_seconds() / 3600
                    if age_hours < 24:  # 文件缓存24小时有效
                        return data
        except Exception as e:
            logger.warning(f"[汇率] 读取缓存文件失败: {e}")
        return None

    def _save_to_cache_file(self, rate: float):
        """保存到本地缓存文件"""
        try:
            import json
            os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
            with open(CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump({
                    "rate": rate,
                    "time": datetime.now().isoformat(),
                }, f)
        except Exception as e:
            logger.warning(f"[汇率] 保存缓存文件失败: {e}")

    def get_rate_value(self) -> float:
        """快速获取汇率值"""
        return self.get_rate()["rate"]


# 全局实例
exchange_rate_service = ExchangeRateService()


def get_exchange_rate() -> float:
    """快速获取汇率值的函数"""
    return exchange_rate_service.get_rate_value()


if __name__ == "__main__":
    import sys
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

    service = ExchangeRateService()
    result = service.get_rate()

    print("=" * 50)
    print("实时汇率获取测试")
    print("=" * 50)
    print(f"汇率: {result['rate']}")
    print(f"来源: {result['source']}")
    print(f"可信度: {result['confidence']}")
    print(f"缓存时间: {result['cached_at']}")
    print(f"是否实时: {result['is_realtime']}")
