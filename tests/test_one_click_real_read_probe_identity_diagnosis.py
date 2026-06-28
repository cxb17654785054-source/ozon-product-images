# -*- coding: utf-8 -*-
"""Tests for C8-C.1 One-Click Real Read Probe Identity Diagnosis.

Test coverage (safety checks, no real Ozon calls):
1. diagnosis_status is PLANNED_ONLY
2. real_call_allowed is False
3. write_call_allowed is False
4. Previous probe result included
5. Hypotheses ranked by likelihood
6. Read probe candidates defined
7. Each candidate has authorization phrase
8. Each candidate has read_only_effect=True
9. Each candidate has write_effect=False
10. Candidate A payload validation
11. Candidate B payload validation
12. Candidate C payload validation
13. No forbidden fields in candidates
14. Single product per candidate
15. No real Ozon calls
16. No credentials read
17. No write operations
18. Recommendation exists
19. Authorization phrases are unique
20. Authorization phrases contain C8-C.1 prefix
"""
from __future__ import annotations

import pytest

from app.services.one_click_real_read_probe_identity_diagnosis import (
    build_identity_diagnosis_plan,
    validate_candidate_payload,
    VERSION,
    PRODUCT_38_ID,
    PRODUCT_38_OFFER_ID,
    PRODUCT_38_OZON_PRODUCT_ID,
    PRODUCT_38_SKU,
    PREVIOUS_PROBE_RESULT,
    HYPOTHESES,
    READ_PROBE_CANDIDATES,
)


# === Test 1-3: Diagnosis status ===

def test_diagnosis_status_planned_only():
    """Test 1: diagnosis_status is PLANNED_ONLY."""
    plan = build_identity_diagnosis_plan()
    assert plan["diagnosis_status"] == "PLANNED_ONLY"


def test_real_call_allowed_false():
    """Test 2: real_call_allowed is False."""
    plan = build_identity_diagnosis_plan()
    assert plan["real_call_allowed"] is False


def test_write_call_allowed_false():
    """Test 3: write_call_allowed is False."""
    plan = build_identity_diagnosis_plan()
    assert plan["write_call_allowed"] is False


# === Test 4: Previous probe result ===

def test_previous_probe_result_included():
    """Test 4: Previous probe result included."""
    plan = build_identity_diagnosis_plan()
    assert plan["previous_probe_result"] == PREVIOUS_PROBE_RESULT
    assert plan["previous_probe_result"]["probe_status"] == "SUCCESS"
    assert plan["previous_probe_result"]["product_found"] is False


# === Test 5: Hypotheses ===

def test_hypotheses_ranked():
    """Test 5: Hypotheses ranked by likelihood."""
    plan = build_identity_diagnosis_plan()
    assert len(plan["hypotheses"]) >= 3

    # Check ranking
    ranks = [h["rank"] for h in plan["hypotheses"]]
    assert ranks == sorted(ranks)

    # Check each hypothesis has required fields
    for h in plan["hypotheses"]:
        assert "hypothesis" in h
        assert "evidence" in h
        assert "confidence" in h
        assert "next_action" in h


# === Test 6-9: Read probe candidates ===

def test_read_probe_candidates_defined():
    """Test 6: Read probe candidates defined."""
    plan = build_identity_diagnosis_plan()
    assert len(plan["read_probe_candidates"]) >= 3


def test_candidates_have_authorization_phrase():
    """Test 7: Each candidate has authorization phrase."""
    plan = build_identity_diagnosis_plan()

    for candidate in plan["read_probe_candidates"]:
        assert "authorization_phrase" in candidate
        assert candidate["authorization_phrase"].startswith("授权执行 C8-C.1")


def test_candidates_read_only_effect_true():
    """Test 8: Each candidate has read_only_effect=True."""
    plan = build_identity_diagnosis_plan()

    for candidate in plan["read_probe_candidates"]:
        assert candidate["read_only_effect"] is True


def test_candidates_write_effect_false():
    """Test 9: Each candidate has write_effect=False."""
    plan = build_identity_diagnosis_plan()

    for candidate in plan["read_probe_candidates"]:
        assert candidate["write_effect"] is False


# === Test 10-12: Payload validation ===

def test_candidate_a_payload_validation():
    """Test 10: Candidate A payload validation."""
    candidate_a = READ_PROBE_CANDIDATES[0]
    assert candidate_a["candidate_id"] == "A"

    result = validate_candidate_payload(candidate_a)
    assert result["valid"] is True
    assert len(result["errors"]) == 0
    assert result["payload_summary"]["has_product_id"] is True


def test_candidate_b_payload_validation():
    """Test 11: Candidate B payload validation."""
    candidate_b = READ_PROBE_CANDIDATES[1]
    assert candidate_b["candidate_id"] == "B"

    result = validate_candidate_payload(candidate_b)
    assert result["valid"] is True
    assert len(result["errors"]) == 0
    # Candidate B uses filter.offer_id, not top-level offer_id
    assert result["payload_summary"]["has_offer_id"] is False  # filter.offer_id not top-level


def test_candidate_c_payload_validation():
    """Test 12: Candidate C payload validation."""
    candidate_c = READ_PROBE_CANDIDATES[2]
    assert candidate_c["candidate_id"] == "C"

    result = validate_candidate_payload(candidate_c)
    assert result["valid"] is True
    assert len(result["errors"]) == 0


# === Test 13-14: Forbidden fields and single product ===

