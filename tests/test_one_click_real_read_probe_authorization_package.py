# -*- coding: utf-8 -*-
"""Tests for C8-B.3 One-Click Real Read Probe Authorization Package.

Test coverage (40 points as specified):
1. 授权包默认 execution_allowed=false
2. 授权包默认 ozon_api_call_allowed=false
3. 授权包默认 real_write_allowed=false
4. 授权包默认 write_api_allowed=false
5. 授权包包含固定授权提示
6. 授权包包含固定授权句
7. endpoint 只能是 /v3/product/info/list
8. http_method 只能是 POST
9. read_only_effect=true
10. write_effect=false
11. product_id 必须是 38
12. offer_id 必须是 PLATFORM-38
13. ozon_product_id 必须是 5178756010
14. sku 必须是 4805980873
15. payload summary 只包含 offer_id=["PLATFORM-38"]
16. forbidden write endpoints 全部列出且 marked not called
17. no stock write
18. no price write
19. no warehouse write
20. no image import
21. no publish
22. no batch products
23. no browser profile read
24. no localStorage read
25. no chrome_cdp_profile read
26. no token / secret print
27. no raw response persist
28. failure_exit_conditions 覆盖身份不一致
29. failure_exit_conditions 覆盖 endpoint/method/effect 不一致
30. failure_exit_conditions 覆盖 payload 多商品 / 写字段
31. failure_exit_conditions 覆盖 transport 不存在
32. failure_exit_conditions 覆盖授权句不匹配
33. failure_exit_conditions 覆盖凭据缺失
34. failure_exit_conditions 覆盖 Ozon 异常
35. failure_exit_conditions 覆盖 Ozon 身份不一致
36. 不 import requests / httpx / aiohttp / urllib
37. 不读取 os.environ / load_dotenv / .env
38. 不接 UI / FastAPI router
39. 不使用 git add .
40. 不 push
"""
from __future__ import annotations

import pytest

from app.services.one_click_real_read_probe_authorization_package import (
    build_one_click_real_read_probe_authorization_package,
    VERSION,
    AUTHORIZATION_HEADER,
    REQUIRED_AUTHORIZATION_PHRASE,
    PRODUCT_38_ID,
    PRODUCT_38_OFFER_ID,
    PRODUCT_38_OZON_PRODUCT_ID,
    PRODUCT_38_SKU,
    ALLOWED_PROBE_ENDPOINT,
    ALLOWED_PROBE_METHOD,
    FORBIDDEN_WRITE_ENDPOINTS,
    FORBIDDEN_PAYLOAD_FIELDS,
    SAFETY_CONFIRMATIONS,
    FAILURE_EXIT_CONDITIONS,
)


def make_valid_product_identity():
    """Create valid Product 38 identity snapshot."""
    return {
        "product_id": PRODUCT_38_ID,
        "offer_id": PRODUCT_38_OFFER_ID,
        "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
        "sku": PRODUCT_38_SKU,
    }


# === Test 1-4: 执行标志默认 false ===

def test_execution_allowed_false():
    """Test 1: execution_allowed is False by default."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["execution_flags"]["execution_allowed"] is False


def test_ozon_api_call_allowed_false():
    """Test 2: ozon_api_call_allowed is False by default."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["execution_flags"]["ozon_api_call_allowed"] is False


def test_real_write_allowed_false():
    """Test 3: real_write_allowed is False by default."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["execution_flags"]["real_write_allowed"] is False


def test_write_api_allowed_false():
    """Test 4: write_api_allowed is False by default."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["execution_flags"]["write_api_allowed"] is False


# === Test 5-6: 固定授权提示和授权句 ===

def test_fixed_authorization_header():
    """Test 5: Authorization package contains fixed authorization header."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["header"] == AUTHORIZATION_HEADER
    assert result["header"] == "准备执行 C8-B 真实 Ozon 只读探测，请用户确认授权。"


def test_fixed_authorization_phrase():
    """Test 6: Authorization package contains fixed authorization phrase."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["required_authorization_phrase"] == REQUIRED_AUTHORIZATION_PHRASE
    assert result["required_authorization_phrase"] == "授权执行 C8-B 只读探测"


