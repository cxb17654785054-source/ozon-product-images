# -*- coding: utf-8 -*-
"""Tests for C9-K.2: realFBS stocks-by-warehouse probe runner (DRY RUN ONLY).

C9-K.3: Extended tests for real transport callable injection.

This test module validates:
1. actual_ozon_call_made=false
2. stock_write_allowed=false
3. credentials_read=false
4. raw_response_persisted=false
5. ozon_api_client_imported=false
6. ozon_api_client_instantiated=false
7. mode=dry_run_only or real_transport_mock
8. simulated_response has simulated=True
9. transport_ready validation works
10. runner safety validation works
11. mock transport injection works (C9-K.3)
12. warehouse_id_evidence not REAL_OZON_RESPONSE when actual_ozon_call_made=false

SAFETY: This test module does NOT:
- Call real Ozon API
- Import OzonAPIClient
- Read credentials
- Write to any endpoint
"""
import pytest

from app.services.one_click_realfbs_stocks_by_warehouse_probe_runner import (
    VERSION,
    run_stocks_by_warehouse_fbs_probe_dry_run,
    validate_runner_safety,
    get_runner_version,
)
from app.services.one_click_realfbs_stocks_by_warehouse_probe_transport import (
    build_stocks_by_warehouse_fbs_probe_transport,
    REQUIRED_AUTHORIZATION_PHRASE,
    build_product_38_anchor_payload,
)
from app.services.one_click_realfbs_stocks_by_warehouse_real_transport import (
    REQUIRED_AUTHORIZATION_PHRASE as REQUIRED_AUTHORIZATION_PHRASE_C9K3,
)


class TestActualOzonCallMadeFalse:
    """Test 1: actual_ozon_call_made=false."""

    def test_actual_ozon_call_made_false(self):
        """Test: actual_ozon_call_made is False."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        assert result["actual_ozon_call_made"] is False

    def test_safety_no_ozon_api_call(self):
        """Test: safety.no_ozon_api_call=True."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        assert result["safety"]["no_ozon_api_call"] is True


class TestStockWriteAllowedFalse:
    """Test 2: stock_write_allowed=false."""

    def test_stock_write_allowed_false(self):
        """Test: stock_write_allowed is False."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        assert result["stock_write_allowed"] is False


class TestCredentialsReadFalse:
    """Test 3: credentials_read=false."""

    def test_credentials_read_false(self):
        """Test: credentials_read is False."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        assert result["credentials_read"] is False

    def test_safety_no_token_secret_read(self):
        """Test: safety.no_token_secret_read=True."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        assert result["safety"]["no_token_secret_read"] is True


class TestRawResponsePersistedFalse:
    """Test 4: raw_response_persisted=false."""

    def test_raw_response_persisted_false(self):
        """Test: raw_response_persisted is False."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        assert result["raw_response_persisted"] is False


class TestOzonApiClientImportedFalse:
    """Test 5: ozon_api_client_imported=false."""

    def test_ozon_api_client_imported_false(self):
        """Test: ozon_api_client_imported is False."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        assert result["ozon_api_client_imported"] is False

    def test_safety_no_ozon_api_client_import(self):
        """Test: safety.no_ozon_api_client_import=True."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        assert result["safety"]["no_ozon_api_client_import"] is True


class TestOzonApiClientInstantiatedFalse:
    """Test 6: ozon_api_client_instantiated=false."""

    def test_ozon_api_client_instantiated_false(self):
        """Test: ozon_api_client_instantiated is False."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        assert result["ozon_api_client_instantiated"] is False


class TestModeDryRunOnly:
    """Test 7: mode=dry_run_only."""

    def test_mode_dry_run_only(self):
        """Test: mode is dry_run_only."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        assert result["mode"] == "dry_run_only"

    def test_semantic_rules_dry_run_only(self):
        """Test: semantic_rules.dry_run_only=True."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        assert result["semantic_rules"]["dry_run_only"] is True


class TestSimulatedResponseHasSimulatedFlag:
    """Test 8: simulated_response has simulated=True."""

    def test_simulated_response_has_simulated_true(self):
        """Test: simulated_response has simulated=True."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        assert result["simulated_response"]["simulated"] is True

    def test_simulated_response_has_note(self):
        """Test: simulated_response has note explaining it's simulated."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        assert "NOT real Ozon API response" in result["simulated_response"]["note"]


class TestTransportReadyValidation:
    """Test 9: transport_ready validation works."""

    def test_transport_ready_with_correct_auth(self):
        """Test: transport_ready=True with correct authorization."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        assert result["transport_ready"] is True

    def test_transport_not_ready_without_auth(self):
        """Test: transport_ready=False without authorization."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run(
            authorization_phrase=None,
        )
        assert result["transport_ready"] is False

    def test_transport_not_ready_with_forbidden_payload(self):
        """Test: transport_ready=False with forbidden payload."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            payload={"stock": 1},
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
        )
        result = run_stocks_by_warehouse_fbs_probe_dry_run(
            transport_contract=transport,
        )
        assert result["transport_ready"] is False


