# -*- coding: utf-8 -*-
"""Detail image OCR queue preview and execution plan from image_asset_manifest_v1."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Version constants
DETAIL_IMAGE_OCR_QUEUE_PREVIEW_VERSION = "detail_image_ocr_queue_v1_preview"
LOCAL_OCR_EXECUTION_PLAN_VERSION = "local_ocr_execution_plan_v1"
LOCAL_OCR_RESULT_EVIDENCE_VERSION = "local_ocr_result_evidence_v1"
SOURCE_MANIFEST_VERSION = "image_asset_manifest_v1"

# Status constants for queue items
STATUS_QUEUED_FOR_OCR_PREVIEW = "QUEUED_FOR_OCR_PREVIEW"
STATUS_PLANNED_ONLY = "PLANNED_ONLY"
PLANNED_OPERATION_LOCAL_OCR = "LOCAL_OCR_TEXT_EXTRACTION"

# Status constants for OCR result evidence
STATUS_OCR_COMPLETED = "OCR_COMPLETED"
STATUS_OCR_FAILED = "OCR_FAILED"
STATUS_OCR_BLOCKED = "OCR_BLOCKED"

# Import from collection_image_evidence for status constants
from app.services.collection_image_evidence import (
    STATUS_VALID,
    STATUS_CORRUPTED_IMAGE,
    STATUS_MISSING_LOCAL_FILE,
    STATUS_DUPLICATE,
    STATUS_UNSUPPORTED_FORMAT,
    SOURCE_GROUP_DETAIL,
)


@dataclass(frozen=True)
class OCRQueuePreviewItem:
    """OCR queue preview item for a single detail image."""

    source_group: str
    source_order: int
    source_url: str
    local_path: str
    sha256: str
    width: int | None
    height: int | None
    status: str
    execution_allowed: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_group": self.source_group,
            "source_order": self.source_order,
            "source_url": self.source_url,
            "local_path": self.local_path,
            "sha256": self.sha256,
            "width": self.width,
            "height": self.height,
            "status": self.status,
            "execution_allowed": self.execution_allowed,
        }


@dataclass(frozen=True)
class ExcludedImageItem:
    """Excluded image item with reason."""

    source_group: str
    source_order: int
    source_url: str
    status: str
    exclusion_reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_group": self.source_group,
            "source_order": self.source_order,
            "source_url": self.source_url,
            "status": self.status,
            "exclusion_reason": self.exclusion_reason,
        }


def build_detail_image_ocr_queue_preview_from_manifest(
    manifest: dict[str, Any],
) -> dict[str, Any]:
    """
    Build OCR queue preview from image_asset_manifest_v1.

    Only detail_images with VALID status are queued.
    All other images are excluded and recorded with reasons.

    This is a preview only - no OCR execution is performed.
    """
    # Validate manifest version
    source_version = manifest.get("version", "")
    if source_version != SOURCE_MANIFEST_VERSION:
        return _error_result(
            product_id=manifest.get("product_id", 0),
            error=f"invalid manifest version: expected {SOURCE_MANIFEST_VERSION}, got {source_version}",
        )

    product_id = manifest.get("product_id", 0)
    assets = manifest.get("assets") or []

    queue_items: list[dict[str, Any]] = []
    excluded_items: list[dict[str, Any]] = []

    # Process each asset
    for asset in assets:
        if not isinstance(asset, dict):
            continue

        source_group = str(asset.get("source_group") or "")
        source_order = int(asset.get("source_order") or 0)
        source_url = str(asset.get("source_url") or "")
        status = str(asset.get("status") or "")

        # Rule 1 & 2: Only detail_images can enter OCR queue
        if source_group != SOURCE_GROUP_DETAIL:
            excluded_items.append(
                ExcludedImageItem(
                    source_group=source_group,
                    source_order=source_order,
                    source_url=source_url,
                    status=status,
                    exclusion_reason=f"not_detail_images:{source_group}",
                ).to_dict()
            )
            continue

        # Rule 3-8: Only VALID detail images can enter queue
        if status != STATUS_VALID:
            exclusion_reason = _exclusion_reason_for_status(status)
            excluded_items.append(
                ExcludedImageItem(
                    source_group=source_group,
                    source_order=source_order,
                    source_url=source_url,
                    status=status,
                    exclusion_reason=exclusion_reason,
                ).to_dict()
            )
            continue

        # Valid detail image - add to queue
        queue_items.append(
            OCRQueuePreviewItem(
                source_group=source_group,
                source_order=source_order,
                source_url=source_url,
                local_path=str(asset.get("local_path") or ""),
                sha256=str(asset.get("sha256") or ""),
                width=asset.get("width"),
                height=asset.get("height"),
                status=STATUS_QUEUED_FOR_OCR_PREVIEW,
                execution_allowed=False,
            ).to_dict()
        )

    # Build summary
    summary = _build_summary(assets, queue_items, excluded_items)

    return {
        "version": DETAIL_IMAGE_OCR_QUEUE_PREVIEW_VERSION,
        "source_manifest_version": SOURCE_MANIFEST_VERSION,
        "product_id": product_id,
        "execution_allowed": False,
        "ocr_allowed": False,
        "ai_allowed": False,
        "vision_allowed": False,
        "external_api_allowed": False,
        "ozon_api_allowed": False,
        "queue_items": queue_items,
        "excluded_images": excluded_items,
        "summary": summary,
    }


def _exclusion_reason_for_status(status: str) -> str:
    """Map status to exclusion reason."""
    reasons = {
        STATUS_CORRUPTED_IMAGE: "corrupted_image",
        STATUS_MISSING_LOCAL_FILE: "missing_local_file",
        STATUS_DUPLICATE: "duplicate",
        STATUS_UNSUPPORTED_FORMAT: "unsupported_format",
    }
    return reasons.get(status, f"invalid_status:{status}")


def _build_summary(
    assets: list[dict[str, Any]],
    queue_items: list[dict[str, Any]],
    excluded_items: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build summary statistics."""
    total_assets = len(assets)
    detail_images_total = sum(
        1 for a in assets if isinstance(a, dict) and a.get("source_group") == SOURCE_GROUP_DETAIL
    )
    queued_count = len(queue_items)
    excluded_count = len(excluded_items)
    corrupted_count = sum(
        1 for a in assets
        if isinstance(a, dict) and a.get("status") == STATUS_CORRUPTED_IMAGE
    )
    missing_count = sum(
        1 for a in assets
        if isinstance(a, dict) and a.get("status") == STATUS_MISSING_LOCAL_FILE
    )
    duplicate_count = sum(
        1 for a in assets
        if isinstance(a, dict) and a.get("status") == STATUS_DUPLICATE
    )

    return {
        "total_assets": total_assets,
        "detail_images_total": detail_images_total,
        "queued_count": queued_count,
        "excluded_count": excluded_count,
        "corrupted_count": corrupted_count,
        "missing_count": missing_count,
        "duplicate_count": duplicate_count,
    }