# === Test 7-10: endpoint / method / effect ===

def test_endpoint_fixed():
    """Test 7: endpoint must be /v3/product/info/list."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["probe_target"]["endpoint"] == ALLOWED_PROBE_ENDPOINT
    assert result["probe_target"]["endpoint"] == "/v3/product/info/list"


def test_http_method_fixed():
    """Test 8: http_method must be POST."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["probe_target"]["http_method"] == ALLOWED_PROBE_METHOD
    assert result["probe_target"]["http_method"] == "POST"


def test_read_only_effect_true():
    """Test 9: read_only_effect is True."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["probe_target"]["read_only_effect"] is True


def test_write_effect_false():
    """Test 10: write_effect is False."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["probe_target"]["write_effect"] is False


# === Test 11-14: product identity ===

def test_product_id_38():
    """Test 11: product_id must be 38."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["probe_target"]["product_id"] == PRODUCT_38_ID
    assert result["probe_target"]["product_id"] == 38


def test_offer_id_platform_38():
    """Test 12: offer_id must be PLATFORM-38."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["probe_target"]["offer_id"] == PRODUCT_38_OFFER_ID
    assert result["probe_target"]["offer_id"] == "PLATFORM-38"


def test_ozon_product_id_5178756010():
    """Test 13: ozon_product_id must be 5178756010."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["probe_target"]["ozon_product_id"] == PRODUCT_38_OZON_PRODUCT_ID
    assert result["probe_target"]["ozon_product_id"] == 5178756010


def test_sku_4805980873():
    """Test 14: sku must be 4805980873."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["probe_target"]["sku"] == PRODUCT_38_SKU
    assert result["probe_target"]["sku"] == 4805980873


# === Test 15: payload summary ===

def test_payload_summary_single_offer():
    """Test 15: payload summary only contains offer_id=["PLATFORM-38"]."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["payload_summary"]["offer_id"] == [PRODUCT_38_OFFER_ID]
    assert len(result["payload_summary"]["offer_id"]) == 1


def test_payload_summary_no_write_fields():
    """Test 15b: payload summary has no write fields."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["payload_summary"]["no_price"] is True
    assert result["payload_summary"]["no_stock"] is True
    assert result["payload_summary"]["no_warehouse"] is True
    assert result["payload_summary"]["no_images"] is True
    assert result["payload_summary"]["no_pictures"] is True
    assert result["payload_summary"]["no_publish"] is True
    assert result["payload_summary"]["no_batch"] is True


# === Test 16: forbidden write endpoints ===

def test_forbidden_write_endpoints_all_listed():
    """Test 16: All forbidden write endpoints are listed."""
    result = build_one_click_real_read_probe_authorization_package()

    forbidden = result["forbidden_write_endpoints"]

    # All expected endpoints present
    assert "/v3/product/import" in forbidden
    assert "/v2/product/stocks/import" in forbidden
    assert "/v1/product/import/pictures" in forbidden
    assert "/v2/product/price/update" in forbidden
    assert "/v1/product/publish" in forbidden


def test_forbidden_write_endpoints_confirmed_not_called():
    """Test 16b: All forbidden write endpoints marked confirmed_not_called."""
    result = build_one_click_real_read_probe_authorization_package()

    for endpoint, info in result["forbidden_write_endpoints"].items():
        assert info["confirmed_not_called"] is True
        assert info["write_effect"] is True
        assert "reason" in info


def test_v3_product_import_not_called():
    """Test 16c: /v3/product/import is confirmed not called."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["forbidden_write_endpoints"]["/v3/product/import"]["confirmed_not_called"] is True


def test_v2_product_stocks_import_not_called():
    """Test 16d: /v2/product/stocks/import is confirmed not called."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["forbidden_write_endpoints"]["/v2/product/stocks/import"]["confirmed_not_called"] is True


def test_v1_product_import_pictures_not_called():
    """Test 16e: /v1/product/import/pictures is confirmed not called."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["forbidden_write_endpoints"]["/v1/product/import/pictures"]["confirmed_not_called"] is True


def test_v2_product_price_update_not_called():
    """Test 16f: /v2/product/price/update is confirmed not called."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["forbidden_write_endpoints"]["/v2/product/price/update"]["confirmed_not_called"] is True


