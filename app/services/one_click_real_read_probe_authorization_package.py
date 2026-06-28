# -*- coding: utf-8 -*-
"""C8-B.3 One-Click Real Read Probe Authorization Package.

Authorization package builder for future first Ozon read-only probe execution.
This module generates a formal authorization package for user review before
real execution. It does NOT perform any real execution.

Core principles:
- Pure function: No DB, no API, no env, no secrets, no file I/O
- Authorization preview: Outputs package for user review, not execution
- Product-38-locked: Only accepts product_id=38, offer_id=PLATFORM-38
- Read-only: All write flags are always False
- Fixed authorization phrase: User must respond with exact phrase
- Explicit forbidden list: All write endpoints explicitly listed as not called
- Comprehensive exit conditions: All failure scenarios documented

Authorization package structure:
- header: Fixed authorization request message for user
- required_authorization_phrase: Exact phrase user must respond
- probe_target: Endpoint, method, effect, product identity
- payload_summary: Minimal payload (only offer_id=["PLATFORM-38"])
- forbidden_write_endpoints: All write endpoints with confirmed_not_called=true
- safety_confirmations: Explicit "will not do" list
- failure_exit_conditions: All scenarios that trigger immediate exit
- execution_flags: All flags False by default

This module NEVER:
- Reads .env, tokens, secrets, cookies, browser profile
- Imports requests/httpx/aiohttp/urllib
- Calls Ozon API
- Writes stock/price/image/warehouse
- Integrates with UI/FastAPI router
- Uses git add . or push
"""
from __future__ import annotations

from typing import Any


VERSION = "one_click_real_read_probe_authorization_package_v1"

# Fixed authorization header message
AUTHORIZATION_HEADER = "准备执行 C8-B 真实 Ozon 只读探测，请用户确认授权。"

# Fixed authorization phrase (user must respond exactly)
REQUIRED_AUTHORIZATION_PHRASE = "授权执行 C8-B 只读探测"

# Product 38 locked identity
PRODUCT_38_ID = 38
PRODUCT_38_OFFER_ID = "PLATFORM-38"
PRODUCT_38_OZON_PRODUCT_ID = 5178756010
PRODUCT_38_SKU = 4805980873

# Allowed read-only endpoint for probe
ALLOWED_PROBE_ENDPOINT = "/v3/product/info/list"
ALLOWED_PROBE_METHOD = "POST"

# Forbidden write endpoints (explicitly not called)
FORBIDDEN_WRITE_ENDPOINTS = {
    "/v3/product/import": {
        "http_method": "POST",
        "write_effect": True,
        "purpose": "create/update product",
        "confirmed_not_called": True,
        "reason": "This endpoint creates/modifies product data - will NOT be called",
    },
    "/v2/product/stocks/import": {
        "http_method": "POST",
        "write_effect": True,
        "purpose": "update stock",
        "confirmed_not_called": True,
        "reason": "This endpoint modifies inventory - will NOT be called",
    },
    "/v1/product/import/pictures": {
        "http_method": "POST",
        "write_effect": True,
        "purpose": "import images",
        "confirmed_not_called": True,
        "reason": "This endpoint modifies product images - will NOT be called",
    },
    "/v2/product/price/update": {
        "http_method": "POST",
        "write_effect": True,
        "purpose": "update price",
        "confirmed_not_called": True,
        "reason": "This endpoint modifies pricing - will NOT be called",
    },
    "/v1/product/publish": {
        "http_method": "POST",
        "write_effect": True,
        "purpose": "publish product",
        "confirmed_not_called": True,
        "reason": "This endpoint changes product visibility - will NOT be called",
    },
}

# Forbidden payload fields
FORBIDDEN_PAYLOAD_FIELDS = (
    "price",
    "stock",
    "warehouse",
    "images",
    "pictures",
    "publish",
)

