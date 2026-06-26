# -*- coding: utf-8 -*-
"""Tests for Provider Execution Gate - 安全闸测试

验证默认行为：
- 默认禁止所有付费外部 API 调用
- 默认不访问外网
- 默认不调用 Ozon API
- 未授权时返回 BLOCKED_REAL_PROVIDER_EXECUTION_NOT_AUTHORIZED
"""
from __future__ import annotations

try:
    import pytest
except ImportError:
    pytest = None  # pytest 可选，测试可以独立运行

import tempfile
import os
from pathlib import Path

from app.services.provider_execution_gate import (
    get_execution_gate_config,
    configure_execution_gate,
    reset_execution_gate_to_default,
    get_execution_gate_status_report,
    is_real_execution_allowed,
    is_local_execution_allowed,
    is_ozon_api_allowed,
    BLOCKED_STATUS,
    PAID_EXTERNAL_PROVIDERS,
    LOCAL_PROVIDERS,
    authorize_provider,
    authorize_providers_for_real_execution,
)

from app.services.real_image_adapters import (
    TranslationAdapter,
    GPTImage2Adapter,
    OCRAdapter,
    InpaintingAdapter,
    ImageAdapterFactory,
)


class TestExecutionGateDefaultBehavior:
    """安全闸默认行为测试"""

    def setup_method(self):
        """每个测试前重置安全闸到默认状态"""
        reset_execution_gate_to_default()

    def test_default_gate_blocks_real_execution(self):
        """默认安全闸禁止真实执行"""
        gate = get_execution_gate_config()

        assert gate.real_provider_execution_allowed is False
        assert is_real_execution_allowed() is False

    def test_default_gate_allows_local_execution(self):
        """默认安全闸允许本地执行"""
        gate = get_execution_gate_config()

        assert gate.local_provider_execution_allowed is True
        assert is_local_execution_allowed() is True

    def test_ozon_api_always_blocked(self):
        """Ozon API 始终被禁止"""
        assert is_ozon_api_allowed() is False

        # 即使尝试授权，也应该返回 False
        gate = configure_execution_gate(real_provider_execution_allowed=True)
        assert is_ozon_api_allowed() is False  # 硬编码禁止

    def test_paid_external_providers_blocked_by_default(self):
        """付费外部服务商默认被禁止"""
        gate = get_execution_gate_config()

        for provider in PAID_EXTERNAL_PROVIDERS:
            assert gate.is_provider_allowed(provider) is False, f"{provider} 应被禁止"

    def test_local_providers_allowed_by_default(self):
        """本地服务商默认被允许"""
        gate = get_execution_gate_config()

        for provider in LOCAL_PROVIDERS:
            assert gate.is_provider_allowed(provider) is True, f"{provider} 应被允许"

    def test_status_report_shows_safe_default(self):
        """状态报告显示安全默认状态"""
        report = get_execution_gate_status_report()

        assert report["real_provider_execution_allowed"] is False
        assert report["default_status"] == "SAFE_BLOCK_ALL_PAID_EXTERNAL"
        assert "禁止所有付费外部 API 调用" in report["hint"]


class TestExecutionGateExplicitAuthorization:
    """显式授权测试"""

    def setup_method(self):
        """每个测试前重置安全闸"""
        reset_execution_gate_to_default()

    def test_authorize_single_provider(self):
        """授权单个服务商"""
        gate = get_execution_gate_config()

        # 默认禁止
        assert gate.is_provider_allowed("gpt_image2") is False

        # 授权
        authorize_provider("gpt_image2")
        gate = get_execution_gate_config()
        assert "gpt_image2" in gate.authorized_providers

        # 但仍需全局开关
        assert gate.is_provider_allowed("gpt_image2") is False  # 全局开关仍为 False

    def test_authorize_providers_with_global_switch(self):
        """全局开关 + 显式授权"""
        gate = authorize_providers_for_real_execution(["gpt_image2", "baidu_translation"])

        assert gate.real_provider_execution_allowed is True
        assert "gpt_image2" in gate.authorized_providers
        assert "baidu_translation" in gate.authorized_providers

        # 现在应该被允许
        assert gate.is_provider_allowed("gpt_image2") is True
        assert gate.is_provider_allowed("baidu_translation") is True

    def test_ozon_not_authorizable(self):
        """Ozon 无法被授权（本轮硬编码禁止）"""
        gate = authorize_providers_for_real_execution(["ozon_api"])

        assert gate.is_provider_allowed("ozon_api") is False


