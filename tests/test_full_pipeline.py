# -*- coding: utf-8 -*-
"""Full Pipeline Test - 全链路测试

安全说明:
- 默认不执行真实 provider 调用，避免扣费
- 需要设置 RUN_REAL_PROVIDER_TESTS=1 才会尝试真实执行
- 即使设置了环境变量，仍需显式传入 real_provider_execution_allowed=True
- GPT Image 2 / 百度翻译等付费 API 默认被安全闸阻断

使用真实采集的商品图片进行完整流程测试：
1. 详情图本土化：OCR → 翻译 → Inpainting → 俄文排版
2. 主图生成：参考图 → GPT Image 2 生成
"""
from __future__ import annotations

import os
import sys
import json
from pathlib import Path
from datetime import datetime

import pytest

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.image_processing_pipeline import (
    DetailImageLocalizationPipeline,
    MainImageGenerationPipeline,
    ImageProcessingOrchestrator,
)
from app.services.real_image_adapters import (
    GPTImage2Adapter,
    get_adapter_status_report,
)
from app.services.provider_execution_gate import (
    BLOCKED_STATUS,
    is_real_execution_allowed,
)


# 是否运行真实 provider 测试（需要显式环境变量 + 安全闸授权）
RUN_REAL_PROVIDER = os.environ.get("RUN_REAL_PROVIDER_TESTS", "0") in ("1", "true", "yes")


class TestFullPipelineSafetyGate:
    """全链路安全闸测试 - 默认安全，验证阻断行为"""

    def test_default_gate_blocks_real_execution(self):
        """默认安全闸阻断真实执行"""
        assert is_real_execution_allowed() is False, "默认应阻断真实执行"

    def test_adapter_status_report_shows_safe_default(self):
        """适配器状态报告显示安全默认值"""
        report = get_adapter_status_report()

        # 默认应显示阻断状态
        assert report["real_execution_allowed"] is False, "真实执行应默认阻断"
        assert report["default_status"] == "SAFE_BLOCK_ALL_PAID_EXTERNAL"

    def test_gpt_image2_adapter_blocked_without_explicit_auth(self):
        """GPT Image 2 适配器未显式授权时被阻断"""
        # 即使传入 api_key，未显式授权也应被阻断
        adapter = GPTImage2Adapter(
            api_key="test_key_should_not_be_used",
            real_provider_execution_allowed=False,  # 显式 False
        )

        result = adapter.generate_main_image(
            prompt="test prompt",
            output_path="/tmp/test.png",
        )

        assert result["success"] is False
        assert result["status"] == BLOCKED_STATUS

    @pytest.mark.skipif(
        not RUN_REAL_PROVIDER,
        reason="需要 RUN_REAL_PROVIDER_TESTS=1 且显式授权，避免扣费"
    )
    def test_real_execution_requires_explicit_auth(self):
        """真实执行需要显式授权（仅当 RUN_REAL_PROVIDER_TESTS=1 时运行）"""
        # 此测试验证：即使设置了环境变量，仍需显式授权
        api_key = os.environ.get("GPT_IMAGE_API_KEY")

        if not api_key:
            pytest.skip("未配置 GPT_IMAGE_API_KEY")

        # 未显式授权仍应被阻断
        adapter = GPTImage2Adapter(
            api_key=api_key,
            real_provider_execution_allowed=False,
        )

        result = adapter.generate_main_image(prompt="test")

        assert result["success"] is False
        assert result["status"] == BLOCKED_STATUS


