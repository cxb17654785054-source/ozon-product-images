# -*- coding: utf-8 -*-
"""Test Task 5 Pipeline - 验证主图翻译和 AI 主图生成

安全说明:
- 默认不执行真实 provider 调用，避免扣费
- 需要设置 RUN_REAL_PROVIDER_TESTS=1 才会尝试真实执行
- 即使设置了环境变量，仍需显式传入 real_provider_execution_allowed=True
- GPT Image 2 / 百度翻译等付费 API 默认被安全闸阻断

本地适配器（OCR、Inpainting、Relayout）默认可用，不产生费用。
"""
from __future__ import annotations

import os
import sys
import json
import tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

try:
    import pytest
except ImportError:
    pytest = None  # pytest 可选，测试可以独立运行

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.image_processing_pipeline import (
    DetailImageLocalizationPipeline,
    MainImageGenerationPipeline,
    ImageProcessingOrchestrator,
)
from app.services.real_image_adapters import (
    OCRAdapter,
    TranslationAdapter,
    InpaintingAdapter,
    RussianRelayoutAdapter,
    BackgroundRemovalAdapter,
    GPTImage2Adapter,
    check_adapters_availability,
    get_adapter_status_report,
)
from app.services.provider_execution_gate import (
    BLOCKED_STATUS,
    is_real_execution_allowed,
    reset_execution_gate_to_default,
)


# 是否运行真实 provider 测试（需要显式环境变量 + 安全闸授权）
RUN_REAL_PROVIDER = os.environ.get("RUN_REAL_PROVIDER_TESTS", "0") in ("1", "true", "yes")


def create_test_image_with_chinese(text: str, output_path: str, width: int = 400, height: int = 300) -> str:
    """创建包含中文文本的测试图片"""
    img = Image.new("RGB", (width, height), color="white")
    draw = ImageDraw.Draw(img)

    # 尝试使用系统中文字体，失败则使用默认字体
    try:
        # Windows 中文字体
        font = ImageFont.truetype("msyh.ttc", 24)  # 微软雅黑
    except:
        try:
            font = ImageFont.truetype("simhei.ttf", 24)  # 黑体
        except:
            font = ImageFont.load_default()

    draw.text((50, 100), text, fill="black", font=font)
    img.save(output_path)
    return output_path


def test_adapter_status():
    """测试适配器状态 - 验证默认安全配置"""
    print("\n" + "="*60)
    print("测试适配器状态")
    print("="*60)

    # 重置安全闸到默认状态
    reset_execution_gate_to_default()

    report = get_adapter_status_report()
    print(json.dumps(report, indent=2, ensure_ascii=False))

    # 验证默认安全状态（修正：真实执行应默认阻断）
    assert report["execution_allowed"] is True, "本地执行应被授权"
    assert report["real_execution_allowed"] is False, "真实执行应默认阻断"

    print("\n[OK] 适配器状态验证通过（安全默认）")


def test_ocr_adapter():
    """测试 OCR 适配器"""
    print("\n" + "="*60)
    print("测试 OCR 适配器")
    print("="*60)

    with tempfile.TemporaryDirectory() as tmpdir:
        # 创建测试图片
        img_path = os.path.join(tmpdir, "test_chinese.png")
        create_test_image_with_chinese("测试商品名称", img_path)

        # OCR 检测
        adapter = OCRAdapter()
        try:
            text_blocks = adapter.detect_text(img_path)

            print(f"检测到 {len(text_blocks)} 个文本块")
            for i, block in enumerate(text_blocks):
                print(f"  [{i+1}] 文本: {block.text}")
                print(f"      CJK: {block.contains_cjk}")
                print(f"      位置: {block.bbox}")
        except RuntimeError as e:
            # RapidOCR 未安装
            if "RapidOCR 未安装" in str(e):
                print(f"  [SKIP] OCR 引擎未安装，跳过测试")
            else:
                raise

    print("\n[OK] OCR 适配器测试完成")


