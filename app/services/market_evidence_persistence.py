# -*- coding: utf-8 -*-
"""Audited, idempotent persistence for verified Ozon Seller market evidence."""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.audit_log import AuditLog
from app.models.collected_product import CollectedProduct

MARKET_FIELDS = (
    "keyword",
    "search_count",
    "seller_count",
    "conversion_rate",
    "market_avg_price",
    "data_source",
)
OPTIONAL_MARKET_FIELDS = (
    "avg_review_count",
    "avg_reviews",
    "review_count",
    "reviews_count",
    "avg_rating",
    "rating",
)
PUBLIC_REVIEW_SOURCE = "public_ozon_scrape"
PUBLIC_REVIEW_METADATA_FIELDS = (
    "review_rating_source",
    "review_rating_sample_size",
    "review_rating_scraped_at",
    "review_rating_urls",
)


@dataclass
class MarketEvidencePersistenceError(Exception):
    """Structured error raised before or during market evidence persistence."""

    code: str
    message: str
    status_code: int = 422

    def __str__(self) -> str:
        return self.message


def _positive_number(value: Any, field: str) -> float:
    if isinstance(value, bool):
        raise MarketEvidencePersistenceError(
            "INVALID_MARKET_EVIDENCE",
            f"{field} must be a positive number",
        )
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise MarketEvidencePersistenceError(
            "INVALID_MARKET_EVIDENCE",
            f"{field} must be a positive number",
        ) from exc
    if not math.isfinite(number) or number <= 0:
        raise MarketEvidencePersistenceError(
            "INVALID_MARKET_EVIDENCE",
            f"{field} must be a positive number",
        )
    return number


def _positive_integer(value: Any, field: str) -> int:
    number = _positive_number(value, field)
    if not number.is_integer():
        raise MarketEvidencePersistenceError(
            "INVALID_MARKET_EVIDENCE",
            f"{field} must be a positive integer",
        )
    return int(number)


def _is_verified_seller_source(data_source: str) -> bool:
    source = data_source.lower()
    return "ozon" in source and "seller" in source


def _validate_public_review_metadata(market_evidence: dict[str, Any]) -> dict[str, Any]:
    if market_evidence.get("review_rating_source") != PUBLIC_REVIEW_SOURCE:
        return {}

    sample_size = _positive_integer(market_evidence.get("review_rating_sample_size"), "review_rating_sample_size")
    min_sample_size = settings.ozon_review_risk_public_min_sample_size
    if sample_size < min_sample_size:
        raise MarketEvidencePersistenceError(
            "PUBLIC_REVIEW_SAMPLE_TOO_SMALL",
            f"public review/rating evidence must include at least {min_sample_size} products",
        )

    scraped_at = market_evidence.get("review_rating_scraped_at")
    if not isinstance(scraped_at, str) or not scraped_at.strip():
        raise MarketEvidencePersistenceError(
            "PUBLIC_REVIEW_SCRAPED_AT_REQUIRED",
            "review_rating_scraped_at is required for public review/rating evidence",
        )

    urls = market_evidence.get("review_rating_urls")
    if not isinstance(urls, list):
        raise MarketEvidencePersistenceError(
            "PUBLIC_REVIEW_URLS_REQUIRED",
            "review_rating_urls must list the public Ozon product URLs used for review/rating evidence",
        )
    clean_urls = [str(url).strip() for url in urls if str(url).strip()]
    if len(clean_urls) < min_sample_size:
        raise MarketEvidencePersistenceError(
            "PUBLIC_REVIEW_URLS_TOO_FEW",
            f"review_rating_urls must include at least {min_sample_size} URLs",
        )
    if any("ozon" not in url.lower() for url in clean_urls):
        raise MarketEvidencePersistenceError(
            "PUBLIC_REVIEW_URL_NOT_OZON",
            "review_rating_urls must point to Ozon product pages",
        )

    return {
        "review_rating_source": PUBLIC_REVIEW_SOURCE,
        "review_rating_sample_size": sample_size,
        "review_rating_scraped_at": scraped_at.strip(),
        "review_rating_urls": clean_urls,
    }