def _error_result(product_id: int, error: str) -> dict[str, Any]:
    """Return error result for invalid input."""
    return {
        "version": DETAIL_IMAGE_OCR_QUEUE_PREVIEW_VERSION,
        "source_manifest_version": SOURCE_MANIFEST_VERSION,
        "product_id": product_id,
        "execution_allowed": False,
        "ocr_allowed": False,
        "ai_allowed": False,
        "vision_allowed": False,
        "external_api_allowed": False,
        "ozon_api_allowed": False,
        "queue_items": [],
        "excluded_images": [],
        "summary": {
            "total_assets": 0,
            "detail_images_total": 0,
            "queued_count": 0,
            "excluded_count": 0,
            "corrupted_count": 0,
            "missing_count": 0,
            "duplicate_count": 0,
            "error": error,
        },
    }


# =============================================================================
# local_ocr_execution_plan_v1 — 本地 OCR 执行计划
# =============================================================================

OCR_ENGINE_NAME = "RapidOCR"
OCR_ENGINE_TYPE = "local"


@dataclass(frozen=True)
class PlannedOCRItem:
    """Planned OCR item for execution."""

    source_group: str
    source_order: int
    source_url: str
    local_path: str
    sha256: str
    width: int | None
    height: int | None
    planned_operation: str
    execution_allowed: bool
    status: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_group": self.source_group,
            "source_order": self.source_order,
            "source_url": self.source_url,
            "local_path": self.local_path,
            "sha256": self.sha256,
            "width": self.width,
            "height": self.height,
            "planned_operation": self.planned_operation,
            "execution_allowed": self.execution_allowed,
            "status": self.status,
        }


@dataclass(frozen=True)
class ExcludedPlanItem:
    """Excluded item from OCR plan with reason."""

    source_group: str
    source_order: int
    source_url: str
    status: str
    exclusion_reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_group": self.source_group,
            "source_order": self.source_order,
            "source_url": self.source_url,
            "status": self.status,
            "exclusion_reason": self.exclusion_reason,
        }


def build_local_ocr_execution_plan_from_queue_preview(
    queue_preview: dict[str, Any],
) -> dict[str, Any]:
    """
    Build local OCR execution plan from detail_image_ocr_queue_v1_preview.

    This is a plan only - no OCR execution is performed.
    No OCR engine initialization, no file reading, no external API calls.
    """
    # Validate queue preview version
    source_version = queue_preview.get("version", "")
    if source_version != DETAIL_IMAGE_OCR_QUEUE_PREVIEW_VERSION:
        return _plan_error_result(
            product_id=queue_preview.get("product_id", 0),
            error=f"invalid queue preview version: expected {DETAIL_IMAGE_OCR_QUEUE_PREVIEW_VERSION}, got {source_version}",
        )

    product_id = queue_preview.get("product_id", 0)
    queue_items = queue_preview.get("queue_items") or []
    excluded_images = queue_preview.get("excluded_images") or []

    planned_items: list[dict[str, Any]] = []
    excluded_items: list[dict[str, Any]] = []

    # Convert queue_items to planned_items
    for item in queue_items:
        if not isinstance(item, dict):
            continue

        planned_items.append(
            PlannedOCRItem(
                source_group=str(item.get("source_group") or ""),
                source_order=int(item.get("source_order") or 0),
                source_url=str(item.get("source_url") or ""),
                local_path=str(item.get("local_path") or ""),
                sha256=str(item.get("sha256") or ""),
                width=item.get("width"),
                height=item.get("height"),
                planned_operation=PLANNED_OPERATION_LOCAL_OCR,
                execution_allowed=False,
                status=STATUS_PLANNED_ONLY,
            ).to_dict()
        )

    # Carry forward excluded_images to excluded_items
    for item in excluded_images:
        if not isinstance(item, dict):
            continue

        excluded_items.append(
            ExcludedPlanItem(
                source_group=str(item.get("source_group") or ""),
                source_order=int(item.get("source_order") or 0),
                source_url=str(item.get("source_url") or ""),
                status=str(item.get("status") or ""),
                exclusion_reason=str(item.get("exclusion_reason") or ""),
            ).to_dict()
        )

    # Build summary
    summary = _build_plan_summary(planned_items, excluded_items)

    return {
        "version": LOCAL_OCR_EXECUTION_PLAN_VERSION,
        "source_queue_version": DETAIL_IMAGE_OCR_QUEUE_PREVIEW_VERSION,
        "product_id": product_id,
        "execution_allowed": False,
        "ocr_execution_allowed": False,
        "local_ocr_allowed": False,
        "external_api_allowed": False,
        "ai_allowed": False,
        "vision_allowed": False,
        "ozon_api_allowed": False,
        "ocr_engine": {
            "name": OCR_ENGINE_NAME,
            "provider_type": OCR_ENGINE_TYPE,
            "real_execution_required": True,
        },
        "planned_items": planned_items,
        "excluded_items": excluded_items,
        "summary": summary,
    }


