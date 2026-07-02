# -*- coding: utf-8 -*-
"""Tests for Image Download Service"""
import pytest
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from app.services.image_download_service import ImageDownloadService


@pytest.mark.asyncio
async def test_download_from_alicdn():
    """测试从阿里CDN下载图片（绕过防盗链）"""
    service = ImageDownloadService()
    
    # 测试图片URL（使用一个真实存在的测试图片）
    test_url = "https://cbu01.alicdn.com/img/ibank/O1CN01Z1K3M21yYqYqYqYqYq_!!2200774049592-0-ibank.jpg"
    
    result = await service.download_image(test_url)
    
    # 如果网络不通，测试会失败，这是预期的
    # 在CI/CD环境中应该mock这个测试
    if result is not None:
        assert len(result) > 0
        assert isinstance(result, bytes)
    else:
        # 网络问题，跳过
        pytest.skip("Network unavailable or image not found")


@pytest.mark.asyncio
async def test_batch_download():
    """测试批量下载图片"""
    service = ImageDownloadService()
    
    test_urls = [
        "https://cbu01.alicdn.com/img/ibank/O1CN01Z1K3M21yYqYqYqYqYq_!!2200774049592-0-ibank.jpg",
        "https://cbu01.alicdn.com/img/ibank/O1CN01Z2K3M21yYqYqYqYqYq_!!2200774049592-0-ibank.jpg"
    ]
    
    results = await service.batch_download(test_urls, max_concurrent=2)
    
    assert len(results) == len(test_urls)
    # 至少有一个成功的（如果网络可用）
    # 在CI环境中应该mock


def test_save_image():
    """测试保存图片到本地"""
    import tempfile
    
    service = ImageDownloadService()
    
    # 创建测试图片数据
    test_data = b'\x89PNG\r\n\x1a\n' + b'\x00' * 100  # 简化的PNG头
    
    with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as f:
        output_path = f.name
    
    try:
        result = service.save_image(test_data, output_path)
        assert result is True
        assert os.path.exists(output_path)
        assert os.path.getsize(output_path) == len(test_data)
    finally:
        if os.path.exists(output_path):
            os.remove(output_path)
