# -*- coding: utf-8 -*-
"""
图片合规检查和报告
==================
从 Ozon 商品导入结果中提取图片问题并生成报告。
"""
import json
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ImageIssue:
    """图片问题"""
    code: str
    level: str  # error, warning
    message: str
    field: str
    attribute_id: int = 0


@dataclass
class ImageComplianceCheckResult:
    """图片合规检查结果"""
    product_id: int
    offer_id: str
    status: str
    issues: list[ImageIssue] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        return any(i.level == "error" for i in self.issues)

    @property
    def has_warnings(self) -> bool:
        return any(i.level == "warning" for i in self.issues)

    @property
    def error_count(self) -> int:
        return sum(1 for i in self.issues if i.level == "error")

    @property
    def warning_count(self) -> int:
        return sum(1 for i in self.issues if i.level == "warning")


def parse_import_errors(import_info: dict) -> ImageComplianceCheckResult:
    """解析 Ozon 导入结果中的错误"""
    if not import_info:
        raise ValueError("Empty import info")

    result = import_info.get("result", {})
    items = result.get("items", [])

    if not items:
        raise ValueError("No items in import info")

    item = items[0]
    product_id = item.get("product_id", 0)
    offer_id = item.get("offer_id", "")
    status = item.get("status", "unknown")
    errors = item.get("errors", [])

    issues = []
    for err in errors:
        issue = ImageIssue(
            code=err.get("code", "UNKNOWN"),
            level=err.get("level", "error"),
            message=err.get("message") or err.get("description", ""),
            field=err.get("field", ""),
            attribute_id=err.get("attribute_id", 0),
        )
        issues.append(issue)

    return ImageComplianceCheckResult(
        product_id=product_id,
        offer_id=offer_id,
        status=status,
        issues=issues,
    )


def generate_fix_report(check_result: ImageComplianceCheckResult) -> str:
    """生成修复报告"""
    lines = []
    lines.append(f"# 图片合规检查报告")
    lines.append(f"")
    lines.append(f"## 商品信息")
    lines.append(f"- Product ID: {check_result.product_id}")
    lines.append(f"- Offer ID: {check_result.offer_id}")
    lines.append(f"- 状态: {check_result.status}")
    lines.append(f"")
    lines.append(f"## 问题统计")
    lines.append(f"- 错误: {check_result.error_count}")
    lines.append(f"- 警告: {check_result.warning_count}")
    lines.append(f"")

    if check_result.has_errors:
        lines.append(f"## 错误 (必须修复)")
        for issue in [i for i in check_result.issues if i.level == "error"]:
            lines.append(f"")
            lines.append(f"### {issue.code}")
            lines.append(f"- 字段: {issue.field or '(通用)'}")
            lines.append(f"- 属性ID: {issue.attribute_id}")
            lines.append(f"- 说明: {issue.message}")
            lines.append(get_fix_suggestion(issue.code))
        lines.append(f"")

    if check_result.has_warnings:
        lines.append(f"## 警告 (建议修复)")
        for issue in [i for i in check_result.issues if i.level == "warning"]:
            lines.append(f"")
            lines.append(f"### {issue.code}")
            lines.append(f"- 字段: {issue.field or '(通用)'}")
            lines.append(f"- 说明: {issue.message}")
            lines.append(get_fix_suggestion(issue.code))
        lines.append(f"")

    lines.append(f"## 修复建议")
    lines.append(f"1. 所有图片必须满足 Ozon 图片要求")
    lines.append(f"2. 主图和详情图都不能包含广告、联系方式、二维码")
    lines.append(f"3. 图片尺寸至少 1000x1000 像素")
    lines.append(f"4. 使用纯白背景或真实场景图")
    lines.append(f"5. 不允许其他平台水印和 Logo")

    return "\n".join(lines)


def get_fix_suggestion(error_code: str) -> str:
    """获取修复建议"""
    suggestions = {
        "pics_too_small": """
**修复方法**:
- 使用更高分辨率的图片 (至少 1000x1000 像素)
- 检查图片是否被压缩或缩放
- 提供原始高清图片""",

        "some_image_failed": """
**修复方法**:
- 确保图片链接可直接访问（无需登录）
- 使用稳定的服务器托管图片
- 检查图片 URL 是否有效
- 考虑将图片下载后重新上传""",

        "DESCRIPTION_DECLINE": """
**修复方法**:
- 移除图片上所有广告文字（返现、抽奖、优惠等）
- 移除电话、微信、QQ 等联系方式
- 移除二维码
- 移除其他平台 Logo（1688、淘宝等）
- 移除价格标识
- 使用干净的产品图片""",
    }

    return suggestions.get(error_code, "\n**修复方法**: 请参考 Ozon 图片要求文档")


def check_image_url_compliance(image_url: str) -> dict:
    """
    检查图片 URL 是否合规（本地检查，不下载图片）

    检查项:
    - URL 格式
    - 域名是否为已知问题域名
    - URL 中是否包含违规关键词
    """
    issues = []
    warnings = []

    # 检查 URL 格式
    if not image_url.startswith(("http://", "https://")):
        issues.append("URL 格式错误，必须以 http:// 或 https:// 开头")

    # 检查域名
    problem_domains = [
        "1688.com",  # 1688 图片可能有水印
        "taobaocdn.com",  # 淘宝 CDN
        "alicdn.com",  # 阿里 CDN
    ]

    for domain in problem_domains:
        if domain in image_url:
            warnings.append(f"图片来源为 {domain}，可能包含水印或广告信息")

    # 检查 URL 中的违规关键词
    promo_keywords = ["sale", "discount", "promo", "hot", "best"]
    for kw in promo_keywords:
        if kw.lower() in image_url.lower():
            warnings.append(f"URL 中包含促销关键词: {kw}")

    return {
        "url": image_url,
        "is_clean": len(issues) == 0,
        "issues": issues,
        "warnings": warnings,
    }


# Ozon 图片要求常量
OZON_IMAGE_REQUIREMENTS = {
    "min_width": 1000,
    "min_height": 1000,
    "max_file_size_mb": 10,
    "allowed_formats": ["JPEG", "PNG", "WebP"],
    "background": "白色背景最佳，允许真实场景",
    "content_rules": [
        "无广告文字（返现、抽奖、优惠等）",
        "无联系方式（电话、微信、QQ等）",
        "无二维码",
        "无其他平台水印或 Logo",
        "无价格标识",
        "无促销信息",
    ],
}