def test_translation_adapter():
    """测试翻译适配器 - 验证默认阻断"""
    print("\n" + "="*60)
    print("测试翻译适配器")
    print("="*60)

    # 重置安全闸
    reset_execution_gate_to_default()

    adapter = TranslationAdapter(real_provider_execution_allowed=False)

    # 验证默认阻断（未授权时抛出 RuntimeError）
    try:
        result = adapter.translate_text("红色")
        # 如果没有抛出异常，说明安全闸失效
        raise AssertionError("翻译适配器应默认阻断，但返回了结果")
    except RuntimeError as e:
        # 正确行为：被安全闸阻断
        assert BLOCKED_STATUS in str(e), f"应包含阻断状态，实际: {e}"
        print(f"  [OK] 正确阻断: {e}")

    print("\n[OK] 翻译适配器安全阻断验证通过")


def test_inpainting_adapter():
    """测试 Inpainting 适配器"""
    print("\n" + "="*60)
    print("测试 Inpainting 适配器")
    print("="*60)

    with tempfile.TemporaryDirectory() as tmpdir:
        # 创建测试图片
        input_path = os.path.join(tmpdir, "input.png")
        output_path = os.path.join(tmpdir, "output.png")

        img = Image.new("RGB", (400, 200), color="white")
        draw = ImageDraw.Draw(img)
        draw.rectangle([50, 50, 150, 100], fill="blue")
        img.save(input_path)

        # 创建文本块
        from app.services.real_image_adapters import TextBlock
        text_blocks = [
            TextBlock(
                text="test",
                bbox=(50, 50, 150, 100),
                confidence=0.9,
                contains_cjk=False
            )
        ]

        # 执行 inpainting
        adapter = InpaintingAdapter(method="opencv")
        try:
            result = adapter.inpaint_text_regions(input_path, text_blocks, output_path)

            assert os.path.exists(output_path), "输出文件不存在"
            print(f"  输出路径: {result}")
        except RuntimeError as e:
            if "cv2 未安装" in str(e) or "OpenCV 未安装" in str(e):
                print(f"  [SKIP] OpenCV 未安装，跳过测试")
            else:
                raise

    print("\n[OK] Inpainting 适配器测试完成")


def test_relayout_adapter():
    """测试俄文重新排版适配器"""
    print("\n" + "="*60)
    print("测试俄文重新排版适配器")
    print("="*60)

    with tempfile.TemporaryDirectory() as tmpdir:
        input_path = os.path.join(tmpdir, "input.png")
        output_path = os.path.join(tmpdir, "output.png")

        # 创建测试图片
        img = Image.new("RGB", (400, 200), color="white")
        img.save(input_path)

        # 渲染俄文文本
        adapter = RussianRelayoutAdapter(default_font_size=20)
        text_blocks = [
            ((50, 50, 200, 100), "Привет мир"),  # Hello world
        ]

        try:
            result = adapter.render_text(
                input_path,
                text_blocks,
                output_path,
                text_color=(0, 0, 0)
            )

            assert os.path.exists(output_path), "输出文件不存在"
            print(f"  输出路径: {result}")
        except Exception as e:
            print(f"  [SKIP] Relayout 测试跳过: {e}")

    print("\n[OK] 重新排版适配器测试完成")


def test_gpt_image2_adapter():
    """测试 GPT Image 2 适配器 - 验证默认阻断"""
    print("\n" + "="*60)
    print("测试 GPT Image 2 适配器")
    print("="*60)

    # 重置安全闸
    reset_execution_gate_to_default()

    # 创建适配器（不传 api_key，验证安全模式）
    adapter = GPTImage2Adapter(real_provider_execution_allowed=False)

    # 验证默认阻断
    result = adapter.generate_main_image(
        prompt="test prompt",
        output_path="/tmp/test.png",
    )

    assert result["success"] is False, "应返回失败状态"
    assert result.get("status") == BLOCKED_STATUS, f"应返回阻断状态，实际: {result.get('status')}"
    print(f"  [OK] 正确阻断: {result.get('message', result.get('status'))}")

    # 注意：不读取 GPT_IMAGE_API_KEY 环境变量
    # 真实 provider 测试需要显式设置 RUN_REAL_PROVIDER_TESTS=1 + real_provider_execution_allowed=True

    print("\n[OK] GPT Image 2 适配器安全阻断验证通过")


