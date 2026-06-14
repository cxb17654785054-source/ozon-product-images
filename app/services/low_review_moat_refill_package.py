# -*- coding: utf-8 -*-
"""Build executable low-review-moat refill packages from replacement plans."""
from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Iterable


HIGH_MOAT_CODE = "ozon_review_count_above_configured_maximum"
PACKAGE_FILENAME = "low_review_moat_refill_package.json"
GENERIC_KEYWORDS = {"низкоконкурентный товар ozon"}
CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")
CJK_RE = re.compile(r"[\u3400-\u9fff]")


def _unique_ints(values: Iterable[object]) -> list[int]:
    seen = set()
    result = []
    for value in values:
        if isinstance(value, int) and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _template_path(package_dir: str | Path, product_id: int) -> str:
    return str(Path(package_dir) / f"product_{product_id}_public_review_samples.json")


def _is_high_moat_replacement(item: dict) -> bool:
    return (
        item.get("replacement_reason") == "high_review_moat"
        or HIGH_MOAT_CODE in set(item.get("blocker_codes") or [])
    )


def _is_valid_collection_keyword(keyword: object) -> bool:
    if not isinstance(keyword, str):
        return False
    normalized = keyword.strip().lower()
    return bool(
        normalized
        and normalized not in GENERIC_KEYWORDS
        and CYRILLIC_RE.search(keyword)
        and not CJK_RE.search(keyword)
    )


def _excluded_high_moat_ids(replacement_plan: dict) -> list[int]:
    return _unique_ints(
        item.get("product_id")
        for item in replacement_plan.get("replacement_items") or []
        if isinstance(item, dict) and _is_high_moat_replacement(item)
    )


def _blocked_keyword_requirement(product_id: int, keyword: object) -> dict:
    return {
        "product_id": product_id,
        "keyword": keyword if isinstance(keyword, str) else "",
        "status": "blocked_keyword_missing_or_invalid",
        "blocker_code": "keyword_missing_or_invalid",
        "reason": "Executable Ozon collection keywords must be non-generic Russian/Cyrillic text.",
    }


def _collection_list_and_blocked_keywords(
    replacement_plan: dict,
    excluded_ids: set[int],
    package_dir: str | Path,
) -> tuple[list[dict], list[dict]]:
    refill = replacement_plan.get("refill_collection_plan") or {}
    source_ids = _unique_ints(refill.get("source_product_ids") or [])
    by_id = {
        item.get("product_id"): item
        for item in refill.get("keyword_requirements") or []
        if isinstance(item, dict) and isinstance(item.get("product_id"), int)
    }

    collection = []
    blocked_keywords = []
    for product_id in source_ids:
        if product_id in excluded_ids:
            continue
        requirement = by_id.get(product_id)
        if not requirement:
            continue
        if not _is_valid_collection_keyword(requirement.get("keyword")):
            blocked_keywords.append(_blocked_keyword_requirement(product_id, requirement.get("keyword")))
            continue
        collection.append(
            {
                "product_id": product_id,
                "keyword": requirement.get("keyword"),
                "target_review_count_max": requirement.get("target_review_count_max")
                or refill.get("target_review_count_max"),
                "target_rating_min": requirement.get("target_rating_min") or refill.get("target_rating_min"),
                "required_public_review_sample_size": requirement.get("required_public_review_sample_size")
                or refill.get("required_public_review_sample_size"),
                "status": "requires_real_public_ozon_product_samples",
                "sample_template_path": _template_path(package_dir, product_id),
            }
        )
    return collection, blocked_keywords


def _sample_template(item: dict) -> dict:
    sample_count = int(item.get("required_public_review_sample_size") or 3)
    target_rating = float(item.get("target_rating_min") or 4.0)
    target_review_count = int(item.get("target_review_count_max") or 1000)
    samples = [
        {
            "url": "https://www.ozon.ru/product/REPLACE_WITH_REAL_PRODUCT_URL/",
            "rating": target_rating,
            "review_count": target_review_count,
        }
        for _ in range(sample_count)
    ]
    return {
        "scraped_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "samples": samples,
    }


def build_low_review_moat_refill_package(replacement_plan: dict, package_dir: str | Path) -> dict:
    """Convert a low-review replacement plan into executable local refill instructions."""
    excluded_ids = set(_excluded_high_moat_ids(replacement_plan))
    collection, blocked_keywords = _collection_list_and_blocked_keywords(replacement_plan, excluded_ids, package_dir)
    inherited_blocked_keywords = (
        (replacement_plan.get("refill_collection_plan") or {}).get("blocked_keyword_requirements") or []
    )
    templates = [
        {
            "product_id": item["product_id"],
            "path": item["sample_template_path"],
            "template": _sample_template(item),
        }
        for item in collection
    ]
    import_commands = [
        (
            "py tools\\persist_public_ozon_review_evidence.py "
            f"--product-id {item['product_id']} --input {item['sample_template_path']}"
        )
        for item in collection
    ]

    return {
        "success": True,
        "read_only": True,
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "source_run": replacement_plan.get("source_run"),
        "source_report_path": replacement_plan.get("source_report_path"),
        "excluded_high_moat_product_ids": sorted(excluded_ids),
        "blocked_keyword_requirements": [*inherited_blocked_keywords, *blocked_keywords],
        "collection_item_count": len(collection),
        "collection_list": collection,
        "sample_json_templates": templates,
        "import_commands": import_commands,
        "db_only_acceptance_recheck_command": (
            "py tools\\run_operator_acceptance.py --output-dir "
            f"{Path(package_dir)}"
        ),
    }


def write_low_review_moat_refill_package(replacement_plan: dict, output_dir: Path) -> dict:
    """Write a refill package and its per-product public review JSON templates."""
    output_dir.mkdir(parents=True, exist_ok=True)
    package = build_low_review_moat_refill_package(replacement_plan, output_dir)
    for template in package["sample_json_templates"]:
        path = Path(template["path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(template["template"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    package_path = output_dir / PACKAGE_FILENAME
    package_with_path = {**package, "package_path": str(package_path)}
    package_path.write_text(json.dumps(package_with_path, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return package_with_path