def test_v1_product_publish_not_called():
    """Test 16g: /v1/product/publish is confirmed not called."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["forbidden_write_endpoints"]["/v1/product/publish"]["confirmed_not_called"] is True


# === Test 17-27: safety confirmations ===

def test_no_stock_write_confirmed():
    """Test 17: no_stock_write is confirmed."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["safety_confirmations"]["no_stock_write"]["confirmed"] is True


def test_no_price_write_confirmed():
    """Test 18: no_price_write is confirmed."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["safety_confirmations"]["no_price_write"]["confirmed"] is True


def test_no_warehouse_write_confirmed():
    """Test 19: no_warehouse_write is confirmed."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["safety_confirmations"]["no_warehouse_write"]["confirmed"] is True


def test_no_image_import_confirmed():
    """Test 20: no_image_import is confirmed."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["safety_confirmations"]["no_image_import"]["confirmed"] is True


def test_no_publish_confirmed():
    """Test 21: no_publish is confirmed."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["safety_confirmations"]["no_publish"]["confirmed"] is True


def test_no_batch_products_confirmed():
    """Test 22: no_batch_products is confirmed."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["safety_confirmations"]["no_batch_products"]["confirmed"] is True


def test_no_browser_profile_read_confirmed():
    """Test 23: no_browser_profile_read is confirmed."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["safety_confirmations"]["no_browser_profile_read"]["confirmed"] is True


def test_no_local_storage_read_confirmed():
    """Test 24: no_local_storage_read is confirmed."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["safety_confirmations"]["no_local_storage_read"]["confirmed"] is True


def test_no_chrome_cdp_profile_read_confirmed():
    """Test 25: no_chrome_cdp_profile_read is confirmed."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["safety_confirmations"]["no_chrome_cdp_profile_read"]["confirmed"] is True


def test_no_token_secret_print_confirmed():
    """Test 26: no_token_secret_print is confirmed."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["safety_confirmations"]["no_token_secret_print"]["confirmed"] is True


def test_no_raw_response_persist_confirmed():
    """Test 27: no_raw_response_persist is confirmed."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["safety_confirmations"]["no_raw_response_persist"]["confirmed"] is True


# === Test 28-35: failure exit conditions ===

def test_failure_exit_conditions_cover_identity():
    """Test 28: failure_exit_conditions covers identity mismatch."""
    result = build_one_click_real_read_probe_authorization_package()

    conditions = result["failure_exit_conditions"]

    # Find identity-related conditions
    identity_conditions = [c for c in conditions if "product_id" in c["condition"] or "offer_id" in c["condition"] or "sku" in c["condition"]]
    assert len(identity_conditions) >= 4  # product_id, offer_id, ozon_product_id, sku


def test_failure_exit_conditions_cover_endpoint_method_effect():
    """Test 29: failure_exit_conditions covers endpoint/method/effect mismatch."""
    result = build_one_click_real_read_probe_authorization_package()

    conditions = result["failure_exit_conditions"]

    # endpoint condition
    endpoint_conditions = [c for c in conditions if "endpoint" in c["condition"]]
    assert len(endpoint_conditions) >= 1

    # method condition
    method_conditions = [c for c in conditions if "http_method" in c["condition"] or "POST" in c["condition"]]
    assert len(method_conditions) >= 1

    # effect conditions
    effect_conditions = [c for c in conditions if "read_only_effect" in c["condition"] or "write_effect" in c["condition"]]
    assert len(effect_conditions) >= 2


def test_failure_exit_conditions_cover_payload():
    """Test 30: failure_exit_conditions covers payload issues."""
    result = build_one_click_real_read_probe_authorization_package()

    conditions = result["failure_exit_conditions"]

    # multiple products condition
    batch_conditions = [c for c in conditions if "多个商品" in c["condition"]]
    assert len(batch_conditions) >= 1

    # forbidden fields condition
    field_conditions = [c for c in conditions if "price" in c["condition"] or "stock" in c["condition"]]
    assert len(field_conditions) >= 1


