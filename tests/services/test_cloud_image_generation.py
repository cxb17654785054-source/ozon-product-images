# -*- coding: utf-8 -*-
"""Tests for Cloud Image Generation Service"""
import pytest
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from unittest.mock import MagicMock, patch
from app.services.cloud_image_generation_service import (
    CloudImageGenerationService,
    GenerationResult
)


def test_build_main_image_prompt():
    """测试主图Prompt构建"""
    service = CloudImageGenerationService(provider="gpt-image-2")
    
    prompt = service.build_main_image_prompt(
        product_name="宠物床",
        category="宠物用品",
        scenario="温馨居家",
        selling_points_ru=["Мягкий и уютный", "Легко чистить"]
    )
    
    # 验证Prompt包含关键元素
    assert "宠物床" in prompt or "Pet Bed" in prompt
    assert "Мягкий" in prompt or "cozy" in prompt.lower()
    assert len(prompt) > 100  # Prompt应该足够详细


def test_enhance_prompt():
    """测试Prompt增强"""
    service = CloudImageGenerationService(provider="gpt-image-2")
    
    base_prompt = "Product photography of pet bed"
    selling_points = ["舒适", "保暖", "易清洁"]
    
    enhanced = service._enhance_prompt(base_prompt, selling_points)
    
    # 验证增强后的Prompt包含电商风格描述
    assert "e-commerce" in enhanced.lower()
    assert "Professional" in enhanced
    assert "舒适" in enhanced or "cozy" in enhanced.lower()


@pytest.mark.asyncio
async def test_generate_main_image_mock():
    """测试生成主图（Mock API）"""
    
    # Mock requests.post
    with patch('app.services.cloud_image_generation_service.requests.post') as mock_post:
        # 配置Mock返回
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": [{
                "url": "https://openai.com/generated-image.png"
            }]
        }
        mock_response.raise_for_status = MagicMock()
        mock_post.return_value = mock_response
        
        # 创建服务
        service = CloudImageGenerationService(
            provider="gpt-image-2",
            api_key="test-key-12345"
        )
        
        # 调用生成
        result = await service.generate_main_image(
            prompt="Professional product photography",
            product_name="Pet Bed",
            selling_points=["舒适", "保暖"]
        )
        
        # 验证结果
        assert result.success is True
        assert result.image_url is not None
        assert result.provider == "gpt-image-2"
        assert len(result.prompt_used) > 50


def test_provider_validation():
    """测试Provider验证"""
    
    # 测试有效provider
    valid_providers = ["gpt-image-2", "dall-e-3", "flux"]
    for provider in valid_providers:
        service = CloudImageGenerationService(provider=provider)
        assert service.provider == provider
    
    # 测试无效provider
    with pytest.raises(ValueError):
        CloudImageGenerationService(provider="invalid-provider")


def test_api_key_not_configured():
    """测试API Key未配置"""
    service = CloudImageGenerationService(provider="gpt-image-2", api_key=None)
    
    # 模拟生成（应该失败）
    import asyncio
    result = asyncio.run(service.generate_main_image(
        prompt="test prompt"
    ))
    
    assert result.success is False
    assert "API Key 未配置" in result.error