def normalize_ozon_market_evidence(market_evidence: dict[str, Any]) -> dict[str, Any]:
    """Validate and canonicalize one complete Ozon Seller market evidence record."""
    if not isinstance(market_evidence, dict):
        raise MarketEvidencePersistenceError(
            "INVALID_MARKET_EVIDENCE",
            "market_evidence must be an object",
        )

    missing = [field for field in MARKET_FIELDS if field not in market_evidence]
    if missing:
        raise MarketEvidencePersistenceError(
            "INVALID_MARKET_EVIDENCE",
            f"market_evidence is missing required fields: {', '.join(missing)}",
        )

    keyword = market_evidence["keyword"]
    data_source = market_evidence["data_source"]
    if not isinstance(keyword, str) or not keyword.strip():
        raise MarketEvidencePersistenceError(
            "INVALID_MARKET_EVIDENCE",
            "keyword must be a non-empty string",
        )
    if not isinstance(data_source, str) or not data_source.strip():
        raise MarketEvidencePersistenceError(
            "INVALID_MARKET_EVIDENCE",
            "data_source must be a non-empty string",
        )
    if "ozon" not in data_source.lower():
        raise MarketEvidencePersistenceError(
            "NON_OZON_MARKET_SOURCE",
            "data_source must identify verified Ozon Seller evidence",
        )
    if not _is_verified_seller_source(data_source):
        raise MarketEvidencePersistenceError(
            "NON_SELLER_MARKET_SOURCE",
            "data_source must identify verified Ozon Seller evidence",
        )

    normalized = {
        "keyword": keyword.strip(),
        "search_count": _positive_integer(market_evidence["search_count"], "search_count"),
        "seller_count": _positive_integer(market_evidence["seller_count"], "seller_count"),
        "conversion_rate": _positive_number(market_evidence["conversion_rate"], "conversion_rate"),
        "market_avg_price": _positive_number(market_evidence["market_avg_price"], "market_avg_price"),
        "data_source": data_source.strip(),
    }
    for field in OPTIONAL_MARKET_FIELDS:
        if field in market_evidence and market_evidence[field] not in (None, ""):
            normalized[field] = _positive_number(market_evidence[field], field)
    normalized.update(_validate_public_review_metadata(market_evidence))
    return normalized


def _load_pipeline_result(product: CollectedProduct) -> dict[str, Any]:
    try:
        pipeline = json.loads(product.pipeline_result or "{}")
    except (TypeError, json.JSONDecodeError) as exc:
        raise MarketEvidencePersistenceError(
            "INVALID_PIPELINE_RESULT",
            "Existing pipeline_result is not valid JSON",
            status_code=409,
        ) from exc
    if not isinstance(pipeline, dict):
        raise MarketEvidencePersistenceError(
            "INVALID_PIPELINE_RESULT",
            "Existing pipeline_result must be a JSON object",
            status_code=409,
        )
    steps = pipeline.setdefault("steps", [])
    if not isinstance(steps, list):
        raise MarketEvidencePersistenceError(
            "INVALID_PIPELINE_RESULT",
            "Existing pipeline_result.steps must be a JSON array",
            status_code=409,
        )
    return pipeline


def _market_step(pipeline: dict[str, Any]) -> dict[str, Any] | None:
    for step in pipeline["steps"]:
        if isinstance(step, dict) and step.get("step") == 3:
            return step
    return None


def _evidence_sha256(market_evidence: dict[str, Any]) -> str:
    encoded = json.dumps(
        market_evidence,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


async def persist_ozon_market_evidence(
    db: AsyncSession,
    product: CollectedProduct,
    market_evidence: dict[str, Any],
    source_ref: str,
    triggered_by: str = "manual",
) -> dict[str, Any]:
    """Persist verified Ozon Seller evidence and append one audit row when state changes."""
    if not isinstance(source_ref, str) or not source_ref.strip():
        raise MarketEvidencePersistenceError(
            "SOURCE_REF_REQUIRED",
            "source_ref is required for audited persistence",
        )

    normalized = normalize_ozon_market_evidence(market_evidence)
    pipeline = _load_pipeline_result(product)
    target = _market_step(pipeline)
    existing_data = target.get("data") if target else {}
    if existing_data is None:
        existing_data = {}
    if not isinstance(existing_data, dict):
        raise MarketEvidencePersistenceError(
            "INVALID_PIPELINE_RESULT",
            "Existing Ozon market evidence step data must be a JSON object",
            status_code=409,
        )
    before_data = dict(existing_data)

    after_data = {**before_data, **normalized, "avg_price_rub": normalized["market_avg_price"]}
    if target and before_data == after_data:
        return {
            "success": True,
            "product_id": product.id,
            "updated": False,
            "idempotent_replay": True,
            "market_evidence": normalized,
            "evidence_sha256": _evidence_sha256(normalized),
        }

    original_pipeline_result = product.pipeline_result
    if target is None:
        target = {"step": 3, "name": "Ozon market evidence", "pass": True, "data": after_data}
        pipeline["steps"].append(target)
    else:
        target["name"] = "Ozon market evidence"
        target["pass"] = True
        target["data"] = after_data
    product.pipeline_result = json.dumps(pipeline, ensure_ascii=False)

    evidence_sha256 = _evidence_sha256(normalized)
    audit = AuditLog.create_entry(
        action="persist_ozon_market_evidence",
        module="listing_preflight",
        target_id=str(product.id),
        target_name=product.name,
        details={
            "source_ref": source_ref.strip(),
            "evidence_sha256": evidence_sha256,
        },
        before_state={"market_evidence": before_data},
        after_state={"market_evidence": normalized},
        triggered_by=triggered_by,
    )
    db.add(audit)
    try:
        await db.commit()
    except Exception as exc:
        product.pipeline_result = original_pipeline_result
        await db.rollback()
        raise MarketEvidencePersistenceError(
            "DB_WRITE_FAILED",
            "Failed to persist Ozon Seller market evidence",
            status_code=500,
        ) from exc

    return {
        "success": True,
        "product_id": product.id,
        "updated": True,
        "idempotent_replay": False,
        "market_evidence": normalized,
        "evidence_sha256": evidence_sha256,
    }