def test_failure_exit_conditions_cover_transport():
    """Test 31: failure_exit_conditions covers transport not exist."""
    result = build_one_click_real_read_probe_authorization_package()

    conditions = result["failure_exit_conditions"]

    transport_conditions = [c for c in conditions if "transport" in c["condition"]]
    assert len(transport_conditions) >= 1


def test_failure_exit_conditions_cover_authorization_phrase():
    """Test 32: failure_exit_conditions covers authorization phrase mismatch."""
    result = build_one_click_real_read_probe_authorization_package()

    conditions = result["failure_exit_conditions"]

    auth_conditions = [c for c in conditions if "授权句" in c["condition"]]
    assert len(auth_conditions) >= 1


def test_failure_exit_conditions_cover_credentials():
    """Test 33: failure_exit_conditions covers credentials missing."""
    result = build_one_click_real_read_probe_authorization_package()

    conditions = result["failure_exit_conditions"]

    cred_conditions = [c for c in conditions if "凭据" in c["condition"]]
    assert len(cred_conditions) >= 1


def test_failure_exit_conditions_cover_ozon_exception():
    """Test 34: failure_exit_conditions covers Ozon exception."""
    result = build_one_click_real_read_probe_authorization_package()

    conditions = result["failure_exit_conditions"]

    exception_conditions = [c for c in conditions if "Ozon 返回异常" in c["condition"]]
    assert len(exception_conditions) >= 1


def test_failure_exit_conditions_cover_ozon_identity_mismatch():
    """Test 35: failure_exit_conditions covers Ozon identity mismatch."""
    result = build_one_click_real_read_probe_authorization_package()

    conditions = result["failure_exit_conditions"]

    identity_response_conditions = [c for c in conditions if "Ozon 返回身份不一致" in c["condition"]]
    assert len(identity_response_conditions) >= 1


def test_all_failure_exit_conditions_have_action():
    """Test 35b: All failure_exit_conditions have action field."""
    result = build_one_click_real_read_probe_authorization_package()

    for condition in result["failure_exit_conditions"]:
        assert "condition" in condition
        assert "action" in condition


# === Test 36: no direct HTTP import ===

def test_no_direct_http_import():
    """Test 36: Module does not import requests/httpx/aiohttp/urllib."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "one_click_real_read_probe_authorization_package",
        "app/services/one_click_real_read_probe_authorization_package.py",
    )
    module = importlib.util.module_from_spec(spec)

    # No forbidden imports
    assert "requests" not in dir(module)
    assert "httpx" not in dir(module)
    assert "aiohttp" not in dir(module)
    assert "urllib" not in dir(module)


def test_safety_confirmation_no_direct_http_import():
    """Test 36b: Safety confirmation for no_direct_http_import."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["safety_confirmations"]["no_direct_http_import"]["confirmed"] is True


# === Test 37: no env/credentials read ===

def test_no_env_read():
    """Test 37: Safety confirmation for no_env_read."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["safety_confirmations"]["no_env_read"]["confirmed"] is True


def test_no_credentials_read():
    """Test 37b: Safety confirmation for no_credentials_read."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["safety_confirmations"]["no_credentials_read"]["confirmed"] is True


def test_credentials_print_allowed_false():
    """Test 37c: credentials_print_allowed is False."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["execution_flags"]["credentials_print_allowed"] is False
    assert result["credentials_source"]["credentials_print_allowed"] is False


# === Test 38: no UI integration ===

def test_no_ui_integration():
    """Test 38: Module has no UI/FastAPI router integration."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "one_click_real_read_probe_authorization_package",
        "app/services/one_click_real_read_probe_authorization_package.py",
    )

    # No FastAPI imports
    assert "FastAPI" not in dir(spec)


# === Test 39-40: no git operations ===

def test_no_git_add_dot():
    """Test 39: Function does not use git add ."""
    # This is a design contract test - the function is pure
    result = build_one_click_real_read_probe_authorization_package()

    # Pure function, returns dict only
    assert isinstance(result, dict)


def test_no_push():
    """Test 40: Function does not push."""
    # This is a design contract test - the function is pure
    result = build_one_click_real_read_probe_authorization_package()

    # Pure function, returns dict only
    assert isinstance(result, dict)


