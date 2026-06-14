# -*- coding: utf-8 -*-
"""Persist audited public Ozon review/rating supplements for one collected product."""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import select

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import settings  # noqa: E402
from app.database import async_session  # noqa: E402
from app.models.collected_product import CollectedProduct  # noqa: E402
from app.services.market_evidence_persistence import persist_ozon_market_evidence  # noqa: E402
from app.services.public_ozon_review_evidence import (  # noqa: E402
    build_public_review_supplement,
    merge_public_review_supplement,
)


def _load_pipeline(product: CollectedProduct) -> dict[str, Any]:
    try:
        pipeline = json.loads(product.pipeline_result or "{}")
    except json.JSONDecodeError as exc:
        raise ValueError("product pipeline_result is not valid JSON") from exc
    if not isinstance(pipeline, dict):
        raise ValueError("product pipeline_result must be a JSON object")
    return pipeline


def _existing_market_evidence(product: CollectedProduct) -> dict[str, Any]:
    pipeline = _load_pipeline(product)
    for step in pipeline.get("steps") or []:
        if isinstance(step, dict) and step.get("step") == 3 and isinstance(step.get("data"), dict):
            return dict(step["data"])
    raise ValueError("product has no step 3 Ozon Seller market evidence")


def build_market_evidence_from_payload(
    product: CollectedProduct,
    payload: dict[str, Any],
    *,
    min_sample_size: int,
) -> dict[str, Any]:
    """Merge public review/rating sample payload into existing Seller market evidence."""
    supplement = build_public_review_supplement(
        payload.get("samples"),
        scraped_at=str(payload.get("scraped_at") or ""),
        min_sample_size=min_sample_size,
    )
    return merge_public_review_supplement(_existing_market_evidence(product), supplement)


async def persist_from_payload_file(
    *,
    product_id: int,
    payload_path: Path,
    min_sample_size: int,
    dry_run: bool,
) -> dict[str, Any]:
    payload = json.loads(payload_path.read_text(encoding="utf-8"))
    async with async_session() as session:
        product = await session.scalar(select(CollectedProduct).where(CollectedProduct.id == product_id))
        if product is None:
            raise ValueError(f"product {product_id} not found")

        market_evidence = build_market_evidence_from_payload(
            product,
            payload,
            min_sample_size=min_sample_size,
        )
        if dry_run:
            return {
                "success": True,
                "dry_run": True,
                "product_id": product_id,
                "market_evidence": market_evidence,
            }
        result = await persist_ozon_market_evidence(
            db=session,
            product=product,
            market_evidence=market_evidence,
            source_ref=str(payload_path),
            triggered_by="public_ozon_review_import",
        )
        result["dry_run"] = False
        return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Persist public Ozon review/rating supplement evidence.")
    parser.add_argument("--product-id", type=int, required=True)
    parser.add_argument("--input", type=Path, required=True, help="JSON with scraped_at and samples[]")
    parser.add_argument(
        "--min-sample-size",
        type=int,
        default=settings.ozon_review_risk_public_min_sample_size,
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    result = asyncio.run(
        persist_from_payload_file(
            product_id=args.product_id,
            payload_path=args.input,
            min_sample_size=args.min_sample_size,
            dry_run=args.dry_run,
        )
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
