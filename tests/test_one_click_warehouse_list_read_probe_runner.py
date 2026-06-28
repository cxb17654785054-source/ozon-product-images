# -*- coding: utf-8 -*-
"""Tests for C9-H Warehouse List Read Probe Runner.

This test module validates:
1. Default runner must dry-run
2. --real mode must be blocked without real transport
3. Old authorization phrases blocked
4. Correct authorization passes but still blocked for real call
5. raw_response_persisted=False
6. credentials_printed=False
7. Safety flags all True
8. Product 38 visibility doesn't affect authorization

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
    RUNNER_STATUS_BLOCKED,
)


class TestRunnerDefaultMode:
    """Test default runner mode."""

    def test_default_mode_is_dry_run(self):
        """Test 1: Default runner must dry-run."""
        runner = build_warehouse_list_read_probe_runner()
        assert runner["mode"] == "dry_run"
        assert runner["real_call_allowed"] is False

    def test_real_mode_blocked_without_transport(self):
        """Test 10: --real mode must be blocked without real transport."""
        runner = build_warehouse_list_read_probe_runner(
            mode="real",
            authorize=True,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_available=False,
        )
        assert runner["real_call_allowed"] is False
        assert any("REAL_TRANSPORT_NOT_AVAILABLE" in r for r in runner["blocked_reasons"])

    def test_real_mode_blocked_even_with_authorization(self):
        """Test: Real mode blocked even with correct authorization."""
        runner = build_warehouse_list_read_probe_runner(
            mode="real",
            authorize=True,
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_available=False,
        )
        assert runner["real_call_allowed"] is False
        assert runner["runner_status"] == RUNNER_STATUS_BLOCKED

    def test_real_alone_blocked(self):
        """Test 2: --real alone must be blocked."""
        runner = build_warehouse_list_read_probe_runner(
            mode="real",
            authorize=False,
            authorization_phrase=None,
        )
        assert runner["real_call_allowed"] is False
        assert any("REAL_MODE_REQUIRES_AUTHORIZE_FLAG" in r for r in runner["blocked_reasons"])

    def test_authorize_alone_blocked(self):
        """Test 3: --authorize alone must be blocked."""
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
        """Test: Correct authorization phrase passes."""
        runner = build_warehouse_list_read_probe_runner(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert runner["authorization_status"] == "AUTHORIZED"
        assert runner["runner_status"] == RUNNER_STATUS_AUTHORIZATION_PASSED_READ_ONLY_READY

    def test_missing_authorization_waiting(self):
        """Test: Missing authorization phrase triggers waiting."""
        runner = build_warehouse_list_read_probe_runner(
            authorization_phrase=None,
        )
        assert runner["authorization_status"] == "BLOCKED"
        assert runner["runner_status"] == RUNNER_STATUS_WAITING_FOR_AUTHORIZATION

    def test_old_phrase_c9b_blocked(self):
        """Test 5: Old C9-B authorization phrase blocked."""
        runner = build_warehouse_list_read_probe_runner(
            authorization_phrase="授权执行 C9-B Product 38 stock=1 真实库存写入",
        )
        assert runner["authorization_status"] == "FORBIDDEN_OLD"
        assert runner["runner_status"] == RUNNER_STATUS_AUTHORIZATION_PHRASE_FORBIDDEN_OLD

    def test_old_phrase_c8c4_blocked(self):
        """Test 5: Old C8-C.4 authorization phrase blocked."""
        runner = build_warehouse_list_read_probe_runner(
            authorization_phrase="授权执行 C8-C.4 offer_id 只读探测",
        )
        assert runner["authorization_status"] == "FORBIDDEN_OLD"
        assert runner["runner_status"] == RUNNER_STATUS_AUTHORIZATION_PHRASE_FORBIDDEN_OLD

    def test_old_phrase_c8c1_blocked(self):
        """Test 5: Old C8-C.1 authorization phrase blocked."""
        runner = build_warehouse_list_read_probe_runner(
            authorization_phrase="授权执行 C8-C.1 product_id 只读探测",
        )
        assert runner["authorization_status"] == "FORBIDDEN_OLD"
        assert runner["runner_status"] == RUNNER_STATUS_AUTHORIZATION_PHRASE_FORBIDDEN_OLD

    def test_mismatch_authorization_blocked(self):
        """Test 4: Correct authorization phrase missing must be blocked."""
        runner = build_warehouse_list_read_probe_runner(
            authorization_phrase="wrong phrase",
        )
        assert runner["authorization_status"] == "MISMATCH"
        assert runner["runner_status"] == RUNNER_STATUS_AUTHORIZATION_PHRASE_MISMATCH

    def test_real_mode_with_wrong_phrase_blocked(self):
        """Test 4: Correct authorization phrase missing in real mode blocked."""
        runner = build_warehouse_list_read_probe_runner(
            mode="real",
            authorize=True,
            authorization_phrase="wrong phrase",
            real_transport_available=True,
        )
        # Runner is blocked, and authorization_status shows mismatch
        assert runner["authorization_status"] == "MISMATCH"
        assert "AUTHORIZATION_PHRASE_MISMATCH" in str(runner["blocked_reasons"])


class TestSafetyFlags:
    """Test safety flags."""

    def test_raw_response_not_persisted(self):
        """Test 11: raw_response_persisted=False."""
        runner = build_warehouse_list_read_probe_runner()
        assert runner["raw_response_persisted"] is False

    def test_credentials_not_printed(self):
        """Test 12: credentials_printed=False."""
        runner = build_warehouse_list_read_probe_runner()
        assert runner["credentials_printed"] is False

    def test_real_call_allowed_false(self):
        """Test: real_call_allowed=False (skeleton phase)."""
        runner = build_warehouse_list_read_probe_runner()
        assert runner["real_call_allowed"] is False

    def test_write_call_allowed_false(self):
        """Test: write_call_allowed=False (always)."""
        runner = build_warehouse_list_read_probe_runner()
        assert runner["write_call_allowed"] is False

    def test_all_safety_flags_true(self):
        """Test 7: Safety flags all True."""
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

    def test_corrupted_runner_fails_safety(self):
        """Test: Corrupted runner fails safety validation."""
        runner = build_warehouse_list_read_probe_runner()
        runner["real_call_allowed"] = True  # Corrupt
        result = validate_runner_safety(runner)
        assert result["valid"] is False
        assert "real_call_allowed must be False" in result["errors"]

    def test_write_allowed_fails_safety(self):
        """Test: write_call_allowed=True fails safety."""
        runner = build_warehouse_list_read_probe_runner()
        runner["write_call_allowed"] = True  # Corrupt
        result = validate_runner_safety(runner)
        assert result["valid"] is False
        assert "write_call_allowed must be False" in result["errors"]


class TestIsRunnerReadyForRealCall:
    """Test is_runner_ready_for_real_call function."""

    def test_runner_not_ready_in_skeleton_phase(self):
        """Test: Runner is never ready for real call in skeleton phase."""
        runner = build_warehouse_list_read_probe_runner(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        # Even with correct authorization, skeleton phase blocks real call
        assert is_runner_ready_for_real_call(runner) is False


class TestProduct38Visibility:
    """Test Product 38 visibility doesn't affect authorization."""

    def test_product_38_visible_true_no_effect(self):
        """Test 19: Product 38 visible=True doesn't affect authorization."""
        runner = build_warehouse_list_read_probe_runner(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            product_38_visible_by_api=True,
        )
        assert runner["authorization_status"] == "AUTHORIZED"
        # Still blocked for real call in skeleton phase
        assert runner["real_call_allowed"] is False

    def test_product_38_visible_false_no_effect(self):
        """Test 19: Product 38 visible=False doesn't affect authorization."""
        runner = build_warehouse_list_read_probe_runner(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            product_38_visible_by_api=False,
        )
        assert runner["authorization_status"] == "AUTHORIZED"
        # Authorization passes regardless of Product 38 visibility

    def test_product_38_visible_none_no_effect(self):
        """Test 19: Product 38 visible=None doesn't affect authorization."""
        runner = build_warehouse_list_read_probe_runner(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            product_38_visible_by_api=None,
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
        assert runner["runner_status"] == RUNNER_STATUS_AUTHORIZATION_PASSED_READ_ONLY_READY

    def test_forbidden_endpoint_blocked(self):
        """Test: Forbidden endpoint blocked."""
        runner = build_warehouse_list_read_probe_runner(
            endpoint="/v2/products/stocks",  # Forbidden
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert runner["runner_status"] == RUNNER_STATUS_BLOCKED
        assert any("ENDPOINT_IS_FORBIDDEN_WRITE" in r for r in runner["blocked_reasons"])

    def test_other_endpoint_blocked(self):
        """Test: Other endpoint blocked."""
        runner = build_warehouse_list_read_probe_runner(
            endpoint="/v3/product/info/list",  # Not allowed for warehouse list
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert runner["runner_status"] == RUNNER_STATUS_BLOCKED
        assert any("ENDPOINT_NOT_ALLOWED" in r for r in runner["blocked_reasons"])


class TestMethodValidation:
    """Test HTTP method validation."""

    def test_post_method_passes(self):
        """Test 2: POST method passes."""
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
        """Test 3: Empty payload {} passes."""
        runner = build_warehouse_list_read_probe_runner(
            payload={},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert runner["payload"] == {}
        # Payload passes but runner may be blocked for other reasons

    def test_payload_with_stock_blocked(self):
        """Test 4: Payload with stock blocked."""
        runner = build_warehouse_list_read_probe_runner(
            payload={"stock": 1},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert runner["runner_status"] == RUNNER_STATUS_BLOCKED
        assert any("PAYLOAD_HAS_FORBIDDEN_FIELD" in r for r in runner["blocked_reasons"])

    def test_payload_with_offer_id_blocked(self):
        """Test 4: Payload with offer_id blocked."""
        runner = build_warehouse_list_read_probe_runner(
            payload={"offer_id": "PLATFORM-38"},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert runner["runner_status"] == RUNNER_STATUS_BLOCKED

    def test_payload_with_product_id_blocked(self):
        """Test 4: Payload with product_id blocked."""
        runner = build_warehouse_list_read_probe_runner(
            payload={"product_id": [5178756010]},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert runner["runner_status"] == RUNNER_STATUS_BLOCKED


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

    def test_real_mode_with_authorize_and_transport_ready(self):
        """Test 6: Correct authorization allows /v2/warehouse/list single read-only call."""
        runner = build_warehouse_list_read_probe_runner(
            mode="real",
            authorize=True,
            endpoint=ALLOWED_ENDPOINT,
            method=ALLOWED_METHOD,
            payload={},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_available=True,
        )
        # With all three flags set, should be ready
        assert runner["runner_status"] == RUNNER_STATUS_AUTHORIZATION_PASSED_READ_ONLY_READY
        assert runner["final_decision"] == "READY_FOR_REAL_READ_ONLY_CALL"

    def test_real_mode_blocked_without_authorize(self):
        """Test: Real mode final_decision is blocked without authorize flag."""
        runner = build_warehouse_list_read_probe_runner(
            mode="real",
            authorize=False,
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            real_transport_available=True,
        )
        assert "BLOCKED" in runner["final_decision"]
        assert any("REAL_MODE_REQUIRES_AUTHORIZE_FLAG" in r for r in runner["blocked_reasons"])

    def test_waiting_for_authorization_final_decision(self):
        """Test: Missing authorization final_decision is blocked."""
        runner = build_warehouse_list_read_probe_runner(
            authorization_phrase=None,
        )
        assert "WAIT_FOR_EXPLICIT" in runner["next_step"]


class TestRunnerVersion:
    """Test runner version."""

    def test_runner_version(self):
        """Test: Runner version is correct."""
        runner = build_warehouse_list_read_probe_runner()
        assert runner["version"] == VERSION
        assert VERSION == "one_click_warehouse_list_read_probe_runner_v1"