def _build_plan_summary(
    planned_items: list[dict[str, Any]],
    excluded_items: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build summary statistics for execution plan."""
    return {
        "planned_count": len(planned_items),
        "excluded_count": len(excluded_items),
        "total_items": len(planned_items) + len(excluded_items),
    }


def _plan_error_result(product_id: int, error: str) -> dict[str, Any]:
    """Return error result for invalid input."""
    return {
        "version": LOCAL_OCR_EXECUTION_PLAN_VERSION,
        "source_queue_version": DETAIL_IMAGE_OCR_QUEUE_PREVIEW_VERSION,
        "product_id": product_id,
        "execution_allowed": False,
        "ocr_execution_allowed": False,
        "local_ocr_allowed": False,
        "external_api_allowed": False,
        "ai_allowed": False,
        "vision_allowed": False,
        "ozon_api_allowed": False,
        "ocr_engine": {
            "name": OCR_ENGINE_NAME,
            "provider_type": OCR_ENGINE_TYPE,
            "real_execution_required": True,
        },
        "planned_items": [],
        "excluded_items": [],
        "summary": {
            "planned_count": 0,
            "excluded_count": 0,
            "total_items": 0,
            "error": error,
        },
    }


# =============================================================================
# local_ocr_result_evidence_v1 — 本地 OCR 结果证据
# =============================================================================


def execute_local_ocr_from_plan(
    plan: dict[str, Any],
    *,
    execution_allowed: bool = False,
) -> dict[str, Any]:
    """
    Execute local OCR from local_ocr_execution_plan_v1.

    This function:
    - Accepts only local_ocr_execution_plan_v1 as input
    - Returns blocked status when execution_allowed=False (default)
    - Only executes OCR when execution_allowed=True
    - Never calls AI / vision / external API / Ozon
    - Never writes to DB
    - Captures OCR result with source evidence (url, local_path, sha256, order)
    - Handles single image OCR failure gracefully (does not crash entire process)

    Args:
        plan: local_ocr_execution_plan_v1 dict
        execution_allowed: Must be explicitly True to execute OCR (default False)

    Returns:
        local_ocr_result_evidence_v1 dict
    """
    # Validate plan version
    source_version = plan.get("version", "")
    if source_version != LOCAL_OCR_EXECUTION_PLAN_VERSION:
        return _ocr_result_error(
            product_id=plan.get("product_id", 0),
            error=f"invalid plan version: expected {LOCAL_OCR_EXECUTION_PLAN_VERSION}, got {source_version}",
        )

    product_id = plan.get("product_id", 0)
    planned_items = plan.get("planned_items") or []
    excluded_items = plan.get("excluded_items") or []

    # Rule 1: Default execution_allowed=False returns blocked
    if not execution_allowed:
        return {
            "version": LOCAL_OCR_RESULT_EVIDENCE_VERSION,
            "source_plan_version": LOCAL_OCR_EXECUTION_PLAN_VERSION,
            "product_id": product_id,
            "execution_allowed": False,
            "ocr_executed": False,
            "ocr_engine": {
                "name": OCR_ENGINE_NAME,
                "provider_type": OCR_ENGINE_TYPE,
            },
            "results": [],
            "excluded_items": _carry_excluded_items(excluded_items),
            "summary": {
                "planned_count": len(planned_items),
                "processed_count": 0,
                "completed_count": 0,
                "failed_count": 0,
                "total_text_blocks": 0,
                "total_cjk_text_blocks": 0,
            },
            "ai_allowed": False,
            "vision_allowed": False,
            "external_api_allowed": False,
            "ozon_api_allowed": False,
        }

    # Rule 2: execution_allowed=True - execute OCR on planned_items only
    results: list[dict[str, Any]] = []
    completed_count = 0
    failed_count = 0
    total_text_blocks = 0
    total_cjk_text_blocks = 0

    for item in planned_items:
        if not isinstance(item, dict):
            continue

        result = _execute_single_local_ocr(item)
        results.append(result)

        if result["status"] == STATUS_OCR_COMPLETED:
            completed_count += 1
            total_text_blocks += result.get("text_block_count", 0)
            total_cjk_text_blocks += result.get("cjk_text_block_count", 0)
        elif result["status"] == STATUS_OCR_FAILED:
            failed_count += 1

    return {
        "version": LOCAL_OCR_RESULT_EVIDENCE_VERSION,
        "source_plan_version": LOCAL_OCR_EXECUTION_PLAN_VERSION,
        "product_id": product_id,
        "execution_allowed": True,
        "ocr_executed": True,
        "ocr_engine": {
            "name": OCR_ENGINE_NAME,
            "provider_type": OCR_ENGINE_TYPE,
        },
        "results": results,
        "excluded_items": _carry_excluded_items(excluded_items),
        "summary": {
            "planned_count": len(planned_items),
            "processed_count": len(results),
            "completed_count": completed_count,
            "failed_count": failed_count,
            "total_text_blocks": total_text_blocks,
            "total_cjk_text_blocks": total_cjk_text_blocks,
        },
        "ai_allowed": False,
        "vision_allowed": False,
        "external_api_allowed": False,
        "ozon_api_allowed": False,
    }


def _execute_single_local_ocr(item: dict[str, Any]) -> dict[str, Any]:
    """
    Execute local OCR on a single image item.

    This function reads the image file and runs RapidOCR.
    Returns OCR result with source evidence.
    Does NOT call AI / external API / Ozon.
    """
    source_group = str(item.get("source_group") or "")
    source_order = int(item.get("source_order") or 0)
    source_url = str(item.get("source_url") or "")
    local_path = str(item.get("local_path") or "")
    sha256 = str(item.get("sha256") or "")

    result_base = {
        "source_group": source_group,
        "source_order": source_order,
        "source_url": source_url,
        "local_path": local_path,
        "sha256": sha256,
    }

    if not local_path:
        return {
            **result_base,
            "status": STATUS_OCR_FAILED,
            "text_blocks": [],
            "text_block_count": 0,
            "cjk_text_block_count": 0,
            "error": "missing local_path",
        }

    path = Path(local_path)
    if not path.exists():
        return {
            **result_base,
            "status": STATUS_OCR_FAILED,
            "text_blocks": [],
            "text_block_count": 0,
            "cjk_text_block_count": 0,
            "error": "local file not found",
        }

    try:
        ocr_result = _run_rapidocr(path)

        text_blocks = []
        cjk_count = 0
        for block in ocr_result:
            text = block.get("text", "")
            confidence = block.get("confidence", 0.0)
            bbox = block.get("bbox", [])
            contains_cjk = _contains_cjk(text)

            if contains_cjk:
                cjk_count += 1

            text_blocks.append({
                "text": text,
                "confidence": round(confidence, 4),
                "bbox": bbox,
                "contains_cjk": contains_cjk,
            })

        return {
            **result_base,
            "status": STATUS_OCR_COMPLETED,
            "text_blocks": text_blocks,
            "text_block_count": len(text_blocks),
            "cjk_text_block_count": cjk_count,
            "error": None,
        }

    except Exception as e:
        return {
            **result_base,
            "status": STATUS_OCR_FAILED,
            "text_blocks": [],
            "text_block_count": 0,
            "cjk_text_block_count": 0,
            "error": str(e),
        }


def _run_rapidocr(image_path: Path) -> list[dict[str, Any]]:
    """
    Run RapidOCR on an image file.

    Returns list of text blocks with text, confidence, and bbox.
    This is the ONLY place that initializes RapidOCR.
    """
    try:
        from rapidocr_onnxruntime import RapidOCR

        ocr = RapidOCR()
        result, _ = ocr(str(image_path))

        if result is None:
            return []

        blocks = []
        for item in result:
            # RapidOCR returns: [bbox, text, confidence]
            bbox = item[0].tolist() if hasattr(item[0], "tolist") else list(item[0])
            text = str(item[1])
            confidence = float(item[2])

            blocks.append({
                "text": text,
                "confidence": confidence,
                "bbox": bbox,
            })

        return blocks

    except ImportError:
        raise RuntimeError("RapidOCR not installed. Install with: pip install rapidocr-onnxruntime")


def _contains_cjk(text: str) -> bool:
    """Check if text contains CJK characters (Chinese/Japanese/Korean)."""
    for char in text:
        code = ord(char)
        # CJK Unified Ideographs
        if 0x4E00 <= code <= 0x9FFF:
            return True
        # CJK Unified Ideographs Extension A
        if 0x3400 <= code <= 0x4DBF:
            return True
        # CJK Unified Ideographs Extension B-F
        if 0x20000 <= code <= 0x2CEAF:
            return True
        # Japanese Hiragana and Katakana
        if 0x3040 <= code <= 0x30FF:
            return True
        # Korean Hangul
        if 0xAC00 <= code <= 0xD7AF:
            return True
    return False


def _carry_excluded_items(excluded_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Carry excluded items forward without modification."""
    result = []
    for item in excluded_items:
        if isinstance(item, dict):
            result.append({
                "source_group": str(item.get("source_group") or ""),
                "source_order": int(item.get("source_order") or 0),
                "source_url": str(item.get("source_url") or ""),
                "status": str(item.get("status") or ""),
                "exclusion_reason": str(item.get("exclusion_reason") or ""),
            })
    return result


def _ocr_result_error(product_id: int, error: str) -> dict[str, Any]:
    """Return error result for invalid input."""
    return {
        "version": LOCAL_OCR_RESULT_EVIDENCE_VERSION,
        "source_plan_version": LOCAL_OCR_EXECUTION_PLAN_VERSION,
        "product_id": product_id,
        "execution_allowed": False,
        "ocr_executed": False,
        "ocr_engine": {
            "name": OCR_ENGINE_NAME,
            "provider_type": OCR_ENGINE_TYPE,
        },
        "results": [],
        "excluded_items": [],
        "summary": {
            "planned_count": 0,
            "processed_count": 0,
            "completed_count": 0,
            "failed_count": 0,
            "total_text_blocks": 0,
            "total_cjk_text_blocks": 0,
            "error": error,
        },
        "ai_allowed": False,
        "vision_allowed": False,
        "external_api_allowed": False,
        "ozon_api_allowed": False,
    }
