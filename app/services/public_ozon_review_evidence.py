"""Build auditable public Ozon review/rating supplements from verified samples."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

PUBLIC_REVIEW_SOURCE = "public_ozon_scrape"


@dataclass
class PublicReviewEvidenceError(Exception):
    """Structured validation error for public review/rating supplement input."""

    code: str
    message: str

    def __str__(self) -> str:
        return self.message


def _positive_float(value: Any, field: str, code: str) -> float:
    if isinstance(value, bool):
        raise PublicReviewEvidenceError(code, f"{field} must be a positive number")
    if isinstance(value, str):
        value = value.replace(",", ".").strip()
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise PublicReviewEvidenceError(code, f"{field} must be a positive number") from exc
    if not math.isfinite(number) or number <= 0:
        raise PublicReviewEvidenceError(code, f"{field} must be a positive number")
    return number


def _positive_int(value: Any, field: str, code: str) -> int:
    if isinstance(value, str):
        value = value.replace(" ", "").strip()
    number = _positive_float(value, field, code)
    if not number.is_integer():
        raise PublicReviewEvidenceError(code, f"{field} must be a positive integer")
    return int(number)


def _review_count(sample: dict[str, Any]) -> int:
    for field in ("review_count", "reviews", "reviews_count", "avg_review_count"):
        if sample.get(field) not in (None, ""):
            return _positive_int(sample[field], field, "PUBLIC_REVIEW_COUNT_INVALID")
    raise PublicReviewEvidenceError("PUBLIC_REVIEW_COUNT_INVALID", "review_count is required")


def _rating(sample: dict[str, Any]) -> float:
    for field in ("rating", "avg_rating"):
        if sample.get(field) not in (None, ""):
            rating = _positive_float(sample[field], field, "PUBLIC_REVIEW_RATING_INVALID")
            if rating > 5:
                raise PublicReviewEvidenceError("PUBLIC_REVIEW_RATING_INVALID", "rating must be between 0 and 5")
            return rating
    raise PublicReviewEvidenceError("PUBLIC_REVIEW_RATING_INVALID", "rating is required")


def _url(sample: dict[str, Any]) -> str:
    url = str(sample.get("url") or sample.get("product_url") or "").strip()
    if not url:
        raise PublicReviewEvidenceError("PUBLIC_REVIEW_URL_REQUIRED", "url is required")
    lower = url.lower()
    if "ozon." not in lower or "/product/" not in lower:
        raise PublicReviewEvidenceError("PUBLIC_REVIEW_URL_NOT_OZON", "url must point to an Ozon product page")
    return url


def build_public_review_supplement(
    samples: list[dict[str, Any]],
    *,
    scraped_at: str,
    min_sample_size: int,
) -> dict[str, Any]:
    """Validate samples and compute average review count/rating for persistence."""
    if not isinstance(samples, list):
        raise PublicReviewEvidenceError("PUBLIC_REVIEW_SAMPLES_INVALID", "samples must be a list")
    if not isinstance(scraped_at, str) or not scraped_at.strip():
        raise PublicReviewEvidenceError("PUBLIC_REVIEW_SCRAPED_AT_REQUIRED", "scraped_at is required")

    normalized: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for sample in samples:
        if not isinstance(sample, dict):
            raise PublicReviewEvidenceError("PUBLIC_REVIEW_SAMPLE_INVALID", "each sample must be an object")
        url = _url(sample)
        if url in seen_urls:
            continue
        seen_urls.add(url)
        normalized.append(
            {
                "url": url,
                "rating": _rating(sample),
                "review_count": _review_count(sample),
            }
        )

    if len(normalized) < min_sample_size:
        raise PublicReviewEvidenceError(
            "PUBLIC_REVIEW_SAMPLE_TOO_SMALL",
            f"public review/rating evidence must include at least {min_sample_size} unique products",
        )

    return {
        "avg_review_count": round(sum(item["review_count"] for item in normalized) / len(normalized)),
        "avg_rating": round(sum(item["rating"] for item in normalized) / len(normalized), 2),
        "review_rating_source": PUBLIC_REVIEW_SOURCE,
        "review_rating_sample_size": len(normalized),
        "review_rating_scraped_at": scraped_at.strip(),
        "review_rating_urls": [item["url"] for item in normalized],
    }


def merge_public_review_supplement(
    seller_market_evidence: dict[str, Any],
    public_review_supplement: dict[str, Any],
) -> dict[str, Any]:
    """Merge public review/rating fields into existing Seller market evidence."""
    review_aliases = {"avg_review_count", "avg_reviews", "review_count", "reviews_count", "avg_rating", "rating"}
    merged = {key: value for key, value in seller_market_evidence.items() if key not in review_aliases}
    merged.update(public_review_supplement)
    missing = [str(item) for item in merged.get("missing_fields") or []]
    if missing:
        merged["missing_fields"] = [item for item in missing if item not in review_aliases]
    return merged