class TestRunnerSafetyValidation:
    """Test 10: runner safety validation works."""

    def test_valid_runner_safety(self):
        """Test: Valid runner passes safety validation."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        validation = validate_runner_safety(result)
        assert validation["valid"] is True
        assert len(validation["errors"]) == 0

    def test_actual_ozon_call_made_true_fails_safety(self):
        """Test: actual_ozon_call_made=True fails safety."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        result["actual_ozon_call_made"] = True  # Corrupt
        validation = validate_runner_safety(result)
        assert validation["valid"] is False
        assert "actual_ozon_call_made must be False" in validation["errors"]

    def test_stock_write_allowed_true_fails_safety(self):
        """Test: stock_write_allowed=True fails safety."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        result["stock_write_allowed"] = True  # Corrupt
        validation = validate_runner_safety(result)
        assert validation["valid"] is False
        assert "stock_write_allowed must be False" in validation["errors"]

    def test_credentials_read_true_fails_safety(self):
        """Test: credentials_read=True fails safety."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        result["credentials_read"] = True  # Corrupt
        validation = validate_runner_safety(result)
        assert validation["valid"] is False
        assert "credentials_read must be False" in validation["errors"]

    def test_ozon_api_client_imported_true_fails_safety(self):
        """Test: ozon_api_client_imported=True fails safety."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        result["ozon_api_client_imported"] = True  # Corrupt
        validation = validate_runner_safety(result)
        assert validation["valid"] is False
        assert "ozon_api_client_imported must be False" in validation["errors"]

    def test_mode_not_dry_run_fails_safety(self):
        """Test: mode not dry_run_only or real_transport_mock fails safety."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        result["mode"] = "real_call"  # Corrupt
        validation = validate_runner_safety(result)
        assert validation["valid"] is False
        assert "mode must be dry_run_only or real_transport_mock" in validation["errors"]

    def test_simulated_response_missing_simulated_fails_safety(self):
        """Test: simulated_response missing simulated=True fails safety."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        result["simulated_response"]["simulated"] = False  # Corrupt
        validation = validate_runner_safety(result)
        assert validation["valid"] is False
        assert "simulated_response must have simulated=True" in validation["errors"]

    def test_warehouse_id_evidence_real_when_actual_false_fails_safety(self):
        """Test: warehouse_id_evidence=REAL_OZON_RESPONSE when actual_ozon_call_made=False fails."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        result["warehouse_id_evidence"] = "REAL_OZON_RESPONSE"  # Corrupt
        validation = validate_runner_safety(result)
        assert validation["valid"] is False
        assert "warehouse_id_evidence cannot be REAL_OZON_RESPONSE when actual_ozon_call_made=False" in validation["errors"]


