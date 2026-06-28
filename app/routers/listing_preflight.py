# -*- coding: utf-8 -*-
"""Listing preflight API for the semi-automatic selection workflow."""
from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.collected_product import CollectedProduct
from app.services.listing_preflight import build_preflight_attempt_package, build_listing_payload_async
from app.services.guarded_real_test_noop_plan import build_guarded_real_test_noop_plan
from app.services.real_execution_readiness import build_real_execution_readiness_contract
from app.services.guarded_real_test_operator_package import build_guarded_real_test_operator_package
from app.services.content_enrichment import enrich_product_content, build_final_attributes
from app.services.ozon_attribute_autofill import autofill_ozon_attributes
from app.services.ozon_category_metadata import OzonCategoryMetadataCache, DEFAULT_CACHE_DIR
from app.services.ozon_ru_content import generate_ru_content_from_facts
from app.services.verified_content_generator import generate_verified_content
from app.services.ozon_image_compliance import build_image_prompt_plan
from app.services.pre_listing_optimization import (
    PreListingOptimizationError,
    build_pre_listing_optimization_package,
)
from app.services.operator_candidate_queue_reader import (
    CandidateQueueReadError,
    read_latest_candidate_queue,
)
from app.services.product_queue_view_model import build_product_queue_view_model_v1
from app.services.listing_operator_dry_run_job import build_listing_dry_run_job
from app.services.listing_real_test_authorization_gate import build_real_test_authorization_gate_v1
from app.services.real_test_operator_acceptance_export import build_real_test_operator_acceptance_export_v1
from app.services.candidate_queue_repair_planner import read_latest_candidate_repair_plan
from app.services.low_review_moat_replacement_planner import read_latest_low_review_moat_replacement_plan
from app.services.low_review_moat_refill_package import build_low_review_moat_refill_package
from app.services.operator_acceptance import write_operator_acceptance_artifacts
from app.services.guarded_ozon_submit import (
    GuardedSubmitError,
    guarded_submit_preflight,
    load_guarded_submit_status,
)
from app.services.ozon_write_authorization_guard import (
    OzonWriteAuthorizationError,
    assert_ozon_write_authorized,
    build_product_38_authorization_gate,
)
from app.services.market_evidence_persistence import (
    MarketEvidencePersistenceError,
    persist_ozon_market_evidence,
)
from app.services.public_ozon_review_evidence import (
    PublicReviewEvidenceError,
    build_public_review_supplement,
)
from app.services.category_auto_match import (
    auto_match_category,
    get_category_match_summary,
)
from tools.persist_public_ozon_review_evidence import build_market_evidence_from_payload
from tools.build_ozon_category_family_mapping_approvals_from_workbook import build_approvals_from_workbook
from tools.run_operator_acceptance import DEFAULT_JSON_INPUTS, load_acceptance_products
from tools.execute_product_38_min_stock_v2 import (
    LOCAL_PRODUCT_ID as PRODUCT_38_LOCAL_ID,
    OFFER_ID as PRODUCT_38_OFFER_ID,
    TARGET_STOCK as PRODUCT_38_TARGET_STOCK,
    execute_product_38_min_stock_v2,
)

router = APIRouter(prefix="/api/listing-preflight", tags=["listing-preflight"])

BASE_DIR = Path(__file__).resolve().parents[2]
PREFLIGHT_DIR = BASE_DIR / "data" / "listing_preflight"
OPERATOR_ACCEPTANCE_DIR = BASE_DIR / "data" / "operator_acceptance"
OZON_METADATA_DIR = BASE_DIR / "data" / "ozon_metadata"
RUN_ID_RE = re.compile(r"^LP-\d+-\d{14}$")


class ConfirmPreflightRequest(BaseModel):
    mode: str = Field("dry_run", pattern="^(dry_run|real)$")


class AutofillAttributesRequest(BaseModel):
    type_id: int | None = Field(None, description="Ozon product type ID. Uses existing _type_id if not provided.")


class GenerateRuContentRequest(BaseModel):
    overwrite: bool = Field(False, description="Overwrite existing title/description/tags if True.")


class PersistMarketEvidenceRequest(BaseModel):
    market_evidence: dict = Field(..., description="Complete verified Ozon Seller market evidence.")
    source_ref: str = Field(..., min_length=1, max_length=1000, description="Source artifact or export reference.")


class PublicReviewEvidenceRequest(BaseModel):
    scraped_at: str = Field(..., min_length=1, max_length=80)
    samples: list[dict] = Field(..., min_length=1)


class GuardedSubmitRequest(BaseModel):
    mode: str = Field("dry_run", pattern="^(dry_run|real)$")
    confirmation: str = Field("", max_length=120)


class AutoMatchCategoryRequest(BaseModel):
    validate_with_ai: bool = Field(True, description="Enable AI validation for category matching.")
    save_result: bool = Field(True, description="Save matched category to product.")


class Product38StockPublishRequest(BaseModel):
    product_id: int = Field(PRODUCT_38_LOCAL_ID, description="Must be Product 38.")
    offer_id: str = Field(PRODUCT_38_OFFER_ID, description="Must be PLATFORM-38.")
    warehouse_id: int = Field(..., gt=0, description="Existing Ozon warehouse ID.")


class GuardedRealTestNoopPlanRequest(BaseModel):
    requested_action: str = Field(
        "FULL_REAL_TEST",
        pattern="^(CREATE_CARD|PUBLISH_CARD|MAKE_SELLABLE|UPDATE_STOCK|UPDATE_PRICE|IMPORT_IMAGES|FULL_REAL_TEST)$",
        description="Action to plan. Defaults to FULL_REAL_TEST.",
    )


