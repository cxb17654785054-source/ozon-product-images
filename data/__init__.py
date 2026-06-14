# -*- coding: utf-8 -*-
"""
数据连接器统一初始化 - 简化版本
"""

# 简化版本，不需要完整连接器
Ali1688Connector = None
YandexConnector = None
VKConnector = None
CompositeDataFetcher = None
DataCache = None
get_cache = None
test_composite = None

__all__ = [
    "Ali1688Connector",
    "YandexConnector",
    "VKConnector",
    "CompositeDataFetcher",
    "DataCache",
    "get_cache",
    "test_composite",
]