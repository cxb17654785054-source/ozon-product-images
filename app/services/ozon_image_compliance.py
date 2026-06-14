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
