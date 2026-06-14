# -*- coding: utf-8 -*-
"""
自动类目匹配集成服务
====================
将类目匹配器集成到上架流程中，自动为新商品匹配合适的Ozon类目。
"""
from __future__ import annotations

import json
import logging
from typing import Any

from app.models.collected_product import CollectedProduct
from app.services.ozon_category_matcher import (
    CategoryMatchResult,
    OzonCategoryMatcher,
)
from app.services.ozon_api import OzonAPIClient
from app.services.minimax_client import MiniMaxClient

logger = logging.getLogger("services.category_auto_match")


async def auto_match_category(
    product: CollectedProduct,
    ozon_client: OzonAPIClient | None = None,
    ai_client: MiniMaxClient | None = None,
    validate_with_ai: bool = True,
    save_to_product: bool = True,
    db_session: Any = None,
) -> CategoryMatchResult:
    """
    自动匹配商品到Ozon类目

    Args:
        product: CollectedProduct 实例
        ozon_client: Ozon API 客户端 (可选，用于获取类目树)
        ai_client: AI 客户端 (可选，用于验证匹配结果)
        validate_with_ai: 是否启用AI验证
        save_to_product: 是否将结果保存到商品记录
        db_session: 数据库会话 (save_to_product=True时需要)

    Returns:
        CategoryMatchResult
    """
    # 初始化匹配器
    matcher = OzonCategoryMatcher(ozon_client=ozon_client, ai_client=ai_client)

    # 提取商品信息
    name_cn = product.name or ""
    name_ru = product.title_ru_seo or product.keyword_ru or ""
    description = product.rich_description or product.description or ""
    source_category = product.category or ""

    # 执行匹配
    result = await matcher.match(
        name_cn=name_cn,
        name_ru=name_ru,
        description=description,
        source_category=source_category,
        validate=validate_with_ai,
    )

    # 如果匹配成功且需要保存
    if result.success and result.best_match and save_to_product:
        best = result.best_match

        # 更新商品类目信息
        product.ozon_category_id = best.category_id

        # 更新 ozon_attributes 中的 type_id
        attrs = json.loads(product.ozon_attributes or "{}")
        if not isinstance(attrs, dict):
            attrs = {}

        if best.type_id:
            attrs["_type_id"] = best.type_id

        # 记录 type_name 用于关键词验证
        if best.type_name:
            attrs["_type_name"] = best.type_name

        # 记录匹配置信度和原因
        attrs["_category_match"] = {
            "confidence": best.confidence,
            "reasons": best.match_reasons,
            "warnings": best.warning_flags,
            "ai_validation": result.ai_validation,
            "type_name": best.type_name,
        }

        product.ozon_attributes = json.dumps(attrs, ensure_ascii=False)

        # 如果有数据库会话，提交更改
        if db_session:
            await db_session.commit()
            logger.info(
                f"商品 {product.id} 类目匹配完成: "
                f"category_id={best.category_id}, type_id={best.type_id}, "
                f"confidence={best.confidence:.0%}"
            )

    return result


async def batch_auto_match_categories(
    products: list[CollectedProduct],
    ozon_client: OzonAPIClient | None = None,
    ai_client: MiniMaxClient | None = None,
    validate_with_ai: bool = True,
    db_session: Any = None,
) -> dict[int, CategoryMatchResult]:
    """
    批量自动匹配商品类目

    Args:
        products: CollectedProduct 实例列表
        ozon_client: Ozon API 客户端
        ai_client: AI 客户端
        validate_with_ai: 是否启用AI验证
        db_session: 数据库会话

    Returns:
        {product_id: CategoryMatchResult}
    """
    results = {}

    for product in products:
        result = await auto_match_category(
            product=product,
            ozon_client=ozon_client,
            ai_client=ai_client,
            validate_with_ai=validate_with_ai,
            save_to_product=True,
            db_session=db_session,
        )
        results[product.id] = result

    return results


def get_category_match_summary(result: CategoryMatchResult) -> str:
    """生成类目匹配结果的中文摘要"""
    if not result.success:
        return f"类目匹配失败: {result.error}"

    best = result.best_match
    if not best:
        return "类目匹配失败: 无匹配结果"

    summary_parts = [
        f"类目: {' > '.join(best.category_path)}",
        f"类型: {best.type_name} (ID: {best.type_id})",
        f"置信度: {best.confidence:.0%}",
    ]

    if best.match_reasons:
        summary_parts.append(f"匹配依据: {', '.join(best.match_reasons[:3])}")

    if best.warning_flags:
        summary_parts.append(f"警告: {'; '.join(best.warning_flags)}")

    if result.ai_validation:
        verdict = result.ai_validation.get("verdict", "")
        if verdict == "correct":
            summary_parts.append("AI验证: ✓ 通过")
        elif verdict == "incorrect":
            summary_parts.append("AI验证: ✗ 类目错误")
        elif verdict == "uncertain":
            summary_parts.append("AI验证: ⚠ 需要人工审核")

    return " | ".join(summary_parts)
