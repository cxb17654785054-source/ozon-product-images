# -*- coding: utf-8 -*-
"""C8-C.1 One-Click Real Read Probe Identity Diagnosis.

Diagnosis plan for Product 38 identity mismatch after first read probe.
This module generates diagnosis plan for next read-only probe authorization.

Core principles:
- No real Ozon calls: diagnosis_status = PLANNED_ONLY
- No write calls: write_call_allowed = False
- Single candidate per authorization: Each candidate requires separate approval
- Read-only: All candidates have read_only_effect=True, write_effect=False
- Authorization phrase specific: Each candidate has unique authorization phrase

Diagnosis plan output:
- Previous probe result summary
- Current hypotheses for not found
- Next read-only candidates (product_id, sku, offer_id debug)
- Risk level for each candidate
- Authorization requirement
- Reason for no immediate real call
- Reason for no write test
- Suggested authorization phrases

This module NEVER:
- Calls Ozon API (only generates diagnosis plan)
- Reads credentials
- Performs write operations
- Saves raw response
"""
from __future__ import annotations

from typing import Any

VERSION = "one_click_real_read_probe_identity_diagnosis_v1"

# Product 38 locked identity
PRODUCT_38_ID = 38
PRODUCT_38_OFFER_ID = "PLATFORM-38"
PRODUCT_38_OZON_PRODUCT_ID = 5178756010
PRODUCT_38_SKU = 4805980873

# Previous probe result
PREVIOUS_PROBE_RESULT = {
    "probe_status": "SUCCESS",
    "endpoint": "/v3/product/info/list",
    "http_method": "POST",
    "read_only_effect": True,
    "write_effect": False,
    "product_found": False,
    "identity_matched": False,
    "offer_id": "PLATFORM-38",
    "ozon_product_id": None,
    "sku": None,
    "visible": "unknown",
    "has_stock": "unknown",
    "archived": "unknown",
    "raw_response_persisted": False,
    "write_calls_made": False,
    "reason": "No products found in response",
}

# Hypotheses for not found (ranked by likelihood)
HYPOTHESES = [
    {
        "rank": 1,
        "hypothesis": "Ozon /v3/product/info/list endpoint requires product_id parameter, not offer_id",
        "evidence": "OzonAPIClient.get_product_info_list() implementation uses product_id parameter",
        "confidence": "high",
        "next_action": "Try product_id=[5178756010] query",
    },
    {
        "rank": 2,
        "hypothesis": "Product 38 offer_id 'PLATFORM-38' may not exist in Ozon system",
        "evidence": "Response returned empty items array",
        "confidence": "medium",
        "next_action": "Try product_id or sku query to verify existence",
    },
    {
        "rank": 3,
        "hypothesis": "Product 38 may be archived/inactive, excluded from default query",
        "evidence": "No visibility filter used in query",
        "confidence": "low",
        "next_action": "Try product_id query with visibility filter",
    },
    {
        "rank": 4,
        "hypothesis": "Parser may have missed non-standard response structure",
        "evidence": "result.items path assumed, but Ozon may return different structure",
        "confidence": "low",
        "next_action": "Debug parser with verbose summary",
    },
]

# Next read-only candidates
READ_PROBE_CANDIDATES = [
    {
        "candidate_id": "A",
        "description": "按 product_id 查询",
        "endpoint": "/v3/product/info/list",
        "http_method": "POST",
        "payload": {"product_id": [PRODUCT_38_OZON_PRODUCT_ID]},
        "read_only_effect": True,
        "write_effect": False,
        "risk_level": "low",
        "risk_reason": "Standard Ozon API parameter, documented endpoint",
        "authorization_required": True,
        "authorization_phrase": "授权执行 C8-C.1 product_id 只读探测",
        "hypothesis_addressed": 1,
    },
    {
        "candidate_id": "B",
        "description": "按 sku 查询（通过 v3/product/list）",
        "endpoint": "/v3/product/list",
        "http_method": "POST",
        "payload": {
            "limit": 1,
            "filter": {
                "offer_id": [PRODUCT_38_OFFER_ID],
                "visibility": "ALL_WITHOUT_ARCHIVED",
            },
        },
        "read_only_effect": True,
        "write_effect": False,
        "risk_level": "low",
        "risk_reason": "Standard Ozon product list endpoint, read-only",
        "authorization_required": True,
        "authorization_phrase": "授权执行 C8-C.1 sku 只读探测",
        "hypothesis_addressed": 2,
    },
    {
        "candidate_id": "C",
        "description": "再次按 offer_id 查询，增加调试摘要",
        "endpoint": "/v3/product/info/list",
        "http_method": "POST",
        "payload": {"offer_id": [PRODUCT_38_OFFER_ID]},
        "read_only_effect": True,
        "write_effect": False,
        "risk_level": "low",
        "risk_reason": "Same as previous, but with debug summary to inspect response structure",
        "authorization_required": True,
        "authorization_phrase": "授权执行 C8-C.1 offer_id 调试只读探测",
        "hypothesis_addressed": 4,
    },
]


def build_identity_diagnosis_plan() -> dict[str, Any]:
    """
    Build diagnosis plan for next read-only probe authorization.

    Pure function: No Ozon API calls, no credentials read, no write operations.

    Returns:
        Diagnosis plan dict with:
        - diagnosis_status: PLANNED_ONLY
        - real_call_allowed: False
        - write_call_allowed: False
        - previous_probe_result: Last probe summary
        - hypotheses: Ranked hypotheses for not found
        - read_probe_candidates: Next candidates (A, B, C)
        - authorization_phrases: Required phrases for each candidate
        - no_real_call_reason: Why not calling now
        - no_write_test_reason: Why not entering write phase
        - recommendation: Which candidate to try first
    """
    return {
        "version": VERSION,
        "diagnosis_status": "PLANNED_ONLY",
        "real_call_allowed": False,
        "write_call_allowed": False,
        "previous_probe_result": PREVIOUS_PROBE_RESULT,
        "hypotheses": HYPOTHESES,
        "read_probe_candidates": READ_PROBE_CANDIDATES,
        "authorization_phrases": {
            "candidate_A": "授权执行 C8-C.1 product_id 只读探测",
            "candidate_B": "授权执行 C8-C.1 sku 只读探测",
            "candidate_C": "授权执行 C8-C.1 offer_id 调试只读探测",
        },
        "no_real_call_reason": [
            "本轮任务仅为诊断计划，不执行真实调用",
            "前一次授权已使用完毕，需要新授权",
            "每次候选查询必须单独授权",
        ],
        "no_write_test_reason": [
            "Product 38 当前查询失败，商品状态未确认",
            "写入测试需要商品存在且身份匹配",
            "当前无法安全进入写入阶段",
        ],
        "recommendation": {
            "first_choice": "candidate_A",
            "reason": "Hypothesis 1 has highest confidence: /v3/product/info/list requires product_id parameter",
            "expected_result": "If product_id works, confirm Product 38 existence and identity",
            "fallback": "If candidate_A fails, try candidate_B with product/list endpoint",
        },
        "safety_confirmations": {
            "no_real_call_this_phase": True,
            "no_credentials_read": True,
            "no_write_operations": True,
            "no_raw_response_save": True,
            "single_product_only": True,
            "read_only_effect": True,
            "write_effect": False,
        },
        "notes": {
            "must_authorize_per_candidate": "每个候选查询必须单独授权，不允许批量尝试",
            "authorization_phrase_fixed": "授权句必须完全匹配，不允许变体",
            "payload_minimal": "payload 只包含查询标识，无 price/stock/warehouse/images/publish 字段",
        },
    }


def validate_candidate_payload(candidate: dict[str, Any]) -> dict[str, Any]:
    """
    Validate read probe candidate payload for safety.

    Args:
        candidate: Candidate dict from READ_PROBE_CANDIDATES

    Returns:
        Validation result dict with:
        - valid: True/False
        - errors: List of validation errors
        - payload_summary: Payload summary
    """
    payload = candidate.get("payload", {})
    errors = []

    # Check read_only_effect
    if not candidate.get("read_only_effect"):
        errors.append("read_only_effect must be True")

    # Check write_effect
    if candidate.get("write_effect"):
        errors.append("write_effect must be False")

    # Check forbidden fields
    forbidden_fields = {"price", "stock", "warehouse", "images", "pictures", "publish"}
    for field in forbidden_fields:
        if field in payload:
            errors.append(f"Forbidden field in payload: {field}")

    # Check single product (for product_id or offer_id)
    product_id_list = payload.get("product_id", [])
    offer_id_list = payload.get("offer_id", [])

    if isinstance(product_id_list, list) and len(product_id_list) > 1:
        errors.append(f"Multiple products in payload: {len(product_id_list)} product_ids")

    if isinstance(offer_id_list, list) and len(offer_id_list) > 1:
        errors.append(f"Multiple products in payload: {len(offer_id_list)} offer_ids")

    # Check mixed parameters (not allowed)
    if product_id_list and offer_id_list:
        errors.append("Mixed product_id and offer_id in payload not allowed")

    return {
        "candidate_id": candidate.get("candidate_id"),
        "valid": len(errors) == 0,
        "errors": errors,
        "payload_summary": {
            "endpoint": candidate.get("endpoint"),
            "http_method": candidate.get("http_method"),
            "read_only_effect": candidate.get("read_only_effect"),
            "write_effect": candidate.get("write_effect"),
            "has_product_id": bool(product_id_list),
            "has_offer_id": bool(offer_id_list),
            "product_count": len(product_id_list) if isinstance(product_id_list, list) else len(offer_id_list) if isinstance(offer_id_list, list) else 0,
        },
    }