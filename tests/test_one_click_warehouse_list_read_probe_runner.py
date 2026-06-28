# -*- coding: utf-8 -*-
"""Tests for C9-H.2 Preflight: Warehouse List Read Probe Runner with Transport Callable.

This test module validates:
1. Default runner must dry-run
2. --real mode must be blocked without real transport callable
3. Old authorization phrases blocked
4. Correct authorization passes but blocked without transport callable
5. With transport callable + authorization, mock transport executed
6. raw_response_persisted=False
7. credentials_printed=False
8. Safety flags all True
9. Transport states: skeleton_ready=true, network_connected=false/true, actual_call_made=false
10. Product 38 visibility doesn't affect authorization
11. Runner status WAITING_FOR_REAL_TRANSPORT when no transport callable
12. Runner status TRANSPORT_EXECUTED_MOCK when mock executed

SAFETY: This test module does NOT:
- Call real Ozon API
- Read credentials
- Write to any endpoint
"""
import pytest

from app.services.one_click_warehouse_list_read_probe_runner import (
    VERSION,
    REQUIRED_AUTHORIZATION_PHRASE,
    FORBIDDEN_AUTHORIZATION_PHRASES,
    FORBIDDEN_WRITE_ENDPOINTS,
    ALLOWED_ENDPOINT,
    ALLOWED_METHOD,
    build_warehouse_list_read_probe_runner,
    validate_runner_safety,
    is_runner_ready_for_real_call,
    RUNNER_STATUS_WAITING_FOR_AUTHORIZATION,
    RUNNER_STATUS_AUTHORIZATION_PHRASE_FORBIDDEN_OLD,
    RUNNER_STATUS_AUTHORIZATION_PHRASE_MISMATCH,
    RUNNER_STATUS_AUTHORIZATION_PASSED_READ_ONLY_READY,
    RUNNER_STATUS_WAITING_FOR_REAL_TRANSPORT,
    RUNNER_STATUS_TRANSPORT_EXECUTED_MOCK,
    RUNNER_STATUS_TRANSPORT_EXECUTED_REAL,
    RUNNER_STATUS_BLOCKED,
    RUNNER_STATUS_BLOCKED_OZON_API_NOT_CONFIGURED,
)


def mock_transport_callable():
    """Mock transport callable that returns a fake probe result."""
    return {
        "probe_status": "SUCCESS",
        "warehouse_count": 3,
        "warehouses": [
            {"warehouse_id": 1000000000000, "name": "Mock Warehouse 0", "status": "ACTIVE"},
            {"warehouse_id": 1000000000001, "name": "Mock Warehouse 1", "status": "ACTIVE"},
            {"warehouse_id": 1000000000002, "name": "Mock Warehouse 2", "status": "ACTIVE"},
        ],
        "stock_write_allowed": False,
        "raw_response_persisted": False,
        "credentials_printed": False,
    }


