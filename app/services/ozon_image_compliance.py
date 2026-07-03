# -*- coding: utf-8 -*-
"""Image compliance guard for Ozon listing preflight.

Deterministic local functions to audit image prompts and build safe prompt plans.
No external API calls, no image generation, no Ozon writes.

Blockers detected:
- Chinese/CJK characters in prompts
- Pure white/white-only background or cutout style language
- Price/discount/promo/platform badge terms
  (% ₽ руб sale discount hot sale bestseller хит скидка цена акция распродаж Ozon badge)
- Contact/channel terms (phone tel WhatsApp Telegram WeChat email)
- Missing product image (main_image or images fallback)
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

# CJK detection - covers CJK Unified Ideographs blocks
CJK_RE = re.compile(r"[一-鿿㐀-䶿豈-﫿]")

# Pure white background / cutout style detection
WHITE_BG_RE = re.compile(
    r"(white\s*background|pure\s*white\s*background|белый\s*фон|чисто\s*белый\s*фон|"
    r"на\s*белом\s*фон|cutout|cut\s*out|вырезан|обрезан|isolated\s*on\s*white\s*background|"
    r"white\s*only\s*background|фон\s*белый\s*только|ровный\s*белый\s*фон)",
    re.IGNORECASE,
)

# Price/discount/promo/badge terms
PROMO_BADGE_RE = re.compile(
    r"(%|₽|руб\.|руб|sale|discount|hot\s*sale|bestseller|best\s*seller|"
    r"хит|скидк|цена|акци[яи]|распродаж|promo|promotion|"
    r"ozon\s*badge|badge\s*ozon|ozon\s*label|label\s*ozon|"
    r"special\s*offer|limited\s*offer|限时|特价|促销|"
    r"返现|抽奖|优惠|赠品|包邮|包邮哦|买一送一|秒杀|爆款)",
    re.IGNORECASE,
)

# Contact/channel terms
CONTACT_RE = re.compile(
    r"(phone|tel|telephone|whatsapp|telegram|wechat|"
    r"e-mail|email|mail|contact|@|channel|"
    r"微信|威信|手机|电话|联系|客服|QQ|qq)",
    re.IGNORECASE,
)

# QR code detection
QR_CODE_RE = re.compile(
    r"(qr\s*code|qr-code|二维码|扫码|扫一扫)",
    re.IGNORECASE,
)

# Other platform logos/brands
PLATFORM_LOGO_RE = re.compile(
    r"(1688|alibaba|淘宝|天猫|京东|拼多多|拼多多|抖音|小红书|aliexpress|amazon|ebay|wildberries)",
    re.IGNORECASE,
)

# Professional photography style markers to REQUIRE in generated prompts
PRO_PHOTO_MARKERS = [
    "high-end professional product photography",
    "studio lighting",
    "realistic natural setting",
    "no pure white backdrop",
    "no price labels",
    "no promo badges",
    "no contact info",
    "no Chinese characters",
]


@dataclass
class ImageComplianceReport:
    """Report of image compliance audit."""

    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    detected_issues: list[str] = field(default_factory=list)
    has_main_image: bool = False
    image_count: int = 0


def _has_cjk(value: str) -> bool:
    """Check if string contains CJK characters."""
    return bool(value and CJK_RE.search(value))


def _has_white_bg_language(value: str) -> bool:
    """Check if string contains white background/cutout style language."""
    return bool(value and WHITE_BG_RE.search(value))


def _has_promo_badge_terms(value: str) -> bool:
    """Check if string contains price/discount/promo/badge terms."""
    return bool(value and PROMO_BADGE_RE.search(value))


def _has_contact_terms(value: str) -> bool:
    """Check if string contains contact/channel terms."""
    return bool(value and CONTACT_RE.search(value))


def _has_qr_code_terms(value: str) -> bool:
    """Check if string contains QR code terms."""
    return bool(value and QR_CODE_RE.search(value))


def _has_platform_logo_terms(value: str) -> bool:
    """Check if string contains other platform logo terms."""
    return bool(value and PLATFORM_LOGO_RE.search(value))


def _load_json(value: str | None, default: Any) -> Any:
    """Load JSON from string with fallback default."""
    if not value:
        return default
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return default


def audit_image_prompt(prompt: str) -> dict:
    """Audit an image prompt for compliance violations.

    Args:
        prompt: Image generation prompt to audit.

    Returns:
        dict with:
            - blockers: List of blocking violations (CJK, white bg, promo/badge, contact)
            - warnings: List of non-blocking warnings
            - detected_issues: All detected issues
            - is_clean: True if no blockers
    """
    report = ImageComplianceReport()
    issues = []

    if not prompt:
        report.warnings.append("Empty or missing prompt")
        return {
            "blockers": report.blockers,
            "warnings": report.warnings,
            "detected_issues": issues,
            "is_clean": False,
        }

    # Check CJK
    if _has_cjk(prompt):
        cjk_matches = CJK_RE.findall(prompt)
        issue = f"CJK characters detected: {cjk_matches[:5]}"
        report.blockers.append(issue)
        issues.append(issue)

    # Check white background/cutout style
    if _has_white_bg_language(prompt):
        match = WHITE_BG_RE.search(prompt)
        issue = f"White background/cutout style detected: '{match.group()}'"
        report.blockers.append(issue)
        issues.append(issue)

    # Check promo/badge terms
    if _has_promo_badge_terms(prompt):
        match = PROMO_BADGE_RE.search(prompt)
        issue = f"Promo/badge/price term detected: '{match.group()}'"
        report.blockers.append(issue)
        issues.append(issue)

    # Check contact terms
    if _has_contact_terms(prompt):
        match = CONTACT_RE.search(prompt)
        issue = f"Contact/channel term detected: '{match.group()}'"
        report.blockers.append(issue)
        issues.append(issue)

    # Check QR code terms
    if _has_qr_code_terms(prompt):
        match = QR_CODE_RE.search(prompt)
        issue = f"QR code term detected: '{match.group()}'"
        report.blockers.append(issue)
        issues.append(issue)

    # Check platform logo terms
    if _has_platform_logo_terms(prompt):
        match = PLATFORM_LOGO_RE.search(prompt)
        issue = f"Other platform logo/brand detected: '{match.group()}'"
        report.blockers.append(issue)
        issues.append(issue)

    is_clean = len(report.blockers) == 0

    return {
        "blockers": report.blockers,
        "warnings": report.warnings,
        "detected_issues": issues,
        "is_clean": is_clean,
    }


def build_image_prompt_plan(product: Any) -> tuple[dict, dict]:
    """Build a safe, deterministic image prompt plan from product data.

    Args:
        product: CollectedProduct-like object with:
            - main_image (str): Primary product image URL
            - images (str): JSON array of image URLs
            - title_ru_seo (str): Russian title for context
            - rich_description (str): Russian description for context
            - topic_tags (str): JSON array of topic tags for context
            - ozon_attributes (str/dict): Attribute values

    Returns:
        Tuple of (plan_dict, report_dict)
        plan_dict: {"base_prompt": str, "style_constraints": list[str], "image_source": str}
        report_dict: blockers, warnings, detected_issues, has_main_image, image_count
    """
    report = ImageComplianceReport()
    plan: dict[str, Any] = {}

    # Extract product data
    main_image = getattr(product, "main_image", "") or ""
    images_raw = getattr(product, "images", "") or "[]"
    images_list = _load_json(images_raw, [])
    title_ru = getattr(product, "title_ru_seo", "") or ""
    description_ru = getattr(product, "rich_description", "") or ""
    topic_tags_raw = getattr(product, "topic_tags", "") or "[]"
    topic_tags = _load_json(topic_tags_raw, [])
    ozon_attrs_raw = getattr(product, "ozon_attributes", "") or "{}"
    ozon_attrs = _load_json(ozon_attrs_raw, {})

    # Check image availability
    report.has_main_image = bool(main_image)
    report.image_count = len(images_list) if images_list else 0

    # Determine image source
    if main_image:
        image_source = main_image
    elif images_list and len(images_list) > 0:
        image_source = images_list[0]
        report.warnings.append("Using first image from images array as main_image fallback")
    else:
        report.blockers.append("No product image available. main_image or images must be provided.")
        return plan, {
            "blockers": report.blockers,
            "warnings": report.warnings,
            "detected_issues": report.detected_issues,
            "has_main_image": report.has_main_image,
            "image_count": report.image_count,
        }

    plan["image_source"] = image_source

    # Build base prompt from safe product context
    # Use Russian title/description if available, sanitize out forbidden terms
    context_parts = []

    # Title contribution - sanitize
    if title_ru:
        title_clean = _sanitize_text_for_prompt(title_ru)
        if title_clean:
            context_parts.append(f"Product: {title_clean}")

    # Topic tags contribution - sanitize
    if topic_tags and isinstance(topic_tags, list):
        safe_tags = []
        for tag in topic_tags[:3]:
            if isinstance(tag, str):
                tag_clean = _sanitize_text_for_prompt(tag)
                if tag_clean:
                    safe_tags.append(tag_clean)
        if safe_tags:
            context_parts.append(f"Features: {', '.join(safe_tags)}")

    # Extract safe attribute values - sanitize
    attr_values = _extract_safe_attribute_values(ozon_attrs)
    if attr_values:
        context_parts.append(f"Details: {', '.join(attr_values[:3])}")

    # Build base prompt with professional style requirements
    base_prompt = " ".join(context_parts) if context_parts else "Product photography"

    # Add mandatory professional style constraints
    style_constraints = list(PRO_PHOTO_MARKERS)

    # Final prompt structure
    full_prompt = f"{base_prompt}. {', '.join(style_constraints[:4])}"
    plan["base_prompt"] = full_prompt
    plan["style_constraints"] = style_constraints

    # Audit the generated prompt to ensure it's clean
    audit_result = audit_image_prompt(full_prompt)
    if audit_result["blockers"]:
        report.blockers.extend(audit_result["blockers"])
        report.warnings.append("Generated prompt has compliance issues")

    return plan, {
        "blockers": report.blockers,
        "warnings": report.warnings,
        "detected_issues": report.detected_issues,
        "has_main_image": report.has_main_image,
        "image_count": report.image_count,
    }


def _sanitize_text_for_prompt(text: str) -> str:
    """Remove forbidden terms and CJK from text for prompt usage."""
    if not text:
        return ""

    # Remove CJK
    text = CJK_RE.sub("", text)

    # Remove promo/badge terms
    text = PROMO_BADGE_RE.sub("", text)

    # Remove contact terms
    text = CONTACT_RE.sub("", text)

    # Remove white background language
    text = WHITE_BG_RE.sub("", text)

    # Remove QR code terms
    text = QR_CODE_RE.sub("", text)

    # Remove platform logo terms
    text = PLATFORM_LOGO_RE.sub("", text)

    # Clean up whitespace
    text = re.sub(r"\s+", " ", text).strip()

    return text


def _extract_safe_attribute_values(ozon_attrs: dict) -> list[str]:
    """Extract safe (non-CJK, non-forbidden) attribute values."""
    values = []
    for key, value in ozon_attrs.items():
        if key.startswith("_"):
            continue
        if isinstance(value, dict):
            continue  # Skip dictionary value IDs
        if isinstance(value, str):
            clean = _sanitize_text_for_prompt(value)
            if clean and len(clean) >= 3:
                values.append(clean)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, str):
                    clean = _sanitize_text_for_prompt(item)
                    if clean and len(clean) >= 3:
                        values.append(clean)
    return values


# ═══════════════════════════════════════════════════════════════════════════
# 图片导入预检模块 (Image Import Preflight)
# ═══════════════════════════════════════════════════════════════════════════

# Ozon 图片要求常量
OZON_MIN_IMAGE_SIZE = 500        # 最小边长
OZON_RECOMMENDED_SIZE = 1000     # 推荐边长
OZON_MIN_ASPECT_RATIO = 0.5      # 最小宽高比
OZON_MAX_ASPECT_RATIO = 2.0      # 最大宽高比
OZON_SUPPORTED_ASPECT_RATIOS = [  # 推荐宽高比
    (1, 1),     # 正方形
    (3, 4),     # 竖版
    (4, 3),     # 横版
    (2, 3),     # 竖版 2:3
]


@dataclass
class ImageImportComplianceReport:
    """图片导入合规报告."""
    url: str
    is_compliant: bool = False
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    
    # 图片元数据
    width: int | None = None
    height: int | None = None
    aspect_ratio: float | None = None
    format: str | None = None
    file_size: int | None = None
    
    # 合规检查结果
    size_ok: bool = False
    aspect_ratio_ok: bool = False
    cjk_text_detected: bool = False
    watermark_detected: bool = False
    blur_detected: bool = False
    white_bg_detected: bool = False
    platform_logo_detected: bool = False
    
    # 自动修复
    auto_fix_available: list[str] = field(default_factory=list)
    
    # 质量评分
    quality_score: float = 0.0  # 0-100
    
    def to_dict(self) -> dict:
        return {
            "url": self.url,
            "is_compliant": self.is_compliant,
            "blockers": self.blockers,
            "warnings": self.warnings,
            "width": self.width,
            "height": self.height,
            "aspect_ratio": self.aspect_ratio,
            "format": self.format,
            "file_size": self.file_size,
            "size_ok": self.size_ok,
            "aspect_ratio_ok": self.aspect_ratio_ok,
            "cjk_text_detected": self.cjk_text_detected,
            "watermark_detected": self.watermark_detected,
            "blur_detected": self.blur_detected,
            "white_bg_detected": self.white_bg_detected,
            "platform_logo_detected": self.platform_logo_detected,
            "auto_fix_available": self.auto_fix_available,
            "quality_score": self.quality_score,
        }


def audit_image_for_ozon_import(
    image_url: str,
    download_image: bool = False,
    check_content: bool = False,
) -> ImageImportComplianceReport:
    """
    预检图片是否适合 Ozon 导入.
    
    Args:
        image_url: 图片URL
        download_image: 是否下载图片进行深度检查
        check_content: 是否进行内容检查（OCR等）
    
    Returns:
        ImageImportComplianceReport
    """
    report = ImageImportComplianceReport(url=image_url)
    
    # 1. URL 基础检查
    if not image_url:
        report.blockers.append("图片URL为空")
        return report
    
    # 2. URL 协议检查
    if not image_url.startswith(("http://", "https://")):
        report.blockers.append(f"无效的URL协议: {image_url[:30]}")
        return report
    
    # 3. URL 中的平台标识检查
    if PLATFORM_LOGO_RE.search(image_url):
        report.platform_logo_detected = True
        report.warnings.append("URL中包含平台标识，建议使用公开托管的图片")
    
    # 4. 如果需要下载图片进行深度检查
    if download_image:
        try:
            _audit_downloaded_image(image_url, report, check_content)
        except Exception as e:
            report.warnings.append(f"图片下载/检查失败: {str(e)[:50]}")
    
    # 5. 计算质量评分
    report.quality_score = _calculate_image_quality_score(report)
    
    # 6. 判断是否合规
    report.is_compliant = len(report.blockers) == 0
    
    return report


def _audit_downloaded_image(
    image_url: str,
    report: ImageImportComplianceReport,
    check_content: bool = False,
) -> None:
    """下载并检查图片."""
    import tempfile
    import urllib.request
    
    try:
        from PIL import Image
        import io
    except ImportError:
        report.warnings.append("PIL未安装，跳过图片尺寸检查")
        return
    
    try:
        # 下载图片
        with urllib.request.urlopen(image_url, timeout=10) as response:
            data = response.read()
            report.file_size = len(data)
            
            # 检查文件大小（Ozon 最大 10MB）
            if report.file_size > 10 * 1024 * 1024:
                report.blockers.append(f"图片文件过大: {report.file_size / 1024 / 1024:.1f}MB > 10MB")
            
            # 打开图片
            img = Image.open(io.BytesIO(data))
            report.width, report.height = img.size
            report.format = img.format
            
            # 检查尺寸
            min_dimension = min(report.width, report.height)
            if min_dimension < OZON_MIN_IMAGE_SIZE:
                report.blockers.append(
                    f"图片尺寸不足: {report.width}x{report.height}, "
                    f"最小边长应 ≥ {OZON_MIN_IMAGE_SIZE}px"
                )
                report.auto_fix_available.append("resize_image")
            elif min_dimension < OZON_RECOMMENDED_SIZE:
                report.warnings.append(
                    f"图片尺寸建议提升: {report.width}x{report.height}, "
                    f"推荐边长 ≥ {OZON_RECOMMENDED_SIZE}px"
                )
            else:
                report.size_ok = True
            
            # 检查宽高比
            report.aspect_ratio = report.width / report.height
            if not (OZON_MIN_ASPECT_RATIO <= report.aspect_ratio <= OZON_MAX_ASPECT_RATIO):
                report.blockers.append(
                    f"宽高比不在推荐范围: {report.aspect_ratio:.2f}, "
                    f"推荐 {OZON_MIN_ASPECT_RATIO}-{OZON_MAX_ASPECT_RATIO}"
                )
            else:
                report.aspect_ratio_ok = True
            
            # 检查图片格式
            if report.format and report.format.upper() not in ("JPEG", "JPG", "PNG", "WEBP"):
                report.warnings.append(f"图片格式非推荐: {report.format}, 推荐JPEG/PNG/WEBP")
            
            # 检查模糊度（拉普拉斯方差）
            if _check_image_blur(img):
                report.blur_detected = True
                report.warnings.append("图片可能模糊，建议使用更清晰的图片")
            
            # 检查白底（简化版）
            if _check_white_background(img):
                report.white_bg_detected = True
                report.warnings.append("图片可能为纯白背景，Ozon推荐场景图或非纯白背景")
            
            # 内容检查（OCR检测中文）
            if check_content:
                try:
                    cjk_result = _detect_cjk_in_image(img)
                    if cjk_result["has_cjk"]:
                        report.cjk_text_detected = True
                        report.blockers.append(
                            f"图片中检测到中文文字: {cjk_result['text_preview']}"
                        )
                        report.auto_fix_available.append("translate_and_inpaint")
                except Exception as e:
                    report.warnings.append(f"OCR检查失败: {str(e)[:30]}")
    
    except urllib.error.URLError as e:
        report.blockers.append(f"图片URL无法访问: {str(e)[:50]}")
    except Exception as e:
        report.blockers.append(f"图片处理失败: {str(e)[:50]}")


def _check_image_blur(img: "Image.Image") -> bool:
    """检查图片是否模糊（拉普拉斯方差法）."""
    try:
        import numpy as np
        import cv2
        
        # 转换为灰度图
        gray = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2GRAY)
        
        # 计算拉普拉斯方差
        laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
        
        # 阈值：低于100认为模糊
        return laplacian_var < 100
    except ImportError:
        return False
    except Exception:
        return False


def _check_white_background(img: "Image.Image") -> bool:
    """检查图片是否为纯白背景."""
    try:
        import numpy as np
        
        # 转换为numpy数组
        arr = np.array(img)
        
        # 检查边缘像素是否大部分为白色
        if len(arr.shape) == 3:
            # 彩色图
            edges = np.concatenate([
                arr[0, :, :],      # 上边
                arr[-1, :, :],     # 下边
                arr[:, 0, :],      # 左边
                arr[:, -1, :],     # 右边
            ])
            # 白色阈值 (240-255)
            white_pixels = np.sum(np.all(edges >= 240, axis=1)) if len(edges.shape) == 2 else 0
            total_pixels = edges.shape[0]
            white_ratio = white_pixels / total_pixels if total_pixels > 0 else 0
            
            return white_ratio > 0.9  # 90%以上边缘为白色
        return False
    except Exception:
        return False


def _detect_cjk_in_image(img: "Image.Image") -> dict:
    """检测图片中的中文文字."""
    try:
        from rapidocr_onnxruntime import RapidOCR
        
        ocr = RapidOCR()
        result, _ = ocr(np.array(img))
        
        if result:
            texts = [item[1] for item in result]
            full_text = " ".join(texts)
            has_cjk = bool(CJK_RE.search(full_text))
            
            return {
                "has_cjk": has_cjk,
                "text_count": len(texts),
                "text_preview": full_text[:50] if full_text else "",
                "texts": texts[:5],  # 只返回前5个
            }
        return {"has_cjk": False, "text_count": 0, "text_preview": "", "texts": []}
    except ImportError:
        return {"has_cjk": False, "text_count": 0, "text_preview": "OCR未安装", "texts": []}
    except Exception as e:
        return {"has_cjk": False, "text_count": 0, "text_preview": str(e)[:30], "texts": []}


def _calculate_image_quality_score(report: ImageImportComplianceReport) -> float:
    """计算图片质量评分（0-100）."""
    score = 0.0
    
    # 基础URL检查（20分）
    if report.url and report.url.startswith(("http://", "https://")):
        score += 20
    
    # 尺寸检查（30分）
    if report.size_ok:
        score += 30
    elif report.width and report.height:
        min_dim = min(report.width, report.height)
        if min_dim >= 300:
            score += 15  # 部分分数
    
    # 宽高比检查（20分）
    if report.aspect_ratio_ok:
        score += 20
    
    # 无阻断项（30分）
    if not report.blockers:
        score += 30
    elif len(report.blockers) == 1:
        score += 15
    
    # 扣分项
    if report.cjk_text_detected:
        score -= 20
    if report.blur_detected:
        score -= 10
    if report.watermark_detected:
        score -= 10
    if report.white_bg_detected:
        score -= 5
    
    return max(0, min(100, score))


def audit_images_for_ozon_import(
    image_urls: list[str],
    download_images: bool = False,
    check_content: bool = False,
) -> dict:
    """
    批量检查多个图片的合规性.
    
    Args:
        image_urls: 图片URL列表
        download_images: 是否下载图片进行深度检查
        check_content: 是否进行内容检查
    
    Returns:
        dict with:
            - all_compliant: bool
            - reports: List[ImageImportComplianceReport]
            - summary: 统计信息
            - compliant_urls: 通过的URL列表
            - blocked_urls: 被阻断的URL列表
    """
    reports = []
    compliant_urls = []
    blocked_urls = []
    
    for url in image_urls:
        report = audit_image_for_ozon_import(
            url,
            download_image=download_images,
            check_content=check_content,
        )
        reports.append(report)
        
        if report.is_compliant:
            compliant_urls.append(url)
        else:
            blocked_urls.append(url)
    
    # 统计信息
    summary = {
        "total": len(image_urls),
        "compliant": len(compliant_urls),
        "blocked": len(blocked_urls),
        "compliance_rate": len(compliant_urls) / len(image_urls) * 100 if image_urls else 0,
        "avg_quality_score": sum(r.quality_score for r in reports) / len(reports) if reports else 0,
        "common_blockers": _get_common_blockers(reports),
        "auto_fix_available": _get_auto_fix_options(reports),
    }
    
    return {
        "all_compliant": len(blocked_urls) == 0,
        "reports": [r.to_dict() for r in reports],
        "summary": summary,
        "compliant_urls": compliant_urls,
        "blocked_urls": blocked_urls,
    }


def _get_common_blockers(reports: list[ImageImportComplianceReport]) -> list[dict]:
    """获取常见阻断原因."""
    blocker_counts: dict[str, int] = {}
    
    for report in reports:
        for blocker in report.blockers:
            # 简化阻断原因
            key = blocker.split(":")[0] if ":" in blocker else blocker
            blocker_counts[key] = blocker_counts.get(key, 0) + 1
    
    return [
        {"blocker": k, "count": v}
        for k, v in sorted(blocker_counts.items(), key=lambda x: x[1], reverse=True)
        [:5]  # 只返回前5个
    ]


def _get_auto_fix_options(reports: list[ImageImportComplianceReport]) -> list[str]:
    """获取可用的自动修复选项."""
    all_fixes = set()
    for report in reports:
        all_fixes.update(report.auto_fix_available)
    return list(all_fixes)
