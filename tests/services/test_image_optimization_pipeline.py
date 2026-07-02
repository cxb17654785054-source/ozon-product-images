# -*- coding: utf-8 -*-
"""Tests for Image Optimization Pipeline"""
import pytest
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from unittest.mock import MagicMock, AsyncMock, patch
from app.services.image_optimization_pipeline import (
    ImageOptimizationPipeline,
    OptimizationResult
)


@pytest.mark.asyncio
async def test_full_pipeline_mock():
    """测试完整图片优化流程（Mock）"""
    
    # 创建真实的下载服务实例
    from app.services.image_download_service import ImageDownloadService
    from unittest.mock import AsyncMock
    
    # Mock Ozon客户端
    mock_ozon = MagicMock()
    mock_ozon.update_product_images = AsyncMock(return_value={
        "images": [{"url": "https://ozon.ru/image.jpg"}]
    })
    
    # Mock下载服务
    mock_download_service = MagicMock(spec=ImageDownloadService)
    mock_download_service.download_image = AsyncMock(return_value=b"fake_image_data")
    mock_download_service.save_image = MagicMock(return_value=True)
    
    # 执行管线（dry-run模式）
    pipeline = ImageOptimizationPipeline(
        download_service=mock_download_service,
        ozon_client=mock_ozon
    )
    
    result = await pipeline.process_product_images(
        product_id=5330755131,
        alicdn_image_urls=["https://cbu01.alicdn.com/img/test.jpg"],
        product_name="测试商品",
        enable_translation=False,  # dry-run
        enable_ai_generation=False,  # dry-run
        real_execution=False,
        output_dir="data/test_output"
    )
    
    # 验证结果
    assert result.success is True
    assert result.product_id == 5330755131
    assert len(result.steps_completed) > 0


def test_optimization_result_dataclass():
    """测试OptimizationResult数据类"""
    result = OptimizationResult(
        success=True,
        product_id=123,
        steps_completed=["download", "upload"]
    )
    
    assert result.success is True
    assert result.product_id == 123
    assert len(result.steps_completed) == 2
    assert len(result.errors) == 0


@pytest.mark.asyncio
async def test_download_images_step():
    """测试下载图片步骤"""
    from app.services.image_download_service import ImageDownloadService
    
    mock_service = MagicMock(spec=ImageDownloadService)
    mock_service.download_image = AsyncMock(return_value=b"test_data")
    mock_service.save_image = MagicMock(return_value=True)
    
    pipeline = ImageOptimizationPipeline(download_service=mock_service)
    
    # 测试下载逻辑
    from pathlib import Path
    downloaded = await pipeline._download_images(
        ["https://test.url/1.jpg", "https://test.url/2.jpg"],
        Path("data/test")
    )
    
    # 验证调用次数
    assert mock_service.download_image.call_count == 2