class TestRunnerDefaultMode:
    """Test default runner mode."""

    def test_default_mode_is_dry_run(self):
        """Test 1: Default runner must dry-run."""
        runner = build_warehouse_list_read_probe_runner()
        assert runner["mode"] == "dry_run"
        assert runner["real_call_allowed"] is False

    def test_real_mode_blocked_without_transport_callable(self):
        """Test 2: --real mode must be blocked without transport callable."""
        runner = build_warehouse_list_read_probe_runner(
            mode="real",
            authorize=True,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_callable=None,
        )
        assert runner["real_call_allowed"] is False
        assert runner["runner_status"] == RUNNER_STATUS_WAITING_FOR_REAL_TRANSPORT
        assert any("REAL_TRANSPORT_CALLABLE_REQUIRED" in r for r in runner["blocked_reasons"])

    def test_real_mode_with_transport_callable_executes_mock(self):
        """Test 3: --real mode with transport callable executes mock."""
        runner = build_warehouse_list_read_probe_runner(
            mode="real",
            authorize=True,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_callable=mock_transport_callable,
        )
        assert runner["runner_status"] == RUNNER_STATUS_TRANSPORT_EXECUTED_MOCK
        assert runner["probe_result"] is not None
        assert runner["probe_result"]["warehouse_count"] == 3

    def test_real_alone_blocked(self):
        """Test 4: --real alone must be blocked."""
        runner = build_warehouse_list_read_probe_runner(
            mode="real",
            authorize=False,
            authorization_phrase=None,
        )
        assert runner["real_call_allowed"] is False
        assert any("REAL_MODE_REQUIRES_AUTHORIZE_FLAG" in r for r in runner["blocked_reasons"])

    def test_authorize_alone_blocked(self):
        """Test 5: --authorize alone must be blocked."""
        runner = build_warehouse_list_read_probe_runner(
            mode="dry_run",
            authorize=True,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        # Even with authorize=True, dry_run mode doesn't trigger real call
        assert runner["real_call_allowed"] is False
        assert runner["mode"] == "dry_run"


class TestAuthorizationPhrase:
    """Test authorization phrase validation."""

    def test_correct_authorization_passes(self):
        """Test 6: Correct authorization phrase passes."""
        runner = build_warehouse_list_read_probe_runner(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert runner["authorization_status"] == "AUTHORIZED"
        assert runner["runner_status"] == RUNNER_STATUS_AUTHORIZATION_PASSED_READ_ONLY_READY

    def test_missing_authorization_waiting(self):
        """Test 7: Missing authorization phrase triggers waiting."""
        runner = build_warehouse_list_read_probe_runner(
            authorization_phrase=None,
        )
        assert runner["authorization_status"] == "BLOCKED"
        assert runner["runner_status"] == RUNNER_STATUS_WAITING_FOR_AUTHORIZATION

    def test_old_phrase_c9b_blocked(self):
        """Test 8: Old C9-B authorization phrase blocked."""
        runner = build_warehouse_list_read_probe_runner(
            authorization_phrase="授权执行 C9-B Product 38 stock=1 真实库存写入",
        )
        assert runner["authorization_status"] == "FORBIDDEN_OLD"
        assert runner["runner_status"] == RUNNER_STATUS_AUTHORIZATION_PHRASE_FORBIDDEN_OLD

    def test_old_phrase_c8c4_blocked(self):
        """Test 8: Old C8-C.4 authorization phrase blocked."""
        runner = build_warehouse_list_read_probe_runner(
            authorization_phrase="授权执行 C8-C.4 offer_id 只读探测",
        )
        assert runner["authorization_status"] == "FORBIDDEN_OLD"
        assert runner["runner_status"] == RUNNER_STATUS_AUTHORIZATION_PHRASE_FORBIDDEN_OLD

    def test_old_phrase_c8c1_blocked(self):
        """Test 8: Old C8-C.1 authorization phrase blocked."""
        runner = build_warehouse_list_read_probe_runner(
            authorization_phrase="授权执行 C8-C.1 product_id 只读探测",
        )
        assert runner["authorization_status"] == "FORBIDDEN_OLD"
        assert runner["runner_status"] == RUNNER_STATUS_AUTHORIZATION_PHRASE_FORBIDDEN_OLD

    def test_mismatch_authorization_blocked(self):
        """Test 9: Wrong authorization phrase blocked."""
        runner = build_warehouse_list_read_probe_runner(
            authorization_phrase="wrong phrase",
        )
        assert runner["authorization_status"] == "MISMATCH"
        assert runner["runner_status"] == RUNNER_STATUS_AUTHORIZATION_PHRASE_MISMATCH


class TestTransportStates:
    """Test transport states."""

    def test_skeleton_ready_always_true(self):
        """Test 10: real_transport_skeleton_ready is always True."""
        runner = build_warehouse_list_read_probe_runner()
        assert runner["transport_states"]["real_transport_skeleton_ready"] is True

    def test_network_connected_false_without_callable(self):
        """Test 11: real_network_transport_connected is False without callable."""
        runner = build_warehouse_list_read_probe_runner()
        assert runner["transport_states"]["real_network_transport_connected"] is False

    def test_network_connected_true_with_callable(self):
        """Test 12: real_network_transport_connected is True with callable."""
        runner = build_warehouse_list_read_probe_runner(
            real_transport_callable=mock_transport_callable,
        )
        assert runner["transport_states"]["real_network_transport_connected"] is True

    def test_actual_ozon_call_made_always_false(self):
        """Test 13: actual_ozon_call_made is always False (C9-H.2 mock)."""
        runner = build_warehouse_list_read_probe_runner(
            mode="real",
            authorize=True,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_callable=mock_transport_callable,
        )
        # Even after mock execution, actual_ozon_call_made is False
        assert runner["transport_states"]["actual_ozon_call_made"] is False

    def test_requires_c9_h_2_authorization_when_waiting(self):
        """Test 14: requires_user_c9_h_2_authorization when waiting for transport."""
        runner = build_warehouse_list_read_probe_runner(
            mode="real",
            authorize=True,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_callable=None,
        )
        assert runner["transport_states"]["requires_user_c9_h_2_authorization"] is True


class TestSafetyFlags:
    """Test safety flags."""

    def test_raw_response_not_persisted(self):
        """Test 15: raw_response_persisted=False."""
        runner = build_warehouse_list_read_probe_runner()
        assert runner["raw_response_persisted"] is False

    def test_credentials_not_printed(self):
        """Test 16: credentials_printed=False."""
        runner = build_warehouse_list_read_probe_runner()
        assert runner["credentials_printed"] is False

    def test_write_call_allowed_false(self):
        """Test: write_call_allowed=False (always)."""
        runner = build_warehouse_list_read_probe_runner()
        assert runner["write_call_allowed"] is False

    def test_all_safety_flags_true(self):
        """Test 17: Safety flags all True."""
        runner = build_warehouse_list_read_probe_runner()
        safety = runner["safety"]
        assert safety["no_ozon_api_call"] is True
        assert safety["no_stock_write"] is True
        assert safety["no_price_write"] is True
        assert safety["no_image_import"] is True
        assert safety["no_publish"] is True
        assert safety["no_warehouse_write"] is True
        assert safety["no_credentials_print"] is True


class TestValidateRunnerSafety:
    """Test validate_runner_safety function."""

    def test_valid_runner_safety(self):
        """Test: Valid runner passes safety validation."""
        runner = build_warehouse_list_read_probe_runner()
        result = validate_runner_safety(runner)
        assert result["valid"] is True
        assert len(result["errors"]) == 0

    def test_write_allowed_fails_safety(self):
        """Test: write_call_allowed=True fails safety."""
        runner = build_warehouse_list_read_probe_runner()
        runner["write_call_allowed"] = True  # Corrupt
        result = validate_runner_safety(runner)
        assert result["valid"] is False
        assert "write_call_allowed must be False" in result["errors"]


class TestIsRunnerReadyForRealCall:
    """Test is_runner_ready_for_real_call function."""

    def test_runner_not_ready_after_mock_execution(self):
        """Test: Runner NOT ready after mock transport executed (need real Ozon call)."""
        runner = build_warehouse_list_read_probe_runner(
            mode="real",
            authorize=True,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_callable=mock_transport_callable,
        )
        # Mock execution does NOT make runner ready for real call
        assert is_runner_ready_for_real_call(runner) is False
        assert runner["runner_status"] == RUNNER_STATUS_TRANSPORT_EXECUTED_MOCK

    def test_runner_ready_after_real_execution(self):
        """Test: Runner ready only after REAL Ozon call executed."""
        # Simulate real Ozon call by returning probe_result with actual_ozon_call_made=True
        def real_transport_callable():
            from app.services.one_click_warehouse_list_read_probe_real_transport import (
                build_mock_warehouse_list_response,
                WarehouseListReadProbeResult,
            )
            response = build_mock_warehouse_list_response(warehouse_count=1)
            # Simulate real call
            parser = WarehouseListReadProbeResult(response, is_mock=False, actual_ozon_call_made=True)
            return parser.parse()

        runner = build_warehouse_list_read_probe_runner(
            mode="real",
            authorize=True,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_callable=real_transport_callable,
        )
        # Only REAL execution makes runner ready
        assert is_runner_ready_for_real_call(runner) is True
        assert runner["runner_status"] == RUNNER_STATUS_TRANSPORT_EXECUTED_REAL


class TestProduct38Visibility:
    """Test Product 38 visibility doesn't affect authorization."""

    def test_product_38_visible_true_no_effect(self):
        """Test 18: Product 38 visible=True doesn't affect authorization."""
        runner = build_warehouse_list_read_probe_runner(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            product_38_visible_by_api=True,
        )
        assert runner["authorization_status"] == "AUTHORIZED"
        assert runner["real_call_allowed"] is False

    def test_product_38_visible_false_no_effect(self):
        """Test 18: Product 38 visible=False doesn't affect authorization."""
        runner = build_warehouse_list_read_probe_runner(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            product_38_visible_by_api=False,
        )
        assert runner["authorization_status"] == "AUTHORIZED"


class TestEndpointValidation:
    """Test endpoint validation."""

    def test_allowed_endpoint_passes(self):
        """Test: Allowed endpoint passes."""
        runner = build_warehouse_list_read_probe_runner(
            endpoint=ALLOWED_ENDPOINT,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert runner["endpoint"] == ALLOWED_ENDPOINT

    def test_forbidden_endpoint_blocked(self):
        """Test: Forbidden endpoint blocked."""
        runner = build_warehouse_list_read_probe_runner(
            endpoint="/v2/products/stocks",  # Forbidden
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert runner["runner_status"] == RUNNER_STATUS_BLOCKED
        assert any("ENDPOINT_IS_FORBIDDEN_WRITE" in r for r in runner["blocked_reasons"])


class TestMethodValidation:
    """Test HTTP method validation."""

    def test_post_method_passes(self):
        """Test: POST method passes."""
        runner = build_warehouse_list_read_probe_runner(
            method="POST",
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert runner["method"] == "POST"

    def test_get_method_blocked(self):
        """Test: GET method blocked."""
        runner = build_warehouse_list_read_probe_runner(
            method="GET",
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert runner["runner_status"] == RUNNER_STATUS_BLOCKED
        assert any("METHOD_NOT_ALLOWED" in r for r in runner["blocked_reasons"])


class TestPayloadValidation:
    """Test payload validation."""

    def test_empty_payload_passes(self):
        """Test: Empty payload {} passes."""
        runner = build_warehouse_list_read_probe_runner(
            payload={},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert runner["payload"] == {}

    def test_payload_with_stock_blocked(self):
        """Test: Payload with stock blocked."""
        runner = build_warehouse_list_read_probe_runner(
            payload={"stock": 1},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert runner["runner_status"] == RUNNER_STATUS_BLOCKED
        assert any("PAYLOAD_HAS_FORBIDDEN_FIELD" in r for r in runner["blocked_reasons"])


class TestFinalDecision:
    """Test final decision."""

    def test_dry_run_waiting_for_probe(self):
        """Test: Dry-run with correct auth has final_decision WAITING_FOR_AUTHORIZED_READ_ONLY_PROBE."""
        runner = build_warehouse_list_read_probe_runner(
            mode="dry_run",
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert runner["final_decision"] == "WAITING_FOR_AUTHORIZED_READ_ONLY_PROBE"

    def test_real_mode_without_transport_blocked(self):
        """Test: Real mode without transport callable is blocked."""
        runner = build_warehouse_list_read_probe_runner(
            mode="real",
            authorize=True,
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_callable=None,
        )
        assert runner["final_decision"] == "BLOCKED_WAITING_FOR_REAL_TRANSPORT_WIRING"
        assert runner["runner_status"] == RUNNER_STATUS_WAITING_FOR_REAL_TRANSPORT

    def test_real_mode_with_transport_mock_executed(self):
        """Test: Real mode with transport callable executes mock."""
        runner = build_warehouse_list_read_probe_runner(
            mode="real",
            authorize=True,
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_callable=mock_transport_callable,
        )
        assert runner["runner_status"] == RUNNER_STATUS_TRANSPORT_EXECUTED_MOCK
        assert runner["final_decision"] == "MOCK_TRANSPORT_EXECUTED_SUCCESSFULLY"
        assert runner["probe_result"]["warehouse_count"] == 3


class TestRunnerVersion:
    """Test runner version."""

    def test_runner_version(self):
        """Test: Runner version is correct."""
        runner = build_warehouse_list_read_probe_runner()
        assert runner["version"] == VERSION
        assert VERSION == "one_click_warehouse_list_read_probe_runner_v3_c9_h_2_1"