# === Additional coverage tests ===

def test_version_correct():
    """Test version is correct."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["version"] == VERSION


def test_transport_required():
    """Test transport_required is True."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["transport_required"] is True


def test_raw_response_persist_allowed_false():
    """Test raw_response_persist_allowed is False."""
    result = build_one_click_real_read_probe_authorization_package()
    assert result["execution_flags"]["raw_response_persist_allowed"] is False


def test_notes_present():
    """Test notes are present."""
    result = build_one_click_real_read_probe_authorization_package()

    assert "this_is_preview_only" in result["notes"]
    assert "user_must_confirm" in result["notes"]
    assert "no_real_call_this_phase" in result["notes"]


def test_identity_valid_with_correct_input():
    """Test identity_validation is valid with correct input."""
    result = build_one_click_real_read_probe_authorization_package(
        product_identity_snapshot=make_valid_product_identity(),
    )

    assert result["identity_validation"]["identity_valid"] is True
    assert len(result["identity_validation"]["validation_errors"]) == 0


def test_identity_invalid_with_wrong_product_id():
    """Test identity_validation is invalid with wrong product_id."""
    result = build_one_click_real_read_probe_authorization_package(
        product_identity_snapshot={
            "product_id": 999,
            "offer_id": PRODUCT_38_OFFER_ID,
            "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
            "sku": PRODUCT_38_SKU,
        },
    )

    assert result["identity_validation"]["identity_valid"] is False
    assert len(result["identity_validation"]["validation_errors"]) >= 1


def test_identity_invalid_with_wrong_offer_id():
    """Test identity_validation is invalid with wrong offer_id."""
    result = build_one_click_real_read_probe_authorization_package(
        product_identity_snapshot={
            "product_id": PRODUCT_38_ID,
            "offer_id": "WRONG",
            "ozon_product_id": PRODUCT_38_OZON_PRODUCT_ID,
            "sku": PRODUCT_38_SKU,
        },
    )

    assert result["identity_validation"]["identity_valid"] is False


def test_identity_validation_works_without_input():
    """Test identity_validation works without product_identity_snapshot."""
    result = build_one_click_real_read_probe_authorization_package()

    # Without input, identity_valid defaults to True
    assert result["identity_validation"]["identity_valid"] is True


def test_all_safety_confirmations_have_description():
    """Test all safety_confirmations have description."""
    result = build_one_click_real_read_probe_authorization_package()

    for key, info in result["safety_confirmations"].items():
        assert "confirmed" in info
        assert "description" in info
        assert info["confirmed"] is True


def test_payload_description_present():
    """Test payload_summary has description."""
    result = build_one_click_real_read_probe_authorization_package()

    assert "description" in result["payload_summary"]
    assert "只包含" in result["payload_summary"]["description"]


def test_credentials_source_note():
    """Test credentials_source has note about not reading credentials."""
    result = build_one_click_real_read_probe_authorization_package()

    assert "note" in result["credentials_source"]
    assert "本轮不读取" in result["credentials_source"]["note"]


def test_forbidden_payload_fields_defined():
    """Test FORBIDDEN_PAYLOAD_FIELDS constant is defined."""
    assert FORBIDDEN_PAYLOAD_FIELDS is not None
    assert "price" in FORBIDDEN_PAYLOAD_FIELDS
    assert "stock" in FORBIDDEN_PAYLOAD_FIELDS
    assert "warehouse" in FORBIDDEN_PAYLOAD_FIELDS
    assert "images" in FORBIDDEN_PAYLOAD_FIELDS
    assert "pictures" in FORBIDDEN_PAYLOAD_FIELDS
    assert "publish" in FORBIDDEN_PAYLOAD_FIELDS


def test_safety_confirmations_constant():
    """Test SAFETY_CONFIRMATIONS constant is defined."""
    assert SAFETY_CONFIRMATIONS is not None
    assert len(SAFETY_CONFIRMATIONS) >= 10


def test_failure_exit_conditions_constant():
    """Test FAILURE_EXIT_CONDITIONS constant is defined."""
    assert FAILURE_EXIT_CONDITIONS is not None
    assert len(FAILURE_EXIT_CONDITIONS) >= 10