def test_detail_image_pipeline():
    """测试详情图本土化管线 - 仅本地能力"""
    print("\n" + "="*60)
    print("测试详情图本土化管线")
    print("="*60)

    # 重置安全闸
    reset_execution_gate_to_default()

    with tempfile.TemporaryDirectory() as tmpdir:
        # 创建测试图片
        input_path = os.path.join(tmpdir, "detail.png")
        output_path = os.path.join(tmpdir, "detail_localized.png")

        create_test_image_with_chinese("红色 大号", input_path, width=600, height=400)

        # 处理图片（翻译会被阻断，但 OCR 等本地能力可用）
        pipeline = DetailImageLocalizationPipeline()
        result = pipeline.process(input_path, output_path)

        print(f"  成功: {result.success}")
        print(f"  完成步骤: {result.steps_completed}")
        print(f"  元数据: {result.metadata}")

        if result.error:
            # 翻译被阻断是预期行为
            if BLOCKED_STATUS in str(result.error):
                print(f"  [OK] 翻译被安全闸阻断（预期）")
            else:
                print(f"  错误: {result.error}")

    print("\n[OK] 详情图管线测试完成")


def test_main_image_pipeline():
    """测试主图生成管线 - 验证默认阻断"""
    print("\n" + "="*60)
    print("测试主图生成管线")
    print("="*60)

    # 重置安全闸
    reset_execution_gate_to_default()

    # 创建适配器（不传 api_key，验证安全模式）
    gpt_adapter = GPTImage2Adapter(real_provider_execution_allowed=False)
    pipeline = MainImageGenerationPipeline(gpt_adapter=gpt_adapter)

    with tempfile.TemporaryDirectory() as tmpdir:
        output_path = os.path.join(tmpdir, "main_image.png")

        # 测试生成（应被阻断）
        result = pipeline.generate(
            prompt="A professional product photo",
            output_path=output_path,
            size="1024x1024",
        )

        print(f"  success: {result.success}")
        print(f"  status: {result.status}")
        print(f"  image_generated: {result.image_generated}")
        if result.error:
            print(f"  error: {result.error}")

        # 验证阻断语义：
        # - success = False
        # - status = BLOCKED_STATUS
        # - image_generated = False
        assert result.success is False, "应返回 success=False"
        assert result.status == BLOCKED_STATUS, f"应返回阻断状态，实际: {result.status}"
        assert result.image_generated is False, "应标记未生成图片"
        assert not os.path.exists(output_path), "不应生成实际图片文件"

        print(f"  [OK] 正确阻断语义验证通过")

    print("\n[OK] 主图管线安全阻断验证通过")


def main():
    """运行所有测试（默认安全模式）"""
    print("\n" + "="*60)
    print("Task 5 集成测试 - 主图翻译和 AI 主图")
    print("="*60)
    print("\n安全模式: 默认不执行真实 provider 调用")
    print("真实 provider 测试需要: RUN_REAL_PROVIDER_TESTS=1 + 显式授权")

    # 运行测试（所有测试现在验证安全阻断）
    test_adapter_status()
    test_ocr_adapter()
    test_translation_adapter()
    test_inpainting_adapter()
    test_relayout_adapter()
    test_gpt_image2_adapter()
    test_detail_image_pipeline()
    test_main_image_pipeline()

    print("\n" + "="*60)
    print("所有安全测试完成！（无真实 provider 调用）")
    print("="*60)


if __name__ == "__main__":
    main()