class TestRunnerVersion:
    """Test runner version."""

    def test_runner_version(self):
        """Test: Runner version is v1."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        assert result["version"] == VERSION
        assert VERSION == "one_click_realfbs_stocks_by_warehouse_probe_runner_v1"

    def test_get_runner_version(self):
        """Test: get_runner_version returns correct version."""
        version = get_runner_version()
        assert version == VERSION


class TestRunnerDoesNotImportOzonApiClient:
    """Test: Runner module does not import OzonAPIClient."""

    def test_runner_module_does_not_import_ozon_api_client(self):
        """Test: Runner module does not import OzonAPIClient."""
        import app.services.one_click_realfbs_stocks_by_warehouse_probe_runner as runner_module
        assert not hasattr(runner_module, "OzonAPIClient")


class TestTransportContractIncluded:
    """Test: Transport contract is included in result."""

    def test_transport_contract_included(self):
        """Test: transport_contract is included in result."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        assert "transport_contract" in result
        assert isinstance(result["transport_contract"], dict)

    def test_transport_contract_matches_input(self):
        """Test: transport_contract matches input transport."""
        transport = build_stocks_by_warehouse_fbs_probe_transport(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE,
            payload=build_product_38_anchor_payload(),
        )
        result = run_stocks_by_warehouse_fbs_probe_dry_run(
            transport_contract=transport,
        )
        assert result["transport_contract"] == transport


class TestSimulatedResponseStructure:
    """Test: Simulated response structure."""

    def test_simulated_response_has_result_key(self):
        """Test: simulated_response has result key."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        assert "result" in result["simulated_response"]

    def test_simulated_response_result_is_list(self):
        """Test: simulated_response.result is list."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        assert isinstance(result["simulated_response"]["result"], list)

    def test_simulated_response_has_more_false(self):
        """Test: simulated_response.has_more=False."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        assert result["simulated_response"]["has_more"] is False


class TestMockTransportInjection:
    """Test 11: mock transport injection works (C9-K.3)."""

    def test_mock_transport_callable_injection(self):
        """Test: Mock transport callable can be injected."""
        mock_callable = lambda **kwargs: {"result": [], "simulated": True}
        result = run_stocks_by_warehouse_fbs_probe_dry_run(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE_C9K3,
            real_transport_callable=mock_callable,
        )
        assert result["mode"] == "real_transport_mock"
        assert result["semantic_rules"]["mock_transport_injected"] is True

    def test_mock_transport_probe_status_mock_success(self):
        """Test: Mock transport returns MOCK_SUCCESS."""
        mock_callable = lambda **kwargs: {"result": [], "simulated": True}
        result = run_stocks_by_warehouse_fbs_probe_dry_run(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE_C9K3,
            real_transport_callable=mock_callable,
        )
        assert result["probe_status"] == "MOCK_SUCCESS"

    def test_mock_transport_actual_ozon_call_made_false(self):
        """Test: Mock transport still has actual_ozon_call_made=False."""
        mock_callable = lambda **kwargs: {"result": [], "simulated": True}
        result = run_stocks_by_warehouse_fbs_probe_dry_run(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE_C9K3,
            real_transport_callable=mock_callable,
        )
        assert result["actual_ozon_call_made"] is False

    def test_mock_transport_warehouse_id_evidence_not_real(self):
        """Test: Mock transport warehouse_id_evidence is not REAL_OZON_RESPONSE."""
        mock_callable = lambda **kwargs: {"result": [], "simulated": True}
        result = run_stocks_by_warehouse_fbs_probe_dry_run(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE_C9K3,
            real_transport_callable=mock_callable,
        )
        assert result["warehouse_id_evidence"] != "REAL_OZON_RESPONSE"
        assert result["warehouse_id_evidence"] == "MOCK_ONLY_NOT_REAL_EVIDENCE"


class TestWarehouseIdEvidenceNotRealWhenActualFalse:
    """Test 12: warehouse_id_evidence not REAL_OZON_RESPONSE when actual_ozon_call_made=false."""

    def test_default_run_evidence_not_available(self):
        """Test: Default run has warehouse_id_evidence=NOT_AVAILABLE."""
        result = run_stocks_by_warehouse_fbs_probe_dry_run()
        assert result["warehouse_id_evidence"] == "NOT_AVAILABLE"

    def test_mock_run_evidence_mock_only(self):
        """Test: Mock run has warehouse_id_evidence=MOCK_ONLY_NOT_REAL_EVIDENCE."""
        mock_callable = lambda **kwargs: {"result": [], "simulated": True}
        result = run_stocks_by_warehouse_fbs_probe_dry_run(
            authorization_phrase=REQUIRED_AUTHORIZATION_PHRASE_C9K3,
            real_transport_callable=mock_callable,
        )
        assert result["warehouse_id_evidence"] == "MOCK_ONLY_NOT_REAL_EVIDENCE"