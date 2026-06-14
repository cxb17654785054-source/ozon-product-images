# -*- coding: utf-8 -*-
"""Validate low-review-moat refill sample files before local evidence import."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.config import settings
from app.services.public_ozon_review_evidence import (
    PublicReviewEvidenceError,
    build_public_review_supplement,
)


PLACEHOLDER_MARKER = "REPLACE_WITH_REAL_PRODUCT_URL"


def _package_base_dir(package: dict[str, Any]) -> Path:
    package_path = package.get("package_path")
    if isinstance(package_path, str) and package_path:
        return Path(package_path).parent
    return Path.cwd()


def _resolve_sample_path(path_value: object, base_dir: Path) -> Path:
    path = Path(str(path_value or ""))
    if path.is_absolute():
        return path
    if path.exists():
        return path
    candidate = base_dir / path.name
    if candidate.exists():
        return candidate
    return path


def _load_payload(path: Path) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    if not path.exists():
        return None, [{"code": "PUBLIC_REVIEW_SAMPLE_FILE_MISSING", "message": f"sample file not found: {path}"}]
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return None, [{"code": "PUBLIC_REVIEW_SAMPLE_JSON_INVALID", "message": str(exc)}]
    if not isinstance(payload, dict):
        return None, [{"code": "PUBLIC_REVIEW_PAYLOAD_INVALID", "message": "sample payload must be a JSON object"}]
    return payload, []


def _sample_threshold_errors(
    samples: object,
    *,
    target_rating_min: float,
    target_review_count_max: int,
) -> list[dict[str, Any]]:
    if not isinstance(samples, list):
        return [{"code": "PUBLIC_REVIEW_SAMPLES_INVALID", "message": "samples must be a list"}]

    errors: list[dict[str, Any]] = []
    for index, sample in enumerate(samples):
        if not isinstance(sample, dict):
            errors.append(
                {
                    "code": "PUBLIC_REVIEW_SAMPLE_INVALID",
                    "message": "each sample must be an object",
                    "sample_index": index,
                }
            )
            continue
        url = str(sample.get("url") or sample.get("product_url") or "")
        if PLACEHOLDER_MARKER in url:
            errors.append(
                {
                    "code": "PUBLIC_REVIEW_URL_PLACEHOLDER",
                    "message": "replace placeholder URL with a real Ozon /product/ URL",
                    "sample_index": index,
                }
            )
        try:
            rating = float(str(sample.get("rating") or sample.get("avg_rating")).replace(",", ".").strip())
            if rating < target_rating_min:
                errors.append(
                    {
                        "code": "PUBLIC_REVIEW_RATING_BELOW_TARGET",
                        "message": f"rating must be >= {target_rating_min}",
                        "sample_index": index,
                    }
                )
        except (TypeError, ValueError):
            pass
        try:
            raw_review_count = (
                sample.get("review_count")
                or sample.get("reviews")
                or sample.get("reviews_count")
                or sample.get("avg_review_count")
            )
            review_count = int(float(str(raw_review_count).replace(" ", "").strip()))
            if review_count > target_review_count_max:
                errors.append(
                    {
                        "code": "PUBLIC_REVIEW_COUNT_ABOVE_TARGET",
                        "message": f"review_count must be <= {target_review_count_max}",
                        "sample_index": index,
                    }
                )
        except (TypeError, ValueError):
            pass
    return errors


def _import_command(package: dict[str, Any], product_id: int, sample_path: str) -> str:
    for command in package.get("import_commands") or []:
        if isinstance(command, str) and f"--product-id {product_id} " in command:
            return command
    return f"py tools\\persist_public_ozon_review_evidence.py --product-id {product_id} --input {sample_path}"


def _validate_item(package: dict[str, Any], item: dict[str, Any], base_dir: Path) -> dict[str, Any]:
    product_id = int(item["product_id"])
    sample_path_text = str(item.get("sample_template_path") or "")
    sample_path = _resolve_sample_path(sample_path_text, base_dir)
    target_rating_min = float(item.get("target_rating_min") or 4.0)
    target_review_count_max = int(item.get("target_review_count_max") or 1000)
    min_sample_size = int(item.get("required_public_review_sample_size") or settings.ozon_review_risk_public_min_sample_size)

    payload, errors = _load_payload(sample_path)
    supplement = None
    if payload is not None:
        errors.extend(
            _sample_threshold_errors(
                payload.get("samples"),
                target_rating_min=target_rating_min,
                target_review_count_max=target_review_count_max,
            )
        )
        try:
            supplement = build_public_review_supplement(
                payload.get("samples"),
                scraped_at=str(payload.get("scraped_at") or ""),
                min_sample_size=min_sample_size,
            )
        except PublicReviewEvidenceError as exc:
            errors.append({"code": exc.code, "message": exc.message})

    status = "blocked" if errors else "import_ready"
    result = {
        "product_id": product_id,
        "keyword": item.get("keyword"),
        "sample_path": str(sample_path),
        "status": status,
        "target_rating_min": target_rating_min,
        "target_review_count_max": target_review_count_max,
        "required_public_review_sample_size": min_sample_size,
        "errors": errors,
        "import_command": _import_command(package, product_id, sample_path_text),
    }
    if supplement is not None and not errors:
        result["supplement"] = supplement
    return result


def validate_low_review_moat_refill_package(package: dict[str, Any]) -> dict[str, Any]:
    """Validate all per-product sample files referenced by a refill package."""
    base_dir = _package_base_dir(package)
    items = [
        _validate_item(package, item, base_dir)
        for item in package.get("collection_list") or []
        if isinstance(item, dict) and isinstance(item.get("product_id"), int)
    ]
    ready_count = sum(1 for item in items if item["status"] == "import_ready")
    blocked_count = len(items) - ready_count
    return {
        "success": True,
        "read_only": True,
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "package_path": package.get("package_path"),
        "collection_item_count": len(items),
        "ready_for_import_count": ready_count,
        "blocked_count": blocked_count,
        "all_ready_for_import": bool(items) and blocked_count == 0,
        "items": items,
    }