# Safety confirmations (what we will NOT do)
SAFETY_CONFIRMATIONS = {
    "no_stock_write": {
        "confirmed": True,
        "description": "不会写库存",
    },
    "no_price_write": {
        "confirmed": True,
        "description": "不会改价格",
    },
    "no_warehouse_write": {
        "confirmed": True,
        "description": "不会写仓库",
    },
    "no_image_import": {
        "confirmed": True,
        "description": "不会导入或重导入图片",
    },
    "no_publish": {
        "confirmed": True,
        "description": "不会发布（publish）",
    },
    "no_batch_products": {
        "confirmed": True,
        "description": "不会批量商品",
    },
    "no_browser_profile_read": {
        "confirmed": True,
        "description": "不会读取 browser profile（浏览器配置）",
    },
    "no_local_storage_read": {
        "confirmed": True,
        "description": "不会读取 localStorage",
    },
    "no_chrome_cdp_profile_read": {
        "confirmed": True,
        "description": "不会读取 chrome_cdp_profile",
    },
    "no_token_secret_print": {
        "confirmed": True,
        "description": "不会打印 token / secret",
    },
    "no_raw_response_persist": {
        "confirmed": True,
        "description": "不会保存 raw response（原始响应）",
    },
    "no_direct_http_import": {
        "confirmed": True,
        "description": "不会直接导入 requests/httpx/aiohttp/urllib",
    },
    "no_env_read": {
        "confirmed": True,
        "description": "不会读取 .env（本轮）",
    },
    "no_credentials_read": {
        "confirmed": True,
        "description": "不会读取凭据（本轮）",
    },
}

# Failure exit conditions
FAILURE_EXIT_CONDITIONS = [
    {
        "condition": "product_id 不是 38",
        "action": "立即退出",
    },
    {
        "condition": "offer_id 不是 PLATFORM-38",
        "action": "立即退出",
    },
    {
        "condition": "ozon_product_id 不是 5178756010",
        "action": "立即退出",
    },
    {
        "condition": "sku 不是 4805980873",
        "action": "立即退出",
    },
    {
        "condition": "endpoint 不是 /v3/product/info/list",
        "action": "立即退出",
    },
    {
        "condition": "http_method 不是 POST",
        "action": "立即退出",
    },
    {
        "condition": "read_only_effect 不是 true",
        "action": "立即退出",
    },
    {
        "condition": "write_effect 不是 false",
        "action": "立即退出",
    },
    {
        "condition": "payload 出现多个商品",
        "action": "立即退出",
    },
    {
        "condition": "payload 出现 price / stock / warehouse / images / pictures / publish 字段",
        "action": "立即退出",
    },
    {
        "condition": "transport 不存在",
        "action": "返回 WAITING_FOR_TRANSPORT，不执行",
    },
    {
        "condition": "授权句不匹配",
        "action": "返回 WAITING_FOR_AUTHORIZATION，不执行",
    },
    {
        "condition": "凭据缺失",
        "action": "返回错误，不执行",
    },
    {
        "condition": "Ozon 返回异常",
        "action": "返回 PROBE_CALL_FAILED，不写数据",
    },
    {
        "condition": "Ozon 返回身份不一致",
        "action": "返回 identity_matched=false，不写数据",
    },
]