def test_no_forbidden_fields_in_candidates():
    """Test 13: No forbidden fields in candidates."""
    forbidden_fields = {"price", "stock", "warehouse", "images", "pictures", "publish"}

    for candidate in READ_PROBE_CANDIDATES:
        payload = candidate.get("payload", {})
        for field in forbidden_fields:
            assert field not in payload, f"Candidate {candidate['candidate_id']} has forbidden field: {field}"


def test_single_product_per_candidate():
    """Test 14: Single product per candidate."""
    for candidate in READ_PROBE_CANDIDATES:
        result = validate_candidate_payload(candidate)
        assert result["payload_summary"]["product_count"] <= 1


# === Test 15-17: Safety confirmations ===

def test_no_real_ozon_calls():
    """Test 15: No real Ozon calls."""
    plan = build_identity_diagnosis_plan()
    assert plan["safety_confirmations"]["no_real_call_this_phase"] is True


def test_no_credentials_read():
    """Test 16: No credentials read."""
    plan = build_identity_diagnosis_plan()
    assert plan["safety_confirmations"]["no_credentials_read"] is True


def test_no_write_operations():
    """Test 17: No write operations."""
    plan = build_identity_diagnosis_plan()
    assert plan["safety_confirmations"]["no_write_operations"] is True


# === Test 18-20: Recommendation and authorization ===

def test_recommendation_exists():
    """Test 18: Recommendation exists."""
    plan = build_identity_diagnosis_plan()
    assert "recommendation" in plan
    assert plan["recommendation"]["first_choice"] == "candidate_A"
    assert "reason" in plan["recommendation"]


def test_authorization_phrases_unique():
    """Test 19: Authorization phrases are unique."""
    plan = build_identity_diagnosis_plan()

    phrases = list(plan["authorization_phrases"].values())
    assert len(phrases) == len(set(phrases))


def test_authorization_phrases_contain_prefix():
    """Test 20: Authorization phrases contain C8-C.1 prefix."""
    plan = build_identity_diagnosis_plan()

    for phrase in plan["authorization_phrases"].values():
        assert "C8-C.1" in phrase


# === Additional tests ===

def test_constants_correct():
    """Test: Constants are correct."""
    assert PRODUCT_38_ID == 38
    assert PRODUCT_38_OFFER_ID == "PLATFORM-38"
    assert PRODUCT_38_OZON_PRODUCT_ID == 5178756010
    assert PRODUCT_38_SKU == 4805980873


def test_version_defined():
    """Test: Version is defined."""
    assert VERSION is not None
    assert "identity_diagnosis" in VERSION


def test_candidate_a_uses_product_id():
    """Test: Candidate A uses product_id parameter."""
    candidate_a = READ_PROBE_CANDIDATES[0]
    assert candidate_a["payload"]["product_id"] == [PRODUCT_38_OZON_PRODUCT_ID]


def test_candidate_b_uses_offer_id_filter():
    """Test: Candidate B uses offer_id filter."""
    candidate_b = READ_PROBE_CANDIDATES[1]
    assert "offer_id" in candidate_b["payload"]["filter"]
    assert candidate_b["payload"]["filter"]["offer_id"] == [PRODUCT_38_OFFER_ID]


def test_candidate_c_same_as_previous():
    """Test: Candidate C same as previous probe but with debug."""
    candidate_c = READ_PROBE_CANDIDATES[2]
    assert candidate_c["payload"]["offer_id"] == [PRODUCT_38_OFFER_ID]
    assert candidate_c["endpoint"] == "/v3/product/info/list"


def test_hypothesis_1_highest_confidence():
    """Test: Hypothesis 1 has highest confidence."""
    plan = build_identity_diagnosis_plan()
    hypothesis_1 = plan["hypotheses"][0]
    assert hypothesis_1["rank"] == 1
    assert hypothesis_1["confidence"] == "high"
    assert "product_id" in hypothesis_1["hypothesis"].lower()


def test_validate_invalid_candidate():
    """Test: Validate invalid candidate with write_effect=True."""
    invalid_candidate = {
        "candidate_id": "INVALID",
        "read_only_effect": False,
        "write_effect": True,
        "payload": {"price": 100, "product_id": [1, 2]},
    }

    result = validate_candidate_payload(invalid_candidate)
    assert result["valid"] is False
    assert len(result["errors"]) > 0
    assert any("write_effect" in e for e in result["errors"])
    assert any("price" in e for e in result["errors"])
    assert any("Multiple" in e for e in result["errors"])


def test_no_real_call_reason_defined():
    """Test: No real call reason defined."""
    plan = build_identity_diagnosis_plan()
    assert len(plan["no_real_call_reason"]) >= 1


def test_no_write_test_reason_defined():
    """Test: No write test reason defined."""
    plan = build_identity_diagnosis_plan()
    assert len(plan["no_write_test_reason"]) >= 1


def test_safety_confirmations_all_true():
    """Test: All safety confirmations that should be True are True."""
    plan = build_identity_diagnosis_plan()

    # write_effect is False (correct safety value), not True
    # We check that safety-related confirmations are True
    true_confirmations = [
        "no_real_call_this_phase",
        "no_credentials_read",
        "no_write_operations",
        "no_raw_response_save",
        "single_product_only",
    ]

    for key in true_confirmations:
        assert plan["safety_confirmations"][key] is True, f"{key} should be True"

    # write_effect should be False (safety flag)
    assert plan["safety_confirmations"]["write_effect"] is False
    assert plan["safety_confirmations"]["read_only_effect"] is True


def test_notes_defined():
    """Test: Notes defined."""
    plan = build_identity_diagnosis_plan()
    assert "must_authorize_per_candidate" in plan["notes"]
    assert "authorization_phrase_fixed" in plan["notes"]
    assert "payload_minimal" in plan["notes"]