class TestTranslationAdapterGate:
    """翻译适配器安全闸测试"""

    def setup_method(self):
        """每个测试前重置安全闸"""
        reset_execution_gate_to_default()

    def test_translation_adapter_blocked_by_default(self):
        """翻译适配器默认被阻断"""
        adapter = TranslationAdapter(real_provider_execution_allowed=False)

        # 应抛出阻断异常
        with pytest.raises(RuntimeError) as exc_info:
            adapter.translate_text("红色")

        assert BLOCKED_STATUS in str(exc_info.value)

    def test_translation_adapter_works_with_explicit_auth(self):
        """翻译适配器显式授权后可工作"""
        # 注意：这个测试需要真实 API 配置
        # 在没有真实 API Key 时，会抛出其他异常（不是阻断）
        adapter = TranslationAdapter(real_provider_execution_allowed=True)

        # 由于没有真实 API Key，可能抛出其他异常，但不应是 BLOCKED_STATUS
        try:
            result = adapter.translate_text("红色")
            assert isinstance(result, str)
        except RuntimeError as e:
            # 不应该包含 BLOCKED_STATUS
            assert BLOCKED_STATUS not in str(e)


class TestGPTImage2AdapterGate:
    """GPT Image 2 适配器安全闸测试"""

    def setup_method(self):
        """每个测试前重置安全闸"""
        reset_execution_gate_to_default()

    def test_gpt_image2_adapter_blocked_by_default(self):
        """GPT Image 2 适配器默认被阻断"""
        adapter = GPTImage2Adapter(
            api_key="test_key",
            real_provider_execution_allowed=False,
        )

        result = adapter.generate_main_image(
            prompt="test prompt",
            output_path="/tmp/test.png",
        )

        assert result["success"] is False
        assert result["status"] == BLOCKED_STATUS
        assert "GPT Image 2 API 未授权" in result["message"]

    def test_gpt_image2_adapter_reports_generation_mode(self):
        """GPT Image 2 适配器报告生成模式"""
        adapter = GPTImage2Adapter(
            api_key="test_key",
            real_provider_execution_allowed=True,
        )

        # 即使授权，没有真实 API Key 也会失败，但返回 generation_mode
        result = adapter.generate_main_image(
            prompt="test prompt",
            reference_image_path="/nonexistent/ref.png",  # 不存在的参考图
        )

        # 应包含 generation_mode 字段
        assert "generation_mode" in result

    def test_gpt_image2_adapter_no_env_auto_read(self):
        """GPT Image 2 适配器不自动读取环境变量"""
        # 设置环境变量
        original_key = os.environ.get("GPT_IMAGE_API_KEY")
        os.environ["GPT_IMAGE_API_KEY"] = "env_key_should_not_be_used"

        try:
            # 不传入 api_key
            adapter = GPTImage2Adapter()
            assert adapter.api_key is None  # 应为 None，不是环境变量的值

        finally:
            if original_key:
                os.environ["GPT_IMAGE_API_KEY"] = original_key
            else:
                os.environ.pop("GPT_IMAGE_API_KEY", None)


class TestImageAdapterFactoryGate:
    """适配器工厂安全闸测试"""

    def setup_method(self):
        """每个测试前重置安全闸"""
        reset_execution_gate_to_default()

    def test_factory_creates_blocked_translation_adapter(self):
        """工厂创建的翻译适配器默认被阻断"""
        adapter = ImageAdapterFactory.create_translation_adapter()

        assert adapter.real_provider_execution_allowed is False

        with pytest.raises(RuntimeError) as exc_info:
            adapter.translate_text("红色")

        assert BLOCKED_STATUS in str(exc_info.value)

    def test_factory_creates_blocked_gpt_adapter(self):
        """工厂创建的 GPT 适配器默认被阻断"""
        adapter = ImageAdapterFactory.create_gpt_image2_adapter(api_key="test_key")

        assert adapter.real_provider_execution_allowed is False

        result = adapter.generate_main_image(prompt="test")
        assert result["status"] == BLOCKED_STATUS

    def test_factory_creates_local_adapters_working(self):
        """工厂创建的本地适配器可以工作"""
        # OCR 适配器
        ocr_adapter = ImageAdapterFactory.create_ocr_adapter()
        assert ocr_adapter is not None

        # Inpainting 适配器
        inpaint_adapter = ImageAdapterFactory.create_inpainting_adapter()
        assert inpaint_adapter is not None


class TestLocalProviderGate:
    """本地服务商安全闸测试"""

    def setup_method(self):
        """每个测试前重置安全闸"""
        reset_execution_gate_to_default()

    def test_local_ocr_works_by_default(self):
        """本地 OCR 默认可以工作"""
        adapter = OCRAdapter()

        # 创建测试图片
        with tempfile.TemporaryDirectory() as tmpdir:
            from PIL import Image, ImageDraw
            img_path = os.path.join(tmpdir, "test.png")
            img = Image.new("RGB", (200, 100), color="white")
            draw = ImageDraw.Draw(img)
            draw.text((50, 30), "test", fill="black")
            img.save(img_path)

            # OCR 应可以工作（本地能力）
            result = adapter.detect_text(img_path)
            assert isinstance(result, list)

    def test_local_inpainting_works_by_default(self):
        """本地 Inpainting 默认可以工作"""
        adapter = InpaintingAdapter(method="opencv")

        with tempfile.TemporaryDirectory() as tmpdir:
            from PIL import Image
            from app.services.real_image_adapters import TextBlock

            input_path = os.path.join(tmpdir, "input.png")
            output_path = os.path.join(tmpdir, "output.png")

            img = Image.new("RGB", (200, 200), color="white")
            img.save(input_path)

            # Inpainting 应可以工作
            result = adapter.inpaint_text_regions(input_path, [], output_path)
            assert os.path.exists(output_path)

    def test_local_provider_can_be_disabled(self):
        """本地服务商可以被禁止"""
        gate = configure_execution_gate(local_provider_execution_allowed=False)

        assert gate.local_provider_execution_allowed is False
        assert gate.is_provider_allowed("rapidocr") is False


class TestGateIntegration:
    """安全闸集成测试"""

    def setup_method(self):
        """每个测试前重置安全闸"""
        reset_execution_gate_to_default()

    def test_full_pipeline_blocked_without_auth(self):
        """未授权时全链路被阻断"""
        from app.services.image_processing_pipeline import DetailImageLocalizationPipeline

        pipeline = DetailImageLocalizationPipeline()

        with tempfile.TemporaryDirectory() as tmpdir:
            from PIL import Image
            input_path = os.path.join(tmpdir, "input.png")
            output_path = os.path.join(tmpdir, "output.png")

            img = Image.new("RGB", (400, 200), color="white")
            img.save(input_path)

            # 处理应失败（翻译被阻断）
            result = pipeline.process(input_path, output_path)

            # 由于翻译被阻断，处理可能失败
            # 但 OCR 等本地步骤可能成功

    def test_gate_status_after_multiple_blocks(self):
        """多次阻断后安全闸状态"""
        gate = get_execution_gate_config()

        # 模拟多次阻断
        gate.block_call("gpt_image2", "generate")
        gate.block_call("baidu_translation", "translate")

        report = get_execution_gate_status_report()

        assert report["blocked_calls_count"] >= 2
        assert len(report["recent_blocked_calls"]) >= 2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])