def build_one_click_real_read_probe_authorization_package(
    product_identity_snapshot: dict | None = None,
) -> dict[str, Any]:
    """Build authorization package for C8-B real read probe.

    Pure function: No external calls, no DB, no .env, no secrets.
    Outputs formal authorization package for user review.

    Safety rules:
    - execution_allowed = False (always, this is preview only)
    - ozon_api_call_allowed = False (always)
    - real_write_allowed = False (always)
    - write_api_allowed = False (always)
    - credentials_print_allowed = False (always)
    - raw_response_persist_allowed = False (always)

    This function NEVER:
    - Reads .env, tokens, secrets, cookies, browser profile
    - Imports requests/httpx/aiohttp/urllib
    - Calls Ozon API
    - Writes stock/price/image/warehouse
    - Integrates with UI/FastAPI router

    Args:
        product_identity_snapshot: Optional product identity for validation.
            If provided, must match Product 38 identity:
            - product_id: int (must be 38)
            - offer_id: str (must be "PLATFORM-38")
            - ozon_product_id: int (must be 5178756010)
            - sku: int (must be 4805980873)

    Returns:
        Authorization package dict with:
            - version: Package version string
            - header: Fixed authorization request message
            - required_authorization_phrase: Exact phrase user must respond
            - probe_target: Endpoint, method, effect, product identity
            - payload_summary: Minimal payload structure
            - transport_required: True (transport injection required)
            - credentials_source: Description (no actual credentials)
            - forbidden_write_endpoints: All write endpoints with confirmed_not_called
            - safety_confirmations: Explicit "will not do" list
            - failure_exit_conditions: All failure scenarios
            - execution_flags: All flags False
    """
    # Validate product identity if provided
    identity_valid = True
    identity_validation_errors = []

    if product_identity_snapshot is not None:
        product_id = product_identity_snapshot.get("product_id")
        offer_id = product_identity_snapshot.get("offer_id")
        ozon_product_id = product_identity_snapshot.get("ozon_product_id")
        sku = product_identity_snapshot.get("sku")

        if product_id != PRODUCT_38_ID:
            identity_valid = False
            identity_validation_errors.append(
                f"product_id mismatch: expected {PRODUCT_38_ID}, got {product_id}"
            )

        if offer_id != PRODUCT_38_OFFER_ID:
            identity_valid = False
            identity_validation_errors.append(
                f"offer_id mismatch: expected {PRODUCT_38_OFFER_ID}, got {offer_id}"
            )

        if ozon_product_id != PRODUCT_38_OZON_PRODUCT_ID:
            identity_valid = False
            identity_validation_errors.append(
                f"ozon_product_id mismatch: expected {PRODUCT_38_OZON_PRODUCT_ID}, got {ozon_product_id}"
            )

        if sku != PRODUCT_38_SKU:
            identity_valid = False
            identity_validation_errors.append(
                f"sku mismatch: expected {PRODUCT_38_SKU}, got {sku}"
            )

    return {
        "version": VERSION,
        "header": AUTHORIZATION_HEADER,
        "required_authorization_phrase": REQUIRED_AUTHORIZATION_PHRASE,
        "probe_target": {
            "endpoint": ALLOWED_PROBE_ENDPOINT,
            "http_method": ALLOWED_PROBE_METHOD,
            "read_only_effect": True,
            "write_effect": False,
            "product_id": PRODUCT_38_ID,
            "offer_id": PRODUCT_38_OFFER_ID,
            "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
            "sku": PRODUCT_38_SKU,
        },
        "payload_summary": {
            "offer_id": [PRODUCT_38_OFFER_ID],
            "description": "只包含 Product 38 单商品标识",
            "no_price": True,
            "no_stock": True,
            "no_warehouse": True,
            "no_images": True,
            "no_pictures": True,
            "no_publish": True,
            "no_batch": True,
        },
        "transport_required": True,
        "transport_note": "真实执行需要注入 transport（传输层），无 transport 不执行",
        "credentials_source": {
            "description": "凭据来源：环境变量或项目现有安全配置",
            "note": "本轮不读取凭据，只做授权包设计",
            "credentials_print_allowed": False,
        },
        "forbidden_write_endpoints": dict(FORBIDDEN_WRITE_ENDPOINTS),
        "safety_confirmations": dict(SAFETY_CONFIRMATIONS),
        "failure_exit_conditions": list(FAILURE_EXIT_CONDITIONS),
        "execution_flags": {
            "execution_allowed": False,
            "ozon_api_call_allowed": False,
            "real_write_allowed": False,
            "write_api_allowed": False,
            "credentials_print_allowed": False,
            "raw_response_persist_allowed": False,
        },
        "identity_validation": {
            "identity_valid": identity_valid,
            "validation_errors": identity_validation_errors,
        },
        "notes": {
            "this_is_preview_only": "此授权包仅供用户审阅，不执行任何真实操作",
            "user_must_confirm": "用户必须明确回复授权句后才可执行",
            "no_real_call_this_phase": "本轮不真实调用 Ozon API",
        },
    }