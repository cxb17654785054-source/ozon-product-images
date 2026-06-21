# -*- coding: utf-8 -*-
"""Local dry-run jobs for the listing operator workspace.

The functions in this module only inspect the product snapshot passed by the
caller. They do not read artifacts, write the database, or call Ozon/provider
APIs.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.listing_real_test_request_package import (
    build_image_real_test_readiness_v1,
    build_listing_payload_preview_v1,
    build_single_item_real_test_request_package_v1,
)
from app.services.listing_real_test_authorization_gate import (
    build_allowed_api_manifest_v1,
    build_failure_stop_policy_v1,
    build_image_import_authorization_gate_v1,
    build_operator_final_real_test_checklist_v1,
    build_payload_freeze_audit_v1,
    build_real_test_authorization_gate_v1,
    build_response_recording_contract_v1,
)
from app.services.listing_real_test_operator_package import (
    build_single_item_real_test_operator_review_package_v1,
)


PASS_VALUES = {"passed", "ready", "completed", "ok", "valid", "available"}
BLOCK_VALUES = {"blocked", "failed", "missing", "invalid", "not_ready", "error"}


def build_listing_dry_run_job(product_view_model: dict[str, Any]) -> dict[str, Any]:
    product = product_view_model or {}
    product_id = _first_text(product, ("product_id", "id", "sku")) or "UNKNOWN"
    offer_id = _first_text(product, ("offer_id", "offerId", "sku")) or product_id
    title = _first_text(product, ("title", "name", "display_title"))

    steps = [
        _basic_facts_check(product, product_id, title),
        _category_attributes_check(product),
        _title_description_check(product, title),
        _price_weight_check(product),
        _image_readiness_check(product),
    ]
    blocked = any(step["status"] == "blocked" for step in steps)

    payload_preview: dict[str, Any] = {}
    if blocked:
        steps.append(
            _step(
                "payload_preview",
                "生成 Ozon payload 预览",
                "blocked",
                "存在阻断项，仅保留本地检查结果，未生成可发布 payload。",
            )
        )
    else:
        payload_preview = _build_payload_preview(product, product_id, offer_id, title)
        steps.append(
            _step(
                "payload_preview",
                "生成 Ozon payload 预览",
                "passed",
                "仅生成本地请求体预览，未发送 Ozon API。",
            )
        )

    status = "blocked" if blocked else "completed"
    listing_payload_preview_v1 = build_listing_payload_preview_v1(product)
    real_test_request_package = build_single_item_real_test_request_package_v1(product)
    image_real_test_readiness = build_image_real_test_readiness_v1(listing_payload_preview_v1)
    real_test_authorization_gate = build_real_test_authorization_gate_v1(
        real_test_request_package,
        listing_payload_preview_v1,
        image_real_test_readiness,
    )
    allowed_api_manifest = build_allowed_api_manifest_v1()
    payload_freeze_audit = build_payload_freeze_audit_v1(listing_payload_preview_v1)
    image_import_authorization_gate = build_image_import_authorization_gate_v1(image_real_test_readiness)
    response_recording_contract = build_response_recording_contract_v1()
    failure_stop_policy = build_failure_stop_policy_v1()
    operator_final_checklist = build_operator_final_real_test_checklist_v1()
    result = {
        "version": "listing_operator_dry_run_job_v1",
        "mode": "dry_run",
        "ozon_api_allowed": False,
        "would_publish": False,
        "would_update_price": False,
        "would_update_stock": False,
        "product_id": product_id,
        "offer_id": offer_id,
        "status": status,
        "steps": steps,
        "payload_preview": payload_preview,
        "listing_payload_preview_v1": listing_payload_preview_v1,
        "real_test_request_package": real_test_request_package,
        "image_real_test_readiness": image_real_test_readiness,
        "real_test_authorization_gate": real_test_authorization_gate,
        "allowed_api_manifest": allowed_api_manifest,
        "payload_freeze_audit": payload_freeze_audit,
        "image_import_authorization_gate": image_import_authorization_gate,
        "response_recording_contract": response_recording_contract,
        "failure_stop_policy": failure_stop_policy,
        "operator_final_checklist": operator_final_checklist,
        "logs": _build_logs(product_id, steps, status),
        "safety": _safety_flags(),
    }
    result["operator_review_package"] = build_single_item_real_test_operator_review_package_v1(result)
    return result


def build_batch_listing_dry_run_job(product_view_models: list[dict[str, Any]]) -> dict[str, Any]:
    products = product_view_models or []
    items = [build_listing_dry_run_job(product) for product in products]
    completed = sum(1 for item in items if item["status"] == "completed")
    blocked = sum(1 for item in items if item["status"] == "blocked")
    logs = [_log("开始批量上架 dry-run（空跑）")]

    for item in items:
        logs.append(_log(f"逐个处理商品 {item['product_id']}"))
        logs.extend(item["logs"])
        if item["status"] == "blocked":
            logs.append(_log(f"商品 {item['product_id']} blocked（阻断），跳过真实发布"))

    logs.append(_log(f"批量结果：completed={completed}，blocked={blocked}，未调用 Ozon 写接口"))
    return {
        "version": "batch_listing_operator_dry_run_job_v1",
        "mode": "dry_run",
        "total": len(items),
        "completed": completed,
        "blocked": blocked,
        "batch_real_test_allowed": False,
        "batch_real_test_status": "FORBIDDEN",
        "items": items,
        "logs": logs,
        "safety": _safety_flags(),
    }


def _basic_facts_check(product: dict[str, Any], product_id: str, title: str) -> dict[str, str]:
    missing = []
    if not product_id or product_id == "UNKNOWN":
        missing.append("product_id")
    if not title:
        missing.append("title")
    if missing:
        return _step("basic_facts_check", "检查商品基础信息", "blocked", f"缺少 {', '.join(missing)}。")
    return _step("basic_facts_check", "检查商品基础信息", "passed", "商品基础信息已满足本地 dry-run。")


def _category_attributes_check(product: dict[str, Any]) -> dict[str, str]:
    if _has_block_signal(product, ("category_status", "attribute_status", "preflight_status")):
        return _step("category_attributes_check", "检查类目/属性", "blocked", "类目或属性检查存在阻断状态。")
    category = _first_text(product, ("category_id", "category", "ozon_category_id"))
    attributes = product.get("attributes") or product.get("attribute_values")
    if not category or not attributes:
        return _step("category_attributes_check", "检查类目/属性", "blocked", "缺少类目或属性快照。")
    return _step("category_attributes_check", "检查类目/属性", "passed", "类目和属性快照已存在。")


def _title_description_check(product: dict[str, Any], title: str) -> dict[str, str]:
    description = _first_text(product, ("description", "rich_description", "description_text"))
    if not title or not description:
        missing = []
        if not title:
            missing.append("title")
        if not description:
            missing.append("description")
        return _step("title_description_check", "检查标题/描述", "blocked", f"缺少 {', '.join(missing)}。")
    return _step("title_description_check", "检查标题/描述", "passed", "标题和描述已满足本地 dry-run。")


def _price_weight_check(product: dict[str, Any]) -> dict[str, str]:
    if _has_block_signal(product, ("price_status", "weight_status")):
        return _step("price_weight_check", "检查价格/重量", "blocked", "价格或重量检查存在阻断状态。")
    price = product.get("price") or product.get("target_price") or product.get("ozon_price")
    weight = product.get("weight_g") or product.get("weight") or product.get("package_weight_g")
    if not _positive_number(price) or not _positive_number(weight):
        return _step("price_weight_check", "检查价格/重量", "blocked", "缺少有效价格或重量。")
    return _step("price_weight_check", "检查价格/重量", "passed", "价格和重量已满足本地 dry-run。")


def _image_readiness_check(product: dict[str, Any]) -> dict[str, str]:
    readiness = product.get("image_readiness") if isinstance(product.get("image_readiness"), dict) else {}
    status = _normalize_text(readiness.get("status") or product.get("image_status"))
    candidates = _image_candidates(product, readiness)
    primary_image = _primary_image(product, readiness, candidates)

    if status in BLOCK_VALUES:
        return _step("image_readiness_check", "检查图片就绪状态", "blocked", "image readiness 为阻断状态。")
    if not candidates:
        return _step("image_readiness_check", "检查图片就绪状态", "blocked", "缺少图片候选。")
    if not primary_image:
        return _step("image_readiness_check", "检查图片就绪状态", "blocked", "缺少主图。")
    if status and status not in PASS_VALUES:
        return _step("image_readiness_check", "检查图片就绪状态", "blocked", "image readiness 未通过。")
    return _step("image_readiness_check", "检查图片就绪状态", "passed", "image readiness passed（图片就绪检查通过）。")


def _build_payload_preview(product: dict[str, Any], product_id: str, offer_id: str, title: str) -> dict[str, Any]:
    readiness = product.get("image_readiness") if isinstance(product.get("image_readiness"), dict) else {}
    candidates = _image_candidates(product, readiness)
    return {
        "product_id": product_id,
        "offer_id": offer_id,
        "title": title,
        "description": _first_text(product, ("description", "rich_description", "description_text")),
        "category_id": _first_text(product, ("category_id", "category", "ozon_category_id")),
        "attributes": product.get("attributes") or product.get("attribute_values") or {},
        "price": product.get("price") or product.get("target_price") or product.get("ozon_price"),
        "weight_g": product.get("weight_g") or product.get("weight") or product.get("package_weight_g"),
        "images": {
            "primary_image": _primary_image(product, readiness, candidates),
            "candidates": candidates,
        },
    }


def _build_logs(product_id: str, steps: list[dict[str, str]], status: str) -> list[str]:
    logs = [
        _log(f"准备上架商品 {product_id}"),
        _log("当前模式：dry-run（空跑），不会调用 Ozon 写接口"),
    ]
    for step in steps:
        logs.append(_log(step["label"]))
        logs.append(_log(step["message"]))
    if status == "completed":
        logs.append(_log(f"商品 {product_id} dry-run completed（空跑完成）"))
    else:
        logs.append(_log(f"商品 {product_id} blocked（已阻断）"))
    return logs


def _step(code: str, label: str, status: str, message: str) -> dict[str, str]:
    return {"code": code, "label": label, "status": status, "message": message}


def _log(message: str) -> str:
    return f"[{datetime.now().strftime('%H:%M:%S')}] {message}"


def _safety_flags() -> dict[str, bool]:
    return {
        "ozon_api_called": False,
        "db_write": False,
        "provider_called": False,
        "image_generation_called": False,
        "stock_write": False,
        "payload_sent": False,
    }


def _first_text(product: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = product.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if value is not None and not isinstance(value, (dict, list, tuple, set)):
            return str(value).strip()
    return ""


def _normalize_text(value: Any) -> str:
    return str(value or "").strip().lower().replace("-", "_")


def _has_block_signal(product: dict[str, Any], keys: tuple[str, ...]) -> bool:
    return any(_normalize_text(product.get(key)) in BLOCK_VALUES for key in keys)


def _positive_number(value: Any) -> bool:
    try:
        return float(value) > 0
    except (TypeError, ValueError):
        return False


def _image_candidates(product: dict[str, Any], readiness: dict[str, Any]) -> list[Any]:
    for key in ("candidates", "images", "selected_images", "image_candidates"):
        value = readiness.get(key) if key in readiness else product.get(key)
        if isinstance(value, list) and value:
            return value
    return []


def _primary_image(product: dict[str, Any], readiness: dict[str, Any], candidates: list[Any]) -> Any:
    for key in ("primary_image", "main_image", "cover_image"):
        value = readiness.get(key) if key in readiness else product.get(key)
        if value:
            return value
    for candidate in candidates:
        if isinstance(candidate, dict) and (
            candidate.get("is_primary") or candidate.get("primary") or candidate.get("role") == "main"
        ):
            return candidate
    return None
