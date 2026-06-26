# -*- coding: utf-8 -*-
"""Generate Preview from Existing Test Report

从已有测试产物生成 listing_image_package_v1_preview.json

禁止：
- 重新调用 GPT Image 2
- 重新调用百度翻译
- 重新跑真实生成流程
- 调用 Ozon
- 写 DB

允许：
- 读取已有测试报告
- 写一个新的本地 preview JSON
"""
from __future__ import annotations

import os
import sys
import json
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.listing_image_package_preview import (
    build_preview_from_test_report,
    ImageStatus,
    ImageRole,
    GenerationMode,
)


def main():
    """从已有测试报告生成预览"""
    print("\n" + "=" * 60)
    print("生成 listing_image_package_v1_preview.json")
    print("=" * 60)

    # 读取已有测试报告
    test_report_path = "data/test_output/pipeline_test/20260626_132021/test_report.json"

    if not os.path.exists(test_report_path):
        print(f"[ERROR] 测试报告不存在: {test_report_path}")
        return

    print(f"\n读取测试报告: {test_report_path}")

    with open(test_report_path, "r", encoding="utf-8") as f:
        report = json.load(f)

    print(f"  时间戳: {report.get('timestamp')}")
    print(f"  详情图总数: {report.get('detail_pipeline', {}).get('total', 0)}")
    print(f"  详情图成功: {report.get('detail_pipeline', {}).get('success', 0)}")

    # 生成预览
    output_path = "data/test_output/pipeline_test/20260626_132021/listing_image_package_v1_preview.json"

    preview = build_preview_from_test_report(
        test_report_path,
        product_id="38",
        output_path=output_path,
    )

    # 输出结果
    print("\n" + "-" * 60)
    print("预览结构生成完成")
    print("-" * 60)

    print(f"\n产品 ID: {preview.product_id}")
    print(f"版本: {preview.version}")
    print(f"时间戳: {preview.timestamp}")

    # 主图状态
    print("\n=== 主图 ===")
    if preview.main_image:
        print(f"  状态: {preview.main_image.status}")
        print(f"  路径: {preview.main_image.path}")
        print(f"  生成模式: {preview.main_image.generation_mode}")
        print(f"  generation_allowed: {preview.main_image.generation_allowed}")
        print(f"  real_provider_execution_allowed: {preview.main_image.real_provider_execution_allowed}")
    else:
        print("  无主图")

    # 支持图状态
    print("\n=== 支持图 ===")
    for i, img in enumerate(preview.supporting_images, 1):
        print(f"  [{i}] {os.path.basename(img.path)}")
        print(f"      角色: {img.role}")
        print(f"      状态: {img.status}")
        print(f"      文本块: {img.text_blocks_detected}, CJK: {img.cjk_blocks_detected}")
        if img.issues:
            print(f"      问题: {img.issues}")
        if img.ocr_review_needed:
            print(f"      [!] 需要人工复核")

    # 排除图
    print("\n=== 排除图 ===")
    for i, img in enumerate(preview.excluded_images, 1):
        print(f"  [{i}] {os.path.basename(img.path)}")
        print(f"      状态: {img.status}")
        print(f"      原因: {img.issues}")

    # 质量汇总
    print("\n=== 质量汇总 ===")
    summary = preview.quality_summary
    print(f"  处理图片总数: {summary.total_images_processed}")
    print(f"  成功: {summary.successful_images}")
    print(f"  失败: {summary.failed_images}")
    print(f"  排除: {summary.excluded_images}")
    print(f"  需复核: {summary.needs_review}")
    print(f"  主图生成: {summary.main_image_generated}")
    if summary.issues:
        print(f"  问题: {summary.issues}")

    # 安全闸状态
    print("\n=== 安全闸状态 ===")
    print(f"  ozon_import_payload_preview_allowed: {preview.ozon_import_payload_preview_allowed}")
    print(f"  ozon_api_allowed: {preview.ozon_api_allowed}")
    print(f"  ready_for_human_review: {preview.ready_for_human_review}")
    print(f"  ready_for_ozon_reimport: {preview.ready_for_ozon_reimport}")

    # 风险标记
    if preview.risk_flags:
        print("\n=== 风险标记 ===")
        for flag in preview.risk_flags:
            print(f"  - {flag}")

    print(f"\n输出文件: {output_path}")
    print("\n" + "=" * 60)
    print("完成!")
    print("=" * 60)


if __name__ == "__main__":
    main()