class GuardedRealTestOperatorPackageRequest(BaseModel):
    requested_action: str = Field(
        "FULL_REAL_TEST",
        pattern="^(CREATE_CARD|PUBLISH_CARD|MAKE_SELLABLE|UPDATE_STOCK|UPDATE_PRICE|IMPORT_IMAGES|FULL_REAL_TEST)$",
        description="Action to evaluate. Defaults to FULL_REAL_TEST.",
    )


@router.post("/auto-match-category/{product_id}")
async def api_auto_match_category(
    product_id: int,
    req: AutoMatchCategoryRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """自动匹配商品到Ozon类目（带AI验证）

    流程：
    1. 从商品名称/描述提取关键词
    2. 基于规则匹配候选类目
    3. 检查易混淆类目（宠物玩具 vs 儿童玩具）
    4. AI验证匹配结果是否正确
    5. 返回最佳匹配 + 置信度

    Args:
        product_id: CollectedProduct ID
        validate_with_ai: 是否启用AI验证
        save_result: 是否保存结果到商品

    Returns:
        success: 是否匹配成功
        match: 匹配结果详情
        summary: 中文摘要
    """
    product = await db.get(CollectedProduct, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Collected product not found")

    result = await auto_match_category(
        product=product,
        validate_with_ai=req.validate_with_ai,
        save_to_product=req.save_result,
        db_session=db if req.save_result else None,
    )

    response = {
        "success": result.success,
        "error": result.error if not result.success else None,
        "summary": get_category_match_summary(result),
    }

    if result.success and result.best_match:
        best = result.best_match
        response["match"] = {
            "category_id": best.category_id,
            "category_name": best.category_name,
            "type_id": best.type_id,
            "type_name": best.type_name,
            "category_path": best.category_path,
            "confidence": best.confidence,
            "match_reasons": best.match_reasons,
            "warnings": best.warning_flags,
            "ai_validation": result.ai_validation,
        }
        response["all_candidates"] = [
            {
                "category_id": c.category_id,
                "type_id": c.type_id,
                "type_name": c.type_name,
                "confidence": c.confidence,
            }
            for c in result.all_candidates
        ]

    return response


@router.post("/image-compliance/{product_id}")
async def check_image_compliance(product_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    """Check image compliance for a collected product.

    This endpoint is deterministic and local:
    - No LLM calls, no external API calls, no image generation.
    - Checks product.main_image or images fallback availability.
    - Builds a safe image prompt plan with professional style constraints.
    - Detects CJK characters, white background, promo/badge, and contact terms.

    Returns:
        success: True with plan and report if clean.
        422: If blockers exist, returns report without DB writes.
    """
    product = await db.get(CollectedProduct, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Collected product not found")

    plan, report = build_image_prompt_plan(product)

    if report["blockers"]:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Image compliance check blocked due to issues",
                "blockers": report["blockers"],
                "warnings": report["warnings"],
                "has_main_image": report["has_main_image"],
                "image_count": report["image_count"],
            },
        )

    return {
        "success": True,
        "product_id": product_id,
        "plan": plan,
        "report": {
            "blockers": report["blockers"],
            "warnings": report["warnings"],
            "has_main_image": report["has_main_image"],
            "image_count": report["image_count"],
        },
    }


def _package_dir(run_id: str) -> Path:
    if not RUN_ID_RE.match(run_id):
        raise HTTPException(status_code=400, detail="Invalid preflight run id")
    return PREFLIGHT_DIR / run_id


def _get_metadata_cache() -> OzonCategoryMetadataCache:
    """Get the metadata cache instance."""
    return OzonCategoryMetadataCache(cache_dir=DEFAULT_CACHE_DIR)


def _load_ozon_attributes(product: CollectedProduct) -> dict:
    """Load ozon_attributes JSON from product."""
    raw = product.ozon_attributes
    if not raw:
        return {}
    try:
        return json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError:
        return {}


def _force_local_read_only_flags(data: dict) -> dict:
    data["read_only"] = True
    data["ozon_write_performed"] = False
    data["price_write_performed"] = False
    data["stock_write_performed"] = False
    data["warehouse_write_performed"] = False
    data["batch_write_performed"] = False
    safety_flags = data.setdefault("safety_flags", {})
    safety_flags["ozon_write_performed"] = False
    safety_flags["price_write_performed"] = False
    safety_flags["stock_write_performed"] = False
    safety_flags["warehouse_write_performed"] = False
    safety_flags["batch_write_performed"] = False
    return data


@router.post("/from-collected/{product_id}")
async def create_from_collected(product_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    """Build a local listing payload and quality report from one collected product.

    Enhanced with AI content generation:
    1. Generates professional Russian title via AI
    2. Generates rich Russian description via AI
    3. Fills ALL available attributes (required + optional)
    4. Creates SEO-optimized content
    """
    product = await db.get(CollectedProduct, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Collected product not found")

    try:
        # Build preflight attempt package (uses deterministic autofill and writes blockers when not ready)
        result = build_preflight_attempt_package(product, PREFLIGHT_DIR)

    except PreListingOptimizationError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
    except Exception as exc:
        import logging
        logging.exception(f"Preflight error for product {product_id}")
        raise HTTPException(
            status_code=500,
            detail={"code": "INTERNAL_ERROR", "message": str(exc)},
        ) from exc
    return result.to_response()


@router.post("/from-collected/{product_id}/guarded-real-test-noop-plan")
async def get_guarded_real_test_noop_plan(
    product_id: int,
    req: GuardedRealTestNoopPlanRequest | None = None,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Build a guarded real-test no-op execution plan for a collected product.

    This endpoint is read-only:
    - No Ozon API calls
    - No DB writes
    - No stock/price/warehouse/product card updates
    - No secrets/profile reads

    Returns a plan answering: "If a real-test action were requested, what would the system do?"

    For existing products (like Product 38), the answer is NO_OP or BLOCKED.
    For new products, the answer is READY_FOR_FUTURE_GUARDED_EXECUTION (but never authorizes real writes).

    Args:
        product_id: CollectedProduct ID.
        requested_action: Action to plan. Defaults to FULL_REAL_TEST.

    Returns:
        Guarded no-op plan with decision, blockers, reasons, and safety flags.
    """
    product = await db.get(CollectedProduct, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Collected product not found")

    try:
        # Build preflight attempt package (read-only, generates local artifacts)
        result = build_preflight_attempt_package(product, PREFLIGHT_DIR)
        report = result.report
    except PreListingOptimizationError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
    except Exception as exc:
        import logging
        logging.exception(f"Preflight error for product {product_id}")
        raise HTTPException(
            status_code=500,
            detail={"code": "INTERNAL_ERROR", "message": str(exc)},
        ) from exc

    # Extract contracts from preflight report
    preflight_snapshot = {
        "product_id": product_id,
        "score": report.get("score", 0),
        "quality_level": report.get("quality_level", "LOW"),
        "blockers": report.get("blockers", []),
    }

    listing_release_policy = report.get("listing_release_policy")
    product_real_state_noop = report.get("product_real_state_noop")
    authorization_gate = report.get("authorization_gate")

    # B4: Extract warehouse_stock_readiness from authorization_gate if present
    warehouse_stock_readiness = None
    if authorization_gate and "warehouse_stock_readiness" in authorization_gate:
        warehouse_stock_readiness = authorization_gate.get("warehouse_stock_readiness")

    # Determine requested action
    requested_action = (req.requested_action if req else None) or "FULL_REAL_TEST"

    # Build guarded no-op plan
    plan = build_guarded_real_test_noop_plan(
        preflight_snapshot=preflight_snapshot,
        listing_release_policy_contract=listing_release_policy,
        product_real_state_noop_contract=product_real_state_noop,
        authorization_gate_snapshot=authorization_gate,
        requested_action=requested_action,
    )

    # B16: Build real execution readiness contract
    real_execution_readiness = build_real_execution_readiness_contract(
        requested_action=requested_action,
        preflight_snapshot=preflight_snapshot,
        listing_release_policy_contract=listing_release_policy,
        product_real_state_noop_contract=product_real_state_noop,
        guarded_noop_plan=plan,
        authorization_gate_snapshot=authorization_gate,
        warehouse_stock_readiness_contract=warehouse_stock_readiness,
    )

    # Add real execution readiness to response
    plan["real_execution_readiness"] = real_execution_readiness

    return plan


@router.post("/from-collected/{product_id}/guarded-real-test-operator-package")
async def get_guarded_real_test_operator_package(
    product_id: int,
    req: GuardedRealTestOperatorPackageRequest | None = None,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Build a guarded real-test operator package for a collected product.

    This endpoint is read-only:
    - No Ozon API calls
    - No DB writes (except standard local preflight artifact generation)
    - No stock/price/warehouse/product card updates
    - No secrets/profile reads

    Returns a top-level operator package aggregating all preflight contracts
    into a single decision for the operator/control layer.

    This package NEVER authorizes real execution - it only reports status.

    Args:
        product_id: CollectedProduct ID.
        requested_action: Action to evaluate. Defaults to FULL_REAL_TEST.

    Returns:
        Guarded operator package with final decision, blockers, operator view, and safety flags.
    """
    product = await db.get(CollectedProduct, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Collected product not found")

    try:
        # Build preflight attempt package (read-only, generates local artifacts)
        result = build_preflight_attempt_package(product, PREFLIGHT_DIR)
        report = result.report
    except PreListingOptimizationError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
    except Exception as exc:
        import logging
        logging.exception(f"Preflight error for product {product_id}")
        raise HTTPException(
            status_code=500,
            detail={"code": "INTERNAL_ERROR", "message": str(exc)},
        ) from exc

    # Extract product snapshot
    product_snapshot = {
        "product_id": product_id,
        "offer_id": getattr(product, "offer_id", None),
        "ozon_product_id": getattr(product, "ozon_product_id", None),
        "sku": getattr(product, "sku", None),
    }

    # Extract contracts from preflight report
    preflight_snapshot = {
        "product_id": product_id,
        "score": report.get("score", 0),
        "quality_level": report.get("quality_level", "LOW"),
        "blockers": report.get("blockers", []),
    }

    listing_release_policy = report.get("listing_release_policy")
    product_real_state_noop = report.get("product_real_state_noop")
    authorization_gate = report.get("authorization_gate")

    # Determine requested action
    requested_action = (req.requested_action if req else None) or "FULL_REAL_TEST"

    # Build guarded no-op plan
    guarded_noop_plan = build_guarded_real_test_noop_plan(
        preflight_snapshot=preflight_snapshot,
        listing_release_policy_contract=listing_release_policy,
        product_real_state_noop_contract=product_real_state_noop,
        authorization_gate_snapshot=authorization_gate,
        requested_action=requested_action,
    )

    # Build real execution readiness contract
    warehouse_stock_readiness = None
    if authorization_gate and "warehouse_stock_readiness" in authorization_gate:
        warehouse_stock_readiness = authorization_gate.get("warehouse_stock_readiness")

    real_execution_readiness = build_real_execution_readiness_contract(
        requested_action=requested_action,
        preflight_snapshot=preflight_snapshot,
        listing_release_policy_contract=listing_release_policy,
        product_real_state_noop_contract=product_real_state_noop,
        guarded_noop_plan=guarded_noop_plan,
        authorization_gate_snapshot=authorization_gate,
        warehouse_stock_readiness_contract=warehouse_stock_readiness,
    )

    # Build operator package
    operator_package = build_guarded_real_test_operator_package(
        product_snapshot=product_snapshot,
        preflight_snapshot=preflight_snapshot,
        listing_release_policy_contract=listing_release_policy,
        product_real_state_noop_contract=product_real_state_noop,
        authorization_gate_snapshot=authorization_gate,
        guarded_noop_plan=guarded_noop_plan,
        real_execution_readiness_contract=real_execution_readiness,
    )

    return {
        "product_id": product_id,
        "requested_action": requested_action,
        "guarded_real_test_operator_package": operator_package,
        "source": {
            "preflight_run_id": result.run_id,
            "artifact_path": str(PREFLIGHT_DIR / result.run_id),
        },
        "safety": {
            "read_only": True,
            "ozon_api_allowed": False,
            "real_write_allowed": False,
            "execution_allowed": False,
        },
    }


@router.post("/optimize/{product_id}")
async def optimize_pre_listing(product_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    """Build the professional operator package required before preflight.

    This endpoint is local and deterministic: it reads collected facts and
    pipeline evidence, then reports whether the product is professionally ready
    for listing preflight. It performs no Ozon write and generates no images.
    """
    product = await db.get(CollectedProduct, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Collected product not found")

    package = build_pre_listing_optimization_package(product)
    return {
        "success": True,
        "product_id": product_id,
        "operational_package": package,
    }


@router.post("/persist-market-evidence/{product_id}")
async def persist_market_evidence(
    product_id: int,
    req: PersistMarketEvidenceRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Persist verified Ozon Seller market evidence without publishing or stock mutation."""
    product = await db.get(CollectedProduct, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Collected product not found")

    try:
        return await persist_ozon_market_evidence(
            db=db,
            product=product,
            market_evidence=req.market_evidence,
            source_ref=req.source_ref,
        )
    except MarketEvidencePersistenceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.get("/candidate-queue/latest")
async def get_latest_candidate_queue() -> dict:
    """Read the latest operator candidate queue artifact without any Ozon write."""
    try:
        return read_latest_candidate_queue(OPERATOR_ACCEPTANCE_DIR)
    except CandidateQueueReadError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.get("/candidate-queue/view-model/latest")
async def get_product_queue_view_model_preview() -> dict:
    """Return a stable read-only product queue view model preview.

    The manual operator page needs a human-readable Product 38 anchor even
    when the persisted queue adapter is not wired. This remains a static,
    read-only preview and does not read artifacts, write local state, or call
    Ozon.
    """
    return build_product_queue_view_model_v1(
        candidate_items=[
            {
                "product_id": 38,
                "offer_id": "PLATFORM-38",
                "ozon_product_id": "5178756010",
                "sku": "4805980873",
                "display_title": "Product 38 / PLATFORM-38",
                "stage": "READY_FOR_STOCK_ONLY",
                "status": "READY_FOR_STOCK_ONLY",
                "collector_quality_score": 100,
                "preflight_status": "ready_for_stock_only",
                "ozon_card_status": "created",
                "image_status": "imported",
                "price_status": "ready",
                "attribute_status": "ready",
                "authorization_status": "record_only_reviewed",
                "blocker_count": 1,
                "blockers": ["warehouse_id required before real stock publish"],
                "next_action": "enter_warehouse_id_then_publish_stock",
                "warehouse_configured": False,
                "warehouse_id": None,
                "real_stock_publish_allowed": True,
                "readiness_note": "Product 38 已到 READY_FOR_STOCK_ONLY；仓库已建好时，填写 warehouse_id 后只补 stock=1，不批量、不改价、不重建商品卡、不重新导图。",
            }
        ]
    )


@router.post("/product-38/execute-stock-publish")
async def execute_product_38_stock_publish(req: Product38StockPublishRequest) -> dict:
    """Execute the single Product 38 stock publish action.

    P3.1: This endpoint is now protected by the unified write authorization guard.
    Product 38 is currently BLOCKED and will reject all real stock writes.
    """
    if req.product_id != PRODUCT_38_LOCAL_ID:
        raise HTTPException(status_code=403, detail="Only product_id=38 is allowed")
    if req.offer_id != PRODUCT_38_OFFER_ID:
        raise HTTPException(status_code=403, detail="Only offer_id=PLATFORM-38 is allowed")

    # P3.1: Check authorization gate before any real Ozon write
    authorization_gate = build_product_38_authorization_gate()
    try:
        assert_ozon_write_authorized(
            action="stock_publish",
            product_id=PRODUCT_38_LOCAL_ID,
            authorization_gate=authorization_gate,
            warehouse_ready=False,  # Product 38 warehouse not ready
            stock_ready=False,  # Product 38 stock not ready
            operator_authorization=False,  # No explicit authorization
            stock_write_authorization=False,
            context={"offer_id": PRODUCT_38_OFFER_ID, "warehouse_id": req.warehouse_id},
        )
    except OzonWriteAuthorizationError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "code": exc.code,
                "message": exc.message,
                "blockers": exc.blockers,
                "authorization_gate": authorization_gate,
                "ozon_api_called": False,
                "stock_write_performed": False,
                "warehouse_write_performed": False,
            },
        ) from exc

    # Authorization passed - this should NOT happen for Product 38 in BLOCKED state
    # If this code is reached, something is wrong with authorization_gate logic
    try:
        result = await execute_product_38_min_stock_v2(
            warehouse_id=req.warehouse_id,
            execute=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail={
                "message": "Product 38 真实库存上线失败",
                "error": str(exc),
            },
        ) from exc

    return {
        "version": "product_38_real_stock_publish_result_v1",
        "product_id": PRODUCT_38_LOCAL_ID,
        "offer_id": PRODUCT_38_OFFER_ID,
        "execution_mode": "real_ozon_stock_publish",
        "status": "SUCCESS",
        "warehouse_id": req.warehouse_id,
        "stock": PRODUCT_38_TARGET_STOCK,
        "ozon_api_called": bool(result.get("ozon_write_performed")),
        "price_changed": False,
        "product_recreated": False,
        "images_reimported": False,
        "batch_performed": False,
        "message": "Product 38 已完成库存上线",
        "ozon_response": result.get("ozon_response"),
        "safety": result.get("safety", {}),
    }


def _build_real_test_operator_acceptance_export_preview_job() -> dict:
    snapshot = {
        "product_id": "PREVIEW-REAL-TEST",
        "offer_id": "PREVIEW-REAL-TEST",
        "title": "Operator acceptance preview item",
        "description": "Local record-only preview for operator acceptance review.",
        "category_id": "preview-category",
        "type_id": "preview-type",
        "attributes": {"preview": "record_only"},
        "price": 100,
        "weight_g": 100,
        "dimensions": {"length": 10, "width": 10, "height": 10},
        "image_readiness": {
            "status": "ready",
            "primary_image": {"url": "https://example.test/preview-main.jpg", "role": "main"},
            "candidates": [{"url": "https://example.test/preview-main.jpg", "role": "main"}],
        },
    }
    job = build_listing_dry_run_job(snapshot)
    job["real_test_authorization_gate"] = build_real_test_authorization_gate_v1(
        job["real_test_request_package"],
        job["listing_payload_preview_v1"],
        job["image_real_test_readiness"],
        operator_authorization=True,
    )
    job["operator_review_package"]["authorization_review"]["gate_status"] = "READY_FOR_MANUAL_REVIEW_ONLY"
    job["operator_review_package"]["authorization_review"]["authorization_status"] = "AUTHORIZATION_RECORDED_ONLY"
    return job


@router.get("/real-test/operator-acceptance/export-preview")
async def get_real_test_operator_acceptance_export_preview() -> dict:
    """Return a local record-only operator acceptance export preview.

    The preview is assembled in memory only. It does not read persisted
    artifacts, write files, write DB state, or call Ozon/provider services.
    """
    return build_real_test_operator_acceptance_export_v1(
        _build_real_test_operator_acceptance_export_preview_job()
    )


@router.get("/candidate-queue/repair-plan/latest")
async def get_latest_candidate_repair_plan() -> dict:
    """Read the latest candidate queue and build a local read-only repair plan."""
    try:
        return read_latest_candidate_repair_plan(OPERATOR_ACCEPTANCE_DIR)
    except CandidateQueueReadError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.get("/candidate-queue/low-review-replacement-plan/latest")
async def get_latest_low_review_moat_replacement_plan() -> dict:
    """Build a local plan that replaces high-review-moat candidates."""
    try:
        return read_latest_low_review_moat_replacement_plan(OPERATOR_ACCEPTANCE_DIR)
    except CandidateQueueReadError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.get("/candidate-queue/low-review-refill-package/latest")
async def get_latest_low_review_moat_refill_package() -> dict:
    """Build an executable local refill package from the latest low-review replacement plan."""
    try:
        replacement_plan = read_latest_low_review_moat_replacement_plan(OPERATOR_ACCEPTANCE_DIR)
        return build_low_review_moat_refill_package(
            replacement_plan,
            OPERATOR_ACCEPTANCE_DIR / "LOW_REVIEW_MOAT_REFILL_PACKAGE_WORKBENCH",
        )
    except CandidateQueueReadError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.get("/candidate-queue/low-review-collection-brief/latest")
async def get_latest_low_review_collection_brief() -> dict:
    """Read the local low-review collection brief without any Ozon write."""
    brief_path = (
        OPERATOR_ACCEPTANCE_DIR
        / "LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602"
        / "low_review_collection_brief.json"
    )
    if not brief_path.exists():
        raise HTTPException(
            status_code=404,
            detail={
                "code": "low_review_collection_brief_not_found",
                "message": f"Low-review collection brief not found: {brief_path}",
            },
        )

    try:
        data = json.loads(brief_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "low_review_collection_brief_invalid_json",
                "message": f"Invalid low-review collection brief JSON: {exc}",
            },
        ) from exc

    data.setdefault("success", True)
    data["read_only"] = True
    data["ozon_write_performed"] = False
    data["price_write_performed"] = False
    data["stock_write_performed"] = False
    data["warehouse_write_performed"] = False
    return data


@router.get("/category-family/operator-fill-brief/latest")
async def get_latest_category_family_operator_fill_brief() -> dict:
    """Read the local category-family operator fill brief without any Ozon write."""
    brief_path = OZON_METADATA_DIR / "category_family_operator_fill_brief_read_only.json"
    if not brief_path.exists():
        raise HTTPException(
            status_code=404,
            detail={
                "code": "category_family_operator_fill_brief_not_found",
                "message": f"Category-family operator fill brief not found: {brief_path}",
            },
        )

    try:
        data = json.loads(brief_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "category_family_operator_fill_brief_invalid_json",
                "message": f"Invalid category-family operator fill brief JSON: {exc}",
            },
        ) from exc

    data.setdefault("success", True)
    return _force_local_read_only_flags(data)


@router.get("/category-family/approval-workbook-validation/latest")
async def get_latest_category_family_approval_workbook_validation() -> dict:
    """Validate the filled category-family workbook in dry-run mode only."""
    workbook_path = OZON_METADATA_DIR / "category_family_approval_workbook_read_only.json"
    if not workbook_path.exists():
        raise HTTPException(
            status_code=404,
            detail={
                "code": "category_family_approval_workbook_not_found",
                "message": f"Category-family approval workbook not found: {workbook_path}",
            },
        )

    try:
        data = build_approvals_from_workbook(
            workbook_path=workbook_path,
            output_dir=OZON_METADATA_DIR / "category_family_approval_templates" / "from_workbook",
            cache_dir=OZON_METADATA_DIR,
            write=False,
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "category_family_approval_workbook_validation_failed",
                "message": f"Category-family approval workbook validation failed: {exc}",
            },
        ) from exc

    data.setdefault("success", True)
    return _force_local_read_only_flags(data)


async def persist_public_review_evidence_payload(
    *,
    product_id: int,
    payload: dict,
    db: AsyncSession,
    min_sample_size: int,
) -> dict:
    """Persist a validated public review/rating supplement through the formal evidence path."""
    product = await db.get(CollectedProduct, product_id)
    if not product:
        raise MarketEvidencePersistenceError(
            "PRODUCT_NOT_FOUND",
            "Collected product not found",
            status_code=404,
        )

    try:
        market_evidence = build_market_evidence_from_payload(
            product,
            payload,
            min_sample_size=min_sample_size,
        )
    except ValueError as exc:
        raise MarketEvidencePersistenceError(
            "PUBLIC_REVIEW_IMPORT_BLOCKED",
            str(exc),
            status_code=409,
        ) from exc

    return await persist_ozon_market_evidence(
        db=db,
        product=product,
        market_evidence=market_evidence,
        source_ref=f"api:public-review-evidence:product:{product_id}",
        triggered_by="public_ozon_review_import",
    )


@router.post("/public-review-evidence/validate")
async def validate_public_review_evidence(req: PublicReviewEvidenceRequest) -> dict:
    """Validate public Ozon review/rating samples without any persistence or Ozon write."""
    try:
        supplement = build_public_review_supplement(
            req.samples,
            scraped_at=req.scraped_at,
            min_sample_size=settings.ozon_review_risk_public_min_sample_size,
        )
    except PublicReviewEvidenceError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": exc.code, "message": exc.message},
        ) from exc

    return {
        "success": True,
        "read_only": True,
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "supplement": supplement,
    }


@router.post("/public-review-evidence/import/{product_id}")
async def import_public_review_evidence(
    product_id: int,
    req: PublicReviewEvidenceRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Import audited public Ozon review/rating samples into local DB evidence only."""
    payload = req.model_dump()
    try:
        result = await persist_public_review_evidence_payload(
            product_id=product_id,
            payload=payload,
            db=db,
            min_sample_size=settings.ozon_review_risk_public_min_sample_size,
        )
    except PublicReviewEvidenceError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
    except MarketEvidencePersistenceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc

    result.update(
        {
            "read_only": False,
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
            "acceptance_command": (
                "py tools\\run_operator_acceptance.py --output-dir "
                "data\\operator_acceptance\\PUBLIC_REVIEW_IMPORT_WORKBENCH_RECHECK_20260601"
            ),
        }
    )
    return result


@router.post("/public-review-evidence/recheck")
async def recheck_public_review_evidence_acceptance() -> dict:
    """Run DB-only operator acceptance after public review evidence import."""
    output_dir = OPERATOR_ACCEPTANCE_DIR / f"PUBLIC_REVIEW_IMPORT_WORKBENCH_RECHECK_{datetime.now(UTC):%Y%m%d%H%M%S}"
    products = load_acceptance_products(
        BASE_DIR / "data" / "ozon.db",
        DEFAULT_JSON_INPUTS,
        12,
        include_json_fallback=False,
    )
    report = write_operator_acceptance_artifacts(products[:12], output_dir)
    try:
        output_dir_text = str(output_dir.relative_to(BASE_DIR))
    except ValueError:
        output_dir_text = str(output_dir)
    return {
        "success": True,
        "read_only": True,
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "output_dir": output_dir_text,
        "pass": report["pass"],
        "sample_count": report["sample_count"],
        "global_blockers": report["global_blockers"],
        "ready_for_guarded_dry_run_count": report["ready_for_guarded_dry_run_count"],
        "highest_confidence_product_id": report["highest_confidence_product_id"],
        "evidence_override_applied_count": report["evidence_override_applied_count"],
        "include_json_fallback": False,
    }


@router.get("/{run_id}")
async def get_preflight(run_id: str) -> dict:
    """Read a previously generated preflight package."""
    package_dir = _package_dir(run_id)
    payload_path = package_dir / "payload.json"
    report_path = package_dir / "preflight_report.json"
    if not payload_path.exists() or not report_path.exists():
        raise HTTPException(status_code=404, detail="Preflight package not found")

    return {
        "success": True,
        "run_id": run_id,
        "package_dir": str(package_dir),
        "payload": json.loads(payload_path.read_text(encoding="utf-8")),
        "report": json.loads(report_path.read_text(encoding="utf-8")),
    }


@router.post("/{run_id}/confirm")
async def confirm_preflight(run_id: str, req: ConfirmPreflightRequest) -> dict:
    """Confirm a preflight package.

    `dry_run` records a local verification result only. `real` is intentionally
    blocked here because real publication needs an explicit guarded submit path
    and must not set stock automatically.
    """
    package_dir = _package_dir(run_id)
    report_path = package_dir / "preflight_report.json"
    payload_path = package_dir / "payload.json"
    if not payload_path.exists() or not report_path.exists():
        raise HTTPException(status_code=404, detail="Preflight package not found")

    report = json.loads(report_path.read_text(encoding="utf-8"))
    if req.mode == "real":
        raise HTTPException(
            status_code=409,
            detail=(
                "Real Ozon submit is blocked in this endpoint. "
                "Use a guarded submit flow after explicit confirmation."
            ),
        )

    dry_run = {
        "success": True,
        "mode": "dry_run",
        "run_id": run_id,
        "ready_for_high_quality_submit": bool(report.get("ready_for_high_quality_submit")),
        "score": report.get("score", 0),
        "quality_level": report.get("quality_level", "LOW"),
        "blockers": report.get("blockers", []),
        "message": "Dry-run payload validation recorded locally. No Ozon write was performed.",
    }
    dry_run_path = package_dir / "dry_run_result.json"
    dry_run_path.write_text(
        json.dumps(dry_run, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return dry_run


@router.post("/{run_id}/guarded-submit")
async def guarded_submit(run_id: str, req: GuardedSubmitRequest) -> dict:
    """Guarded Ozon card creation from a verified local preflight package.

    `dry_run` records a local submit check only.
    `real` requires confirmation `CREATE_CARD:{run_id}` and never writes stock.
    """
    try:
        return await guarded_submit_preflight(
            run_id=run_id,
            base_dir=PREFLIGHT_DIR,
            mode=req.mode,
            confirmation=req.confirmation,
        )
    except GuardedSubmitError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.get("/{run_id}/guarded-submit")
async def get_guarded_submit_status(run_id: str) -> dict:
    """Get the status of a guarded submit package.

    Returns package existence and parsed dry_run/real_result files if present.
    Never calls Ozon API.
    """
    try:
        return load_guarded_submit_status(run_id, PREFLIGHT_DIR)
    except GuardedSubmitError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.post("/autofill-attributes/{product_id}")
async def autofill_attributes(
    product_id: int,
    req: AutofillAttributesRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Autofill Ozon attributes for a collected product.

    Requires product.ozon_category_id to be set.
    Uses cached category metadata to fill attributes from product facts.
    Returns the autofilled attributes and a report of what was done.
    """
    product = await db.get(CollectedProduct, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Collected product not found")

    if not product.ozon_category_id:
        raise HTTPException(
            status_code=400,
            detail="Product must have ozon_category_id set before autofilling attributes.",
        )

    # Determine type_id
    existing_attrs = _load_ozon_attributes(product)
    type_id = req.type_id or existing_attrs.get("_type_id")
    if not type_id:
        raise HTTPException(
            status_code=400,
            detail="type_id is required. Provide it in request body or ensure product has _type_id in ozon_attributes.",
        )

    # Load metadata from cache
    cache = _get_metadata_cache()
    metadata = cache.load(product.ozon_category_id, type_id)
    if metadata is None:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Category metadata not cached for category_id={product.ozon_category_id}, type_id={type_id}. "
                "Call POST /api/ozon/category-metadata/cache/refresh first."
            ),
        )

    # Prepare product object for autofill (with parsed attributes)
    product_for_autofill = product
    product_for_autofill.ozon_attributes = existing_attrs

    # Run autofill
    result_attrs, report = autofill_ozon_attributes(product_for_autofill, metadata)

    # Write back to product
    product.ozon_attributes = json.dumps(result_attrs, ensure_ascii=False)
    await db.commit()

    return {
        "success": True,
        "product_id": product_id,
        "ozon_category_id": product.ozon_category_id,
        "type_id": type_id,
        "ozon_attributes": result_attrs,
        "report": {
            "filled_attribute_ids": report.filled_attribute_ids,
            "preserved_attribute_ids": report.preserved_attribute_ids,
            "unresolved_required_attribute_ids": report.unresolved_required_attribute_ids,
            "blockers": report.blockers,
            "warnings": report.warnings,
        },
    }


@router.post("/generate-ru-content/{product_id}")
async def generate_ru_content(
    product_id: int,
    req: GenerateRuContentRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Generate Russian title, description, and selling points from verified keywords.

    This endpoint generates content ONLY from keywords with verified search volume:
    - Keywords must come from Ozon Seller CDP/API with actual search_count.
    - NO keyword invention - all terms must have validated demand data.
    - Uses native Russian expressions (e.g., "неваляшка" instead of "непоседа").
    - Blocks generation if no verified keywords are available.

    Args:
        product_id: CollectedProduct ID.
        overwrite: If False, preserve existing title_ru_seo/rich_description/topic_tags.
                   If True, replace them with generated content.

    Returns:
        success, product_id, content, report.
        On blockers: returns 422 with report, does not write to DB.
    """
    product = await db.get(CollectedProduct, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Collected product not found")

    optimization_package = build_pre_listing_optimization_package(product)
    keyword_plan = optimization_package.get("keyword_plan") or {}

    # Generate content from VERIFIED keywords only
    content, report = generate_verified_content(product, keyword_plan=keyword_plan)

    # If blockers exist, return 422 without writing to DB
    if report["blockers"]:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Content generation blocked: no verified keywords with search volume",
                "blockers": report["blockers"],
                "warnings": report["warnings"],
                "verified_keywords_used": report.get("verified_keywords_used", []),
                "keyword_search_counts": report.get("keyword_search_counts", {}),
            },
        )

    # Apply overwrite logic
    updated_fields = []

    # Title: preserve if overwrite=false and existing is non-empty
    if req.overwrite or not product.title_ru_seo:
        if content.get("title"):
            product.title_ru_seo = content["title"]
            updated_fields.append("title_ru_seo")

    # Description: preserve if overwrite=false and existing is non-empty
    if req.overwrite or not product.rich_description:
        if content.get("description"):
            product.rich_description = content["description"]
            updated_fields.append("rich_description")

    # Selling points: preserve if overwrite=false and existing is non-empty
    existing_tags = _load_ozon_attributes(product) if product.topic_tags else {}
    existing_tags_list = json.loads(product.topic_tags) if product.topic_tags else []
    if req.overwrite or not existing_tags_list:
        if content.get("selling_points"):
            product.topic_tags = json.dumps(content["selling_points"], ensure_ascii=False)
            updated_fields.append("topic_tags")

    # Commit changes (idempotent)
    await db.commit()

    return {
        "success": True,
        "product_id": product_id,
        "content": content,
        "report": {
            "blockers": report["blockers"],
            "warnings": report["warnings"],
            "generated_fields": report["generated_fields"],
            "verified_keywords_used": report.get("verified_keywords_used", []),
            "keyword_search_counts": report.get("keyword_search_counts", {}),
            "updated_fields": updated_fields,
        },
    }


# ============================================================================
# C3: One-Click Guarded Listing Command Dry-Run Endpoint
# ============================================================================


@router.post("/one-click/dry-run/{product_id}")
async def one_click_guarded_listing_dry_run(
    product_id: int,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """One-click guarded listing command dry-run.

    This endpoint simulates the backend command entry point for "one-click listing"
    but remains a dry-run:
    - No Ozon API calls
    - No DB writes (except standard local preflight artifact generation)
    - No stock/price/warehouse/product card updates
    - No secrets/profile reads

    Returns a comprehensive dry-run result including:
    - Product identity
    - Preflight summary
    - C1 one_click_listing_action_plan
    - C2 one_click_guarded_executor_dry_run
    - Final decision with safety flags

    Args:
        product_id: CollectedProduct ID.

    Returns:
        Dry-run result with action plan, executor status, and safety flags.
        All execution_allowed flags are always False.
    """
    product = await db.get(CollectedProduct, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Collected product not found")

    try:
        # Build preflight attempt package (read-only, generates local artifacts)
        result = build_preflight_attempt_package(product, PREFLIGHT_DIR)
        report = result.report
    except PreListingOptimizationError as exc:
        # Return safe failure structure instead of raising
        return {
            "success": False,
            "error": {
                "code": exc.code,
                "message": exc.message,
            },
            "product_id": product_id,
            "dry_run": True,
            "execution_allowed": False,
            "ozon_api_allowed": False,
            "real_write_allowed": False,
            "one_click_listing_action_plan": None,
            "one_click_guarded_executor_dry_run": None,
            "safety": {
                "read_only": True,
                "no_ozon_api_call": True,
                "no_stock_write": True,
                "no_price_write": True,
                "no_image_import": True,
                "no_publish": True,
                "no_warehouse_write": True,
            },
        }
    except Exception as exc:
        import logging
        logging.exception(f"Preflight error for product {product_id}")
        # Return safe failure structure
        return {
            "success": False,
            "error": {
                "code": "INTERNAL_ERROR",
                "message": str(exc),
            },
            "product_id": product_id,
            "dry_run": True,
            "execution_allowed": False,
            "ozon_api_allowed": False,
            "real_write_allowed": False,
            "one_click_listing_action_plan": None,
            "one_click_guarded_executor_dry_run": None,
            "safety": {
                "read_only": True,
                "no_ozon_api_call": True,
                "no_stock_write": True,
                "no_price_write": True,
                "no_image_import": True,
                "no_publish": True,
                "no_warehouse_write": True,
            },
        }

    # Extract C1 and C2 from preflight report
    action_plan = report.get("one_click_listing_action_plan")
    executor_dry_run = report.get("one_click_guarded_executor_dry_run")

    # Build product identity
    product_identity = {
        "product_id": product_id,
        "offer_id": getattr(product, "offer_id", None) or f"PLATFORM-{product_id}",
        "ozon_product_id": getattr(product, "ozon_product_id", None),
        "sku": getattr(product, "sku", None),
    }

    # Build preflight summary
    preflight_summary = {
        "score": report.get("score", 0),
        "quality_level": report.get("quality_level", "LOW"),
        "blockers": report.get("blockers", []),
        "ready_for_high_quality_submit": report.get("ready_for_high_quality_submit", False),
    }

    # Build final decision
    final_decision = "DRY_RUN_COMPLETE"
    if executor_dry_run:
        final_decision = executor_dry_run.get("final_decision", {}).get("decision", "DRY_RUN_COMPLETE")

    # Build ready_actions summary (read-only, for information only)
    # This lists which actions are READY in the plan, but does NOT mean they will be executed.
    # All would_* flags are always False in dry-run mode.
    ready_actions = []
    if executor_dry_run:
        steps = executor_dry_run.get("steps", [])
        for step in steps:
            if step.get("executor_status") == "DRY_RUN_READY_NOT_EXECUTED":
                ready_actions.append(step.get("action"))

    return {
        "success": True,
        "version": "one_click_guarded_listing_dry_run_v1",
        "mode": "dry_run",
        "product_id": product_id,
        "product_identity": product_identity,
        "preflight_summary": preflight_summary,
        "one_click_listing_action_plan": action_plan,
        "one_click_guarded_executor_dry_run": executor_dry_run,
        "final_decision": final_decision,
        "execution_allowed": False,
        "ozon_api_allowed": False,
        "real_write_allowed": False,
        "would_publish": False,
        "would_update_price": False,
        "would_update_stock": False,
        "would_import_images": False,
        "ready_actions": ready_actions,
        "safety": {
            "read_only": True,
            "no_ozon_api_call": True,
            "no_stock_write": True,
            "no_price_write": True,
            "no_image_import": True,
            "no_publish": True,
            "no_warehouse_write": True,
        },
        "source": {
            "preflight_run_id": result.run_id,
            "artifact_path": str(PREFLIGHT_DIR / result.run_id),
        },
    }
