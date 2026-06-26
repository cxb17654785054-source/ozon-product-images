# -*- coding: utf-8 -*-
"""Detail image OCR queue preview and execution plan from image_asset_manifest_v1."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Version constants
DETAIL_IMAGE_OCR_QUEUE_PREVIEW_VERSION = "detail_image_ocr_queue_v1_preview"
LOCAL_OCR_EXECUTION_PLAN_VERSION = "local_ocr_execution_plan_v1"
SOURCE_MANIFEST_VERSION = "image_asset_manifest_v1"

# Status constants for queue items
STATUS_QUEUED_FOR_OCR_PREVIEW = "QUEUED_FOR_OCR_PREVIEW"
STATUS_PLANNED_ONLY = "PLANNED_ONLY"
PLANNED_OPERATION_LOCAL_OCR = "LOCAL_OCR_TEXT_EXTRACTION"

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
