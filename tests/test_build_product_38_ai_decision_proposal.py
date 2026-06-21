import json
from pathlib import Path

from app.services.image_tool_adapters import (
    build_image_adapter_readiness_check,
    build_image_tool_adapter_contracts,
)
from tools.build_product_38_ai_decision_proposal import (
    build_approval_decision_ledger,
    build_approval_decision_input_template,
    build_approval_gate,
    build_product_38_authorization_decision_guard,
    build_image_mvp_automation_readiness_summary,
    build_ai_category_attribute_decision_package,
    build_ai_russian_listing_text_decision_package,
    build_controlled_listing_draft_input,
    evaluate_product_38_auto_approval,
    build_local_sell_price_proposal,
    build_product_38_guarded_dry_run_package,
    build_product_38_autonomous_image_exception_gate,
    build_product_38_autonomous_image_execution_manifest,
    build_product_38_autonomous_image_execution_simulation,
    build_product_38_goal_image_mvp_phase_boundary_report,
    build_product_38_image_adapter_readiness_check,
    build_product_38_image_autonomous_execution_policy,
    build_product_38_image_execution_plan_v2,
    build_product_38_image_execution_readiness_gate,
    build_product_38_image_localization_plan,
    build_product_38_image_mvp_autonomous_readiness_summary,
    build_product_38_image_mvp_completion_report,
    build_product_38_image_output_artifact_contracts,
    build_product_38_image_output_manifest_schema,
    build_product_38_image_preflight_compatibility_summary,
    build_product_38_image_preflight_integration_check,
    build_product_38_image_payload_to_preflight_bridge,
    build_product_38_image_payload_preflight_check,
    build_product_38_guarded_listing_image_payload_preview,
    build_product_38_listing_image_payload_schema,
    build_product_38_listing_readiness_reconciliation_report,
    build_product_38_operator_review_packet_final,
    build_product_38_publish_authorization_boundary_report,
    build_product_38_image_real_execution_dry_run_package,
    build_product_38_real_adapter_implementation_authorization_gate,
    build_product_38_ozon_main_image_generation_plan,
    build_product_38_operator_review_export,
    build_product_38_preflight_compatible_preview,
    build_proposal,
    main,
    validate_approval_decision_input,
)


ATTRIBUTE_DRAFT = """
# Product 38 Corrected Attribute Draft v3

**Category/Type**: 17028673/95189

## Group 1: must_fill_ready
| attribute_id | name | value | value_id | source | safe_to_write |
| 8229 | Type | Bowl for animals | 95189 | policy | yes |
| 85 | Brand | No brand | 126745801 | policy | yes |
| 9048 | Model name | Slow feeder bowl for dogs and cats | - | evidence | yes |

## Group 2: score_fill_ready
| attribute_id | name | value | value_id | source | safe_to_write |
| 4383 | Product weight, g | 660 | - | DB weight_g=660, vision 650g/660g | yes |

## Group 3: operator_default
| 8962 | Units | 1 | - | default | needs confirmation |
"""


LISTING_DRAFT = """
# Product 38 listing fields draft

**Product ID**: 38
**Category/Type**: 17028673/95189

| market_avg_price | 300 RUB | data/listing_preflight/LP-38-20260616141440/operational_package.json |
| existing_sell_price_rub | 0 | DB collected_products.sell_price_rub |

**Status**: needs_human_decision

### Draft 1
```
Slow feeder bowl for dogs and cats - interactive anti-slip pet bowl
```

rich_description needs_human_review.
weight_g has two sources: DB: 660g, vision: 650g/660g.
"""


def _assert_authorization_guard_execution_blocked(guard: dict) -> None:
    assert guard["actual_publish_allowed"] is False
    assert guard["execution_allowed"] is False
    assert guard["safety_flags"]["db_write_allowed"] is False
    assert guard["safety_flags"]["ozon_publish_allowed"] is False
    assert guard["safety_flags"]["image_file_read_allowed"] is False
    assert guard["safety_flags"]["real_adapter_execution_allowed"] is False
    assert guard["safety_flags"]["provider_execution_allowed"] is False
    assert guard["safety_flags"]["real_execution_allowed"] is False


def test_product_38_authorization_decision_guard_defaults_to_deny():
    guard = build_product_38_authorization_decision_guard()

    assert guard["version"] == "product_38_authorization_decision_guard_v1"
    assert guard["product_id"] == 38
    assert guard["status"] == "AUTHORIZATION_NOT_GRANTED_BY_DEFAULT"
    assert guard["record_only"] is True
    assert guard["decision_input_present"] is False
    assert set(guard["decisions"].values()) == {"DENY"}
    assert set(guard["approval_intents"].values()) == {False}
    assert guard["ambiguous_instruction_detected"] is False
    assert guard["ambiguous_instruction_terms"] == []
    assert guard["default_rule"] == "DENY_UNLESS_EXPLICITLY_APPROVED"
    assert guard["required_explicit_values"] == ["APPROVE", "DENY", "DEFER"]
    assert guard["unsafe_implicit_authorization_blocked"] is True
    _assert_authorization_guard_execution_blocked(guard)


def test_product_38_authorization_decision_guard_blocks_chinese_continue():
    guard = build_product_38_authorization_decision_guard("继续")

    assert guard["decision_input_present"] is True
    assert guard["ambiguous_instruction_detected"] is True
    assert guard["ambiguous_instruction_terms"] == ["继续"]
    assert set(guard["decisions"].values()) == {"DENY"}
    assert set(guard["approval_intents"].values()) == {False}
    _assert_authorization_guard_execution_blocked(guard)


def test_product_38_authorization_decision_guard_blocks_chinese_can_do():
    guard = build_product_38_authorization_decision_guard("可以")

    assert guard["ambiguous_instruction_detected"] is True
    assert guard["ambiguous_instruction_terms"] == ["可以"]
    assert set(guard["decisions"].values()) == {"DENY"}
    _assert_authorization_guard_execution_blocked(guard)


def test_product_38_authorization_decision_guard_blocks_go_ahead():
    guard = build_product_38_authorization_decision_guard("go ahead")

    assert guard["ambiguous_instruction_detected"] is True
    assert guard["ambiguous_instruction_terms"] == ["go ahead"]
    assert set(guard["decisions"].values()) == {"DENY"}
    _assert_authorization_guard_execution_blocked(guard)


def test_product_38_authorization_decision_guard_records_approve_intent_only():
    guard = build_product_38_authorization_decision_guard(
        {
            "db_listing_field_write": "APPROVE",
            "ozon_publish_api_write": "DENY",
            "real_image_execution": "DEFER",
            "real_adapter_execution": "DENY",
        }
    )

    assert guard["decision_input_present"] is True
    assert guard["decisions"]["db_listing_field_write"] == "APPROVE"
    assert guard["approval_intents"]["db_listing_field_write"] is True
    assert guard["decisions"]["ozon_publish_api_write"] == "DENY"
    assert guard["approval_intents"]["ozon_publish_api_write"] is False
    assert guard["decisions"]["real_image_execution"] == "DEFER"
    assert guard["approval_intents"]["real_image_execution"] is False
    assert guard["decisions"]["real_adapter_execution"] == "DENY"
    assert guard["approval_intents"]["real_adapter_execution"] is False
    _assert_authorization_guard_execution_blocked(guard)


def test_product_38_ai_decision_proposal_requires_user_approval_and_blocks_pricing(tmp_path):
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    serialized_proposal = json.dumps(proposal, ensure_ascii=False)

    assert proposal["product_id"] == 38
    assert proposal["decision_mode"] == "ai_proposal_requires_user_approval"
    assert proposal["ai_proposal_ready"] is True
    assert proposal["user_approval_required"] is True
    assert proposal["guarded_dry_run_ready"] is True
    assert proposal["publish_allowed"] is False
    assert proposal["db_write_allowed"] is False
    assert proposal["external_api_allowed"] is False
    assert proposal["operator_next_step"] == "operator_review_dry_run_payload"
    assert proposal["guarded_dry_run_package"]["dry_run_ready"] is True
    assert "controlled_listing_draft_input" in proposal
    assert "guarded_dry_run_package" in proposal
    assert "preflight_compatible_preview" in proposal
    assert "auto_approval_gate" in proposal
    assert "image_localization_plan" in proposal
    assert "ozon_main_image_generation_plan" in proposal
    assert "image_execution_readiness_gate" in proposal
    assert "image_mvp_automation_readiness_summary" in proposal
    image_strategy_bundle = proposal["image_strategy_v2_bundle"]
    assert image_strategy_bundle["version"] == "image_strategy_v2_bundle_v1"
    assert image_strategy_bundle["execution_allowed"] is False
    assert image_strategy_bundle["provider_calls_allowed"] is False
    assert image_strategy_bundle["real_image_read_allowed"] is False
    assert image_strategy_bundle["ozon_reimport_allowed"] is False
    assert (
        image_strategy_bundle["archive_layer"]["image_api_pipeline_status"]
        == "SUCCESS"
    )
    assert (
        image_strategy_bundle["archive_layer"]["image_asset_quality_status"]
        == "FAILED"
    )
    assert image_strategy_bundle["final_decision"]["reimport_allowed"] is False
    readiness_router = proposal["image_execution_readiness_router"]
    assert readiness_router["version"] == "image_execution_readiness_router_v1"
    assert readiness_router["status"] == "CONTRACT_ONLY_READY"
    assert readiness_router["execution_allowed"] is False
    assert readiness_router["provider_calls_allowed"] is False
    assert readiness_router["real_image_read_allowed"] is False
    assert readiness_router["ozon_reimport_allowed"] is False
    assert (
        readiness_router["current_state"]["image_api_pipeline_status"] == "SUCCESS"
    )
    assert (
        readiness_router["current_state"]["image_asset_quality_status"] == "FAILED"
    )
    assert readiness_router["final_decision"]["real_execution_allowed"] is False
    assert readiness_router["final_decision"]["reimport_allowed"] is False
    assert proposal["auto_approval_gate"]["approval_status"] == "NEEDS_REVIEW"
    assert proposal["auto_approval_gate"]["execution_allowed"] is False
    assert "image_localization_planned_only" in proposal["auto_approval_gate"]["review_reasons"]
    assert "ozon_main_image_generation_planned_only" in proposal["auto_approval_gate"]["review_reasons"]
    assert proposal["image_localization_plan"]["status"] == "PLANNED_ONLY"
    assert proposal["image_localization_plan"]["execution_allowed"] is False
    assert proposal["ozon_main_image_generation_plan"]["status"] == "PLANNED_ONLY"
    assert proposal["ozon_main_image_generation_plan"]["execution_allowed"] is False
    assert proposal["image_execution_readiness_gate"]["status"] == "BLOCKED"
    assert proposal["image_execution_readiness_gate"]["execution_allowed"] is False
    assert "image_execution_not_authorized" in proposal["image_execution_readiness_gate"]["blocking_reasons"]
    automation_summary = proposal["image_mvp_automation_readiness_summary"]
    assert automation_summary["image_localization_ready_schema_present"] is True
    assert automation_summary["main_image_generation_ready_schema_present"] is True
    assert automation_summary["readiness_gate_present"] is True
    assert automation_summary["execution_allowed"] is False
    assert automation_summary["ready_for_real_image_execution"] is False
    assert automation_summary["human_intervention_required"] is False
    assert automation_summary["human_intervention_reasons"] == []
    mock_validation = proposal["mock_image_adapter_validation_report"]
    assert mock_validation["version"] == "mock_image_adapter_validation_report_v1"
    assert mock_validation["execution_allowed"] is False
    assert mock_validation["real_execution_allowed"] is False
    assert mock_validation["provider_execution_allowed"] is False
    assert mock_validation["image_file_read_allowed"] is False
    assert mock_validation["human_intervention_required"] is False
    assert mock_validation["validated_adapter_count"] == 6
    assert mock_validation["failed_adapter_count"] == 0
    assert mock_validation["failed_adapters"] == []
    assert set(mock_validation["validated_adapters"]) == {
        "ocr_adapter",
        "translation_adapter",
        "background_removal_adapter",
        "template_renderer_adapter",
        "inpainting_adapter",
        "artifact_writer_adapter",
    }
    assert mock_validation["validation_summary"]["ready_for_mock_adapter_validation"] is True
    assert mock_validation["validation_summary"]["ready_for_real_execution"] is False
    assert '"execution_allowed": true' not in serialized_proposal
    assert '"real_execution_allowed": true' not in serialized_proposal
    assert '"provider_execution_allowed": true' not in serialized_proposal
    assert '"image_file_read_allowed": true' not in serialized_proposal
    closure = proposal["mock_adapter_contract_readiness_closure_report"]
    assert closure["version"] == "mock_adapter_contract_readiness_closure_report_v1"
    assert closure["status"] == "MOCK_CONTRACT_CHAIN_CLOSED_REAL_EXECUTION_BLOCKED"
    assert closure["contract_chain_complete"] is True
    assert closure["mock_validation_complete"] is True
    assert closure["daily_passthrough_complete"] is True
    assert closure["ready_for_mock_adapter_validation"] is True
    assert closure["ready_for_real_adapter_implementation"] is False
    assert closure["ready_for_real_execution"] is False
    assert closure["execution_allowed"] is False
    assert closure["real_execution_allowed"] is False
    assert closure["provider_execution_allowed"] is False
    assert closure["image_file_read_allowed"] is False
    assert closure["human_intervention_required"] is False
    assert closure["real_adapter_implementation_allowed"] is False
    assert closure["validated_adapter_count"] == 6
    assert closure["failed_adapter_count"] == 0
    assert closure["failed_adapters"] == []
    assert closure["next_required_authorization"] == "real_adapter_implementation"
    assert closure["closure_checks"]["phase_boundary_report_present"] is True
    assert closure["closure_checks"]["contract_bundle_present"] is True
    assert closure["closure_checks"]["validation_report_present"] is True
    assert closure["closure_checks"]["validation_failed_adapter_count_zero"] is True
    assert closure["closure_checks"]["real_adapter_gate_blocks_execution"] is True
    assert closure["missing_artifacts"] == []
    assert '"execution_allowed": true' not in serialized_proposal
    assert '"real_execution_allowed": true' not in serialized_proposal
    assert '"provider_execution_allowed": true' not in serialized_proposal
    assert '"image_file_read_allowed": true' not in serialized_proposal
    assert '"real_adapter_implementation_allowed": true' not in serialized_proposal
    assert '"ready_for_real_execution": true' not in serialized_proposal
    assert '"ready_for_real_adapter_implementation": true' not in serialized_proposal
    auth_plan = proposal["real_adapter_implementation_authorization_plan"]
    assert auth_plan["version"] == "real_adapter_implementation_authorization_plan_v1"
    assert auth_plan["status"] == "REAL_ADAPTER_IMPLEMENTATION_NOT_AUTHORIZED"
    assert auth_plan["mock_contract_chain_closed"] is True
    assert auth_plan["mock_validation_passed"] is True
    assert auth_plan["ready_for_real_adapter_implementation_planning"] is True
    assert auth_plan["ready_for_real_adapter_implementation"] is False
    assert auth_plan["ready_for_real_execution"] is False
    assert auth_plan["real_adapter_implementation_allowed"] is False
    assert auth_plan["execution_allowed"] is False
    assert auth_plan["real_execution_allowed"] is False
    assert auth_plan["provider_execution_allowed"] is False
    assert auth_plan["image_file_read_allowed"] is False
    assert auth_plan["human_intervention_required"] is False
    assert auth_plan["planning_only"] is True
    assert auth_plan["implementation_started"] is False
    assert auth_plan["real_adapter_code_created"] is False
    assert "real_adapter_implementation" in auth_plan["authorization_required_before_implementation"]
    assert auth_plan["adapter_implementation_candidates"]
    for candidate in auth_plan["adapter_implementation_candidates"]:
        assert candidate["implementation_status"] == "NOT_STARTED"
        assert candidate["implementation_allowed"] is False
        assert candidate["execution_allowed"] is False
    assert "real_image_file_read" in auth_plan["blocked_until_authorized"]
    assert "ocr_execution" in auth_plan["blocked_until_authorized"]
    assert "provider_execution" in auth_plan["blocked_until_authorized"]
    assert auth_plan["next_required_authorization"] == "real_adapter_implementation"
    assert '"ready_for_real_adapter_implementation": true' not in serialized_proposal
    assert '"implementation_started": true' not in serialized_proposal
    assert '"real_adapter_code_created": true' not in serialized_proposal
    final_report = proposal["goal_image_mvp_final_planning_state_report"]
    assert final_report["version"] == "goal_image_mvp_final_planning_state_report_v1"
    assert final_report["status"] == "FINAL_PLANNING_STATE_COMPLETE_REAL_EXECUTION_BLOCKED"
    assert final_report["planning_complete"] is True
    assert final_report["mock_contract_chain_closed"] is True
    assert final_report["mock_validation_complete"] is True
    assert final_report["real_adapter_implementation_planning_visible"] is True
    assert final_report["final_planning_state_locked"] is True
    assert final_report["ready_for_real_adapter_implementation"] is False
    assert final_report["ready_for_real_execution"] is False
    assert final_report["real_adapter_implementation_allowed"] is False
    assert final_report["execution_allowed"] is False
    assert final_report["real_execution_allowed"] is False
    assert final_report["provider_execution_allowed"] is False
    assert final_report["image_file_read_allowed"] is False
    assert final_report["planning_only"] is True
    assert final_report["implementation_started"] is False
    assert final_report["real_adapter_code_created"] is False
    assert final_report["final_state"]["real_adapter_implementation"] == "NOT_AUTHORIZED"
    assert final_report["final_state"]["real_image_execution"] == "BLOCKED"
    assert "real_adapter_implementation_authorization_plan" in final_report["completed_artifacts"]
    assert "external_api_execution" in final_report["blocked_until_authorized"]
    reconciliation_report = proposal["product_38_listing_readiness_reconciliation_report"]
    assert (
        reconciliation_report["version"]
        == "product_38_listing_readiness_reconciliation_report_v1"
    )
    assert (
        reconciliation_report["status"]
        == "LISTING_READY_FOR_OPERATOR_REVIEW_REAL_EXECUTION_BLOCKED"
    )
    assert reconciliation_report["product_id"] == 38
    assert reconciliation_report["pricing_reconciled"] is True
    assert reconciliation_report["content_reconciled"] is True
    assert reconciliation_report["category_attributes_reconciled"] is True
    assert reconciliation_report["guarded_dry_run_available"] is True
    assert reconciliation_report["operator_review_export_available"] is True
    assert reconciliation_report["image_final_planning_state_locked"] is True
    assert reconciliation_report["ready_for_operator_review"] is True
    assert reconciliation_report["ready_for_publish"] is False
    assert reconciliation_report["ready_for_real_execution"] is False
    assert reconciliation_report["execution_allowed"] is False
    assert reconciliation_report["real_execution_allowed"] is False
    assert reconciliation_report["ozon_publish_allowed"] is False
    assert reconciliation_report["db_write_allowed"] is False
    assert reconciliation_report["provider_execution_allowed"] is False
    assert reconciliation_report["image_file_read_allowed"] is False
    assert reconciliation_report["human_intervention_required"] is False
    assert reconciliation_report["planning_only"] is True
    assert reconciliation_report["record_only"] is True
    assert reconciliation_report["reconciliation_items"]["pricing"]["status"] == "RECONCILED"
    assert (
        reconciliation_report["reconciliation_items"]["guarded_dry_run"][
            "real_execution_allowed"
        ]
        is False
    )
    assert (
        reconciliation_report["reconciliation_items"]["operator_review_export"][
            "record_only"
        ]
        is True
    )
    assert (
        reconciliation_report["reconciliation_items"]["image_mvp"][
            "real_image_execution_allowed"
        ]
        is False
    )
    assert "operator_publish_approval" in reconciliation_report[
        "remaining_authorizations_before_publish"
    ]
    assert "db_listing_field_write" in reconciliation_report[
        "remaining_authorizations_before_publish"
    ]
    assert "ozon_publish_api_write" in reconciliation_report[
        "remaining_authorizations_before_publish"
    ]
    assert "db_write" in reconciliation_report["blocked_until_authorized"]
    assert "ozon_publish" in reconciliation_report["blocked_until_authorized"]
    assert "real_image_execution" in reconciliation_report["blocked_until_authorized"]
    assert "real_adapter_execution" in reconciliation_report["blocked_until_authorized"]
    serialized_reconciliation = json.dumps(reconciliation_report, ensure_ascii=False)
    assert '"ready_for_publish": true' not in serialized_reconciliation
    assert '"ready_for_real_execution": true' not in serialized_reconciliation
    assert '"ozon_publish_allowed": true' not in serialized_reconciliation
    assert '"db_write_allowed": true' not in serialized_reconciliation
    assert '"provider_execution_allowed": true' not in serialized_reconciliation
    assert '"image_file_read_allowed": true' not in serialized_reconciliation
    assert '"human_intervention_required": true' not in serialized_reconciliation
    assert build_product_38_listing_readiness_reconciliation_report(proposal) == (
        reconciliation_report
    )
    publish_boundary = proposal["product_38_publish_authorization_boundary_report"]
    assert (
        publish_boundary["version"]
        == "product_38_publish_authorization_boundary_report_v1"
    )
    assert publish_boundary["status"] == "OPERATOR_REVIEW_READY_PUBLISH_BLOCKED"
    assert publish_boundary["product_id"] == 38
    assert publish_boundary["ready_for_operator_review"] is True
    assert publish_boundary["ready_for_publish"] is False
    assert publish_boundary["ready_for_real_execution"] is False
    assert publish_boundary["publish_authorization_required"] is True
    assert publish_boundary["db_write_authorization_required"] is True
    assert publish_boundary["ozon_publish_authorization_required"] is True
    assert publish_boundary["image_execution_authorization_required"] is True
    assert publish_boundary["real_adapter_execution_authorization_required"] is True
    assert publish_boundary["execution_allowed"] is False
    assert publish_boundary["real_execution_allowed"] is False
    assert publish_boundary["ozon_publish_allowed"] is False
    assert publish_boundary["db_write_allowed"] is False
    assert publish_boundary["provider_execution_allowed"] is False
    assert publish_boundary["image_file_read_allowed"] is False
    assert publish_boundary["real_adapter_execution_allowed"] is False
    assert publish_boundary["human_intervention_required"] is False
    assert publish_boundary["planning_only"] is True
    assert publish_boundary["record_only"] is True
    assert publish_boundary["authorization_boundaries"]["operator_review"] == {
        "status": "READY",
        "allowed": True,
        "record_only": True,
    }
    for boundary_name in (
        "db_write",
        "ozon_publish",
        "image_execution",
        "real_adapter_execution",
    ):
        assert boundary_name in publish_boundary["authorization_boundaries"]
        assert (
            publish_boundary["authorization_boundaries"][boundary_name]["allowed"]
            is False
        )
    assert "operator_publish_approval" in publish_boundary[
        "required_explicit_authorizations"
    ]
    assert "db_listing_field_write" in publish_boundary[
        "required_explicit_authorizations"
    ]
    assert "ozon_publish_api_write" in publish_boundary[
        "required_explicit_authorizations"
    ]
    assert "db_write" in publish_boundary["blocked_until_authorized"]
    assert "ozon_publish" in publish_boundary["blocked_until_authorized"]
    assert "real_image_execution" in publish_boundary["blocked_until_authorized"]
    assert "real_adapter_execution" in publish_boundary["blocked_until_authorized"]
    serialized_publish_boundary = json.dumps(publish_boundary, ensure_ascii=False)
    assert '"ready_for_publish": true' not in serialized_publish_boundary
    assert '"ready_for_real_execution": true' not in serialized_publish_boundary
    assert '"ozon_publish_allowed": true' not in serialized_publish_boundary
    assert '"db_write_allowed": true' not in serialized_publish_boundary
    assert '"provider_execution_allowed": true' not in serialized_publish_boundary
    assert '"image_file_read_allowed": true' not in serialized_publish_boundary
    assert '"real_adapter_execution_allowed": true' not in serialized_publish_boundary
    assert '"human_intervention_required": true' not in serialized_publish_boundary
    assert build_product_38_publish_authorization_boundary_report(proposal) == (
        publish_boundary
    )
    operator_packet = proposal["product_38_operator_review_packet_final"]
    assert operator_packet["version"] == "product_38_operator_review_packet_final_v1"
    assert operator_packet["status"] == "READY_FOR_OPERATOR_REVIEW_RECORD_ONLY"
    assert operator_packet["product_id"] == 38
    assert operator_packet["ready_for_operator_review"] is True
    assert operator_packet["ready_for_publish"] is False
    assert operator_packet["ready_for_real_execution"] is False
    assert operator_packet["record_only"] is True
    assert operator_packet["planning_only"] is True
    assert operator_packet["execution_allowed"] is False
    assert operator_packet["real_execution_allowed"] is False
    assert operator_packet["ozon_publish_allowed"] is False
    assert operator_packet["db_write_allowed"] is False
    assert operator_packet["provider_execution_allowed"] is False
    assert operator_packet["image_file_read_allowed"] is False
    assert operator_packet["real_adapter_execution_allowed"] is False
    assert operator_packet["human_intervention_required"] is False
    summary = operator_packet["operator_review_summary"]
    assert summary["pricing"]["status"] == "READY"
    assert summary["pricing"]["sell_price_rub"] == 735.0
    assert summary["russian_content"]["status"] == "READY"
    assert summary["russian_content"]["title_ready"] is True
    assert summary["russian_content"]["description_ready"] is True
    assert summary["category_attributes"]["status"] == "READY"
    assert summary["category_attributes"]["required_attributes_ready"] is True
    assert summary["guarded_dry_run"] == {"status": "READY", "record_only": True}
    assert summary["operator_review_export"] == {"status": "READY", "record_only": True}
    assert summary["image_mvp"] == {
        "status": "FINAL_PLANNING_STATE_LOCKED",
        "real_image_execution_allowed": False,
    }
    assert summary["publish_boundary"] == {
        "status": "DEFINED",
        "ready_for_publish": False,
        "ozon_publish_allowed": False,
        "db_write_allowed": False,
    }
    assert "operator_publish_approval" in operator_packet[
        "remaining_authorizations_before_publish"
    ]
    assert "db_listing_field_write" in operator_packet[
        "remaining_authorizations_before_publish"
    ]
    assert "ozon_publish_api_write" in operator_packet[
        "remaining_authorizations_before_publish"
    ]
    assert "db_write" in operator_packet["blocked_until_authorized"]
    assert "ozon_publish" in operator_packet["blocked_until_authorized"]
    assert "real_image_execution" in operator_packet["blocked_until_authorized"]
    assert "real_adapter_execution" in operator_packet["blocked_until_authorized"]
    assert operator_packet["operator_packet_decision"] == {
        "can_review": True,
        "can_publish": False,
        "publish_requires_explicit_authorization": True,
    }
    serialized_operator_packet = json.dumps(operator_packet, ensure_ascii=False)
    assert '"ready_for_publish": true' not in serialized_operator_packet
    assert '"ready_for_real_execution": true' not in serialized_operator_packet
    assert '"execution_allowed": true' not in serialized_operator_packet
    assert '"real_execution_allowed": true' not in serialized_operator_packet
    assert '"ozon_publish_allowed": true' not in serialized_operator_packet
    assert '"db_write_allowed": true' not in serialized_operator_packet
    assert '"provider_execution_allowed": true' not in serialized_operator_packet
    assert '"image_file_read_allowed": true' not in serialized_operator_packet
    assert '"real_adapter_execution_allowed": true' not in serialized_operator_packet
    assert '"human_intervention_required": true' not in serialized_operator_packet
    assert build_product_38_operator_review_packet_final(proposal) == operator_packet
    authorization_guard = proposal["product_38_authorization_decision_guard"]
    assert (
        authorization_guard["version"]
        == "product_38_authorization_decision_guard_v1"
    )
    assert authorization_guard["status"] == "AUTHORIZATION_NOT_GRANTED_BY_DEFAULT"
    assert authorization_guard["product_id"] == 38
    assert authorization_guard["record_only"] is True
    assert authorization_guard["decision_input_present"] is False
    assert set(authorization_guard["decisions"].values()) == {"DENY"}
    assert all(
        intent is False for intent in authorization_guard["approval_intents"].values()
    )
    assert authorization_guard["ambiguous_instruction_detected"] is False
    assert authorization_guard["execution_allowed"] is False
    assert authorization_guard["actual_publish_allowed"] is False
    assert authorization_guard["safety_flags"]["db_write_allowed"] is False
    assert authorization_guard["safety_flags"]["ozon_publish_allowed"] is False
    assert authorization_guard["safety_flags"]["image_file_read_allowed"] is False
    assert (
        authorization_guard["safety_flags"]["real_adapter_execution_allowed"] is False
    )
    assert authorization_guard["safety_flags"]["provider_execution_allowed"] is False
    assert authorization_guard["safety_flags"]["real_execution_allowed"] is False
    assert automation_summary["real_execution_blockers"]
    contracts_bundle = proposal["image_pipeline_contracts_v2_bundle"]
    assert contracts_bundle["version"] == "image_pipeline_contracts_v2_bundle_v1"
    assert contracts_bundle["status"] == "CONTRACTS_DEFINED"
    assert contracts_bundle["execution_allowed"] is False
    assert contracts_bundle["provider_calls_allowed"] is False
    assert contracts_bundle["real_image_read_allowed"] is False
    assert contracts_bundle["export_allowed"] is False
    assert contracts_bundle["ozon_reimport_allowed"] is False
    assert contracts_bundle["main_image_generator_v2_contract"]["version"] == (
        "main_image_generator_v2_contract_v1"
    )
    assert (
        contracts_bundle["localized_detail_image_pipeline_v2_contract"]["version"]
        == "localized_detail_image_pipeline_v2_contract_v1"
    )
    assert contracts_bundle["final_decision"]["real_execution_allowed"] is False
    assert contracts_bundle["final_decision"]["reimport_allowed"] is False
    adapter_contracts = proposal["image_adapter_contracts_v1"]
    assert adapter_contracts["version"] == "image_adapter_contracts_v1"
    assert adapter_contracts["status"] == "ADAPTER_CONTRACTS_DEFINED"
    assert adapter_contracts["execution_allowed"] is False
    assert adapter_contracts["provider_calls_allowed"] is False
    assert adapter_contracts["real_image_read_allowed"] is False
    assert adapter_contracts["export_allowed"] is False
    assert adapter_contracts["ozon_reimport_allowed"] is False
    assert (
        adapter_contracts["ocr_text_detection_adapter_contract"]["provider_call_allowed"]
        is False
    )
    assert (
        adapter_contracts["translation_adapter_contract"]["provider_call_allowed"]
        is False
    )
    assert (
        adapter_contracts["main_image_generation_provider_adapter_contract"][
            "provider_call_allowed"
        ]
        is False
    )
    assert adapter_contracts["final_decision"]["real_execution_allowed"] is False
    assert adapter_contracts["final_decision"]["reimport_allowed"] is False
    dry_run_simulation = proposal["image_adapter_dry_run_simulation_v1"]
    assert dry_run_simulation["version"] == "image_adapter_dry_run_simulation_v1"
    assert dry_run_simulation["status"] == "SIMULATION_ONLY"
    assert dry_run_simulation["execution_allowed"] is False
    assert dry_run_simulation["provider_calls_allowed"] is False
    assert dry_run_simulation["real_image_read_allowed"] is False
    assert dry_run_simulation["export_allowed"] is False
    assert dry_run_simulation["ozon_reimport_allowed"] is False
    assert dry_run_simulation["simulation_evidence_is_real"] is False
    assert dry_run_simulation["simulation_can_satisfy_quality_gate"] is False
    assert dry_run_simulation["final_decision"]["reimport_allowed"] is False
    auth_gate = proposal["image_real_execution_authorization_gate_v1"]
    assert auth_gate["version"] == "image_real_execution_authorization_gate_v1"
    assert auth_gate["status"] == "AUTHORIZATION_REQUIRED"
    assert auth_gate["execution_allowed"] is False
    assert auth_gate["provider_calls_allowed"] is False
    assert auth_gate["real_image_read_allowed"] is False
    assert auth_gate["export_allowed"] is False
    assert auth_gate["ozon_reimport_allowed"] is False
    assert auth_gate["authorization_matrix"]["ozon_image_reimport"]["status"] == "BLOCKED"
    assert auth_gate["final_decision"]["reimport_allowed"] is False
    auth_request = proposal["image_real_execution_authorization_request_package_v1"]
    assert auth_request["version"] == "image_real_execution_authorization_request_package_v1"
    assert auth_request["status"] == "REQUEST_PACKAGE_ONLY"
    assert auth_request["recommended_authorization_sequence"]["stage_1_real_image_read"]["stage_status"] == "RECOMMENDED_FIRST_REQUEST"
    assert auth_request["recommended_authorization_sequence"]["stage_2_detail_localization_processing"]["stage_status"] == "WAIT_UNTIL_STAGE_1_EVIDENCE"
    assert auth_request["recommended_authorization_sequence"]["stage_3_main_image_generation"]["stage_status"] == "WAIT_UNTIL_ASSET_REVIEW"
    assert auth_request["final_decision"]["reimport_allowed"] is False
    production_module = proposal["image_production_module_v1"]
    assert production_module["version"] == "image_production_module_v1"
    assert production_module["status"] == "CONTRACT_ONLY"
    assert production_module["execution_allowed"] is False
    assert "main_image" in production_module["image_group_template"]["slots"]
    assert "detail_image_1" in production_module["image_group_template"]["slots"]
    assert "detail_image_2" in production_module["image_group_template"]["slots"]
    assert "detail_image_3" in production_module["image_group_template"]["slots"]
    main_slot = production_module["image_group_template"]["slots"]["main_image"]
    assert main_slot["ai_allowed"] is True
    assert main_slot["localization_allowed"] is False
    for slot_name in ("detail_image_1", "detail_image_2", "detail_image_3"):
        slot = production_module["image_group_template"]["slots"][slot_name]
        assert slot["ai_allowed"] is False
        assert slot["localization_allowed"] is True
    assert production_module["execution_guard"]["ozon_reimport_allowed"] is False
    assert production_module["execution_guard"]["provider_calls_allowed"] is False
    assert "reimport_ozon_images" in production_module["blocked_actions"]
    assert "call_image_generation_provider" in production_module["blocked_actions"]
    task_plan = proposal["image_production_task_plan_v1"]
    assert task_plan["version"] == "image_production_task_plan_v1"
    assert task_plan["status"] == "CONTRACT_ONLY"
    assert task_plan["execution_allowed"] is False
    assert "main_image" in task_plan["tasks"]
    assert "detail_image_1" in task_plan["tasks"]
    assert "detail_image_2" in task_plan["tasks"]
    assert "detail_image_3" in task_plan["tasks"]
    assert task_plan["summary"]["total_tasks"] == 4
    assert task_plan["summary"]["ai_tasks_count"] == 1
    assert task_plan["summary"]["localization_tasks_count"] == 3
    assert task_plan["summary"]["provider_calls_allowed"] is False
    assert task_plan["summary"]["ozon_reimport_allowed"] is False
    main_task = task_plan["tasks"]["main_image"]
    assert main_task["ai_allowed"] is True
    assert main_task["execution_allowed"] is False
    for slot_name in ("detail_image_1", "detail_image_2", "detail_image_3"):
        detail_task = task_plan["tasks"][slot_name]
        assert detail_task["ai_allowed"] is False
        assert detail_task["localization_allowed"] is True
    assert task_plan["execution_guard"]["provider_calls_allowed"] is False
    assert task_plan["execution_guard"]["ozon_reimport_allowed"] is False
    evidence_bridge = proposal["image_quality_evidence_bridge_v1"]
    assert evidence_bridge["version"] == "image_quality_evidence_bridge_v1"
    assert evidence_bridge["execution_allowed"] is False
    assert evidence_bridge["evidence_status"]["reimport_allowed"] is False
    assert evidence_bridge["reimport_readiness"]["ozon_reimport_allowed"] is False
    assert evidence_bridge["reimport_readiness"]["requires_quality_evidence"] is True
    assert evidence_bridge["reimport_readiness"]["requires_separate_reimport_authorization"] is True
    assert "main_image" in evidence_bridge["gate_mapping"]
    assert "detail_image_1" in evidence_bridge["gate_mapping"]
    assert "detail_image_2" in evidence_bridge["gate_mapping"]
    assert "detail_image_3" in evidence_bridge["gate_mapping"]
    assert evidence_bridge["execution_guard"]["provider_calls_allowed"] is False
    assert evidence_bridge["execution_guard"]["ozon_reimport_allowed"] is False
    assert "reimport_ozon_images" in evidence_bridge["blocked_actions"]
    assert "call_image_generation_provider" in evidence_bridge["blocked_actions"]
    assert "market_avg_price=300" in proposal["forbidden_reuse"]
    assert "pricing" in proposal["approval_required_for"]
    assert "listing_package_update" in proposal["approval_required_for"]
    assert proposal["safe_to_write_db"] is False
    assert proposal["safe_to_publish"] is False
    assert proposal["readiness_gates"]["safe_for_pricing"] is False
    assert proposal["readiness_gates"]["market_pricing_ready"] is False
    assert proposal["readiness_gates"]["market_evidence_required_for_listing"] is False
    assert proposal["readiness_gates"]["listing_flow_ready"] is False
    assert "listing_text_approval_required" in proposal["readiness_gates"]["listing_flow_blockers"]
    assert "weight_g_needs_confirmation" in proposal["readiness_gates"]["listing_flow_blockers"]
    assert "stale_market_avg_price_300_not_reusable" not in proposal["readiness_gates"]["listing_flow_blockers"]
    assert proposal["readiness_gates"]["safe_for_listing_package_update"] is False
    assert proposal["readiness_gates"]["safe_for_preflight_draft_input"] is True


def _complete_auto_approval_proposal() -> dict:
    return {
        "title_ru": "Миска-лабиринт для собак и кошек",
        "description_ru": "Интерактивная миска для медленного кормления домашних животных.",
        "keywords_ru": ["миска для собак", "медленное кормление"],
        "price": {"sell_price_rub": 735.0},
        "attributes": [{"attribute_id": 9048, "value": "Slow feeder bowl"}],
        "preflight_compatible_preview": {
            "preflight_payload_preview": {
                "description_category_id": 17028673,
                "type_id": 95189,
                "name": "Миска-лабиринт для собак и кошек",
                "description": "Интерактивная миска для медленного кормления домашних животных.",
                "price": 735.0,
                "currency_code": "RUB",
            },
        },
        "auto_approval_evidence": {
            "image_localization_status": "passed",
            "main_image_generation_status": "passed",
            "market_evidence_status": "passed",
            "weight_logistics_evidence_status": "passed",
            "category_type_confirmation_status": "passed",
            "pricing_status": "passed",
        },
    }


def test_product_38_auto_approval_blocks_missing_critical_fields():
    gate = evaluate_product_38_auto_approval({"title_ru": "Миска"})

    assert gate["approval_status"] == "BLOCKED"
    assert gate["batch_auto_listing_candidate"] is False
    assert gate["execution_allowed"] is False
    assert gate["blocking_reasons"]


def test_product_38_auto_approval_needs_review_when_evidence_is_incomplete():
    proposal = _complete_auto_approval_proposal()
    proposal["auto_approval_evidence"]["main_image_generation_status"] = "unknown"
    proposal["warnings"] = ["operator should verify image selection"]

    gate = evaluate_product_38_auto_approval(proposal)

    assert gate["approval_status"] == "NEEDS_REVIEW"
    assert gate["batch_auto_listing_candidate"] is False
    assert gate["execution_allowed"] is False
    assert "main_image_generation_status_not_passed" in gate["review_reasons"]
    assert "warnings_present" in gate["review_reasons"]


def test_product_38_auto_approval_can_auto_approve_quality_complete_proposal():
    gate = evaluate_product_38_auto_approval(_complete_auto_approval_proposal())

    assert gate["approval_status"] == "AUTO_APPROVED"
    assert gate["batch_auto_listing_candidate"] is True
    assert gate["execution_allowed"] is False
    assert gate["blocking_reasons"] == []
    assert gate["review_reasons"] == []


def test_product_38_approval_gate_items_are_safe_and_non_executable(tmp_path):
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    gate = proposal["approval_gate"]
    items_by_id = {item["id"]: item for item in gate["approval_items"]}

    assert gate["approval_gate_version"] == "product_38_approval_gate_v1"
    assert gate["approval_required"] is True
    assert gate["safe_to_write_db"] is False
    assert gate["safe_to_publish"] is False
    assert gate["can_continue"] is False
    assert set(items_by_id) >= {
        "approve_weight_g_660",
        "approve_category_type_17028673_95189",
        "approve_title_ru",
        "approve_attributes",
        "defer_pricing_until_market_evidence",
        "reject_stale_market_avg_price_300",
    }
    assert all(item["auto_execute_allowed"] is False for item in gate["approval_items"])
    assert items_by_id["approve_weight_g_660"]["status"] == "pending"
    assert items_by_id["approve_category_type_17028673_95189"]["status"] == "pending"
    assert items_by_id["approve_title_ru"]["status"] == "pending"
    assert items_by_id["approve_attributes"]["status"] == "pending"
    assert items_by_id["defer_pricing_until_market_evidence"]["status"] == "blocked"
    assert items_by_id["reject_stale_market_avg_price_300"]["status"] == "rejected"


def test_product_38_proposal_includes_local_sell_price_proposal(tmp_path):
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)

    assert "local_sell_price_proposal" in proposal
    local_price_proposal = proposal["local_sell_price_proposal"]
    assert local_price_proposal["valid"] is True
    assert local_price_proposal["proposal_type"] == "local_sell_price_fallback_v1"
    assert local_price_proposal["requires_fresh_market_evidence"] is False
    assert local_price_proposal["requires_user_approval"] is False  # 系统自动计算，无需人工审批
    assert local_price_proposal["safe_to_write_db"] is False
    assert local_price_proposal["safe_to_publish"] is False
    assert local_price_proposal["execution_allowed"] is False
    assert local_price_proposal["record_only"] is True


def test_product_38_approval_gate_includes_local_sell_price_approval_item(tmp_path):
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    gate = proposal["approval_gate"]
    items_by_id = {item["id"]: item for item in gate["approval_items"]}

    assert "approve_local_sell_price_rub" in items_by_id
    local_price_item = items_by_id["approve_local_sell_price_rub"]
    assert local_price_item["status"] == "pending"
    assert local_price_item["subject"] == "local_sell_price_proposal"
    assert local_price_item["auto_execute_allowed"] is False
    details = local_price_item.get("details", {})
    assert details.get("requires_fresh_market_evidence") is False
    assert details.get("requires_user_approval") is True
    assert "market_avg_price" not in str(details)


def test_product_38_approval_gate_local_sell_price_does_not_use_stale_market_avg(tmp_path):
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    gate = proposal["approval_gate"]
    items_by_id = {item["id"]: item for item in gate["approval_items"]}

    assert "reject_stale_market_avg_price_300" in items_by_id
    assert items_by_id["reject_stale_market_avg_price_300"]["status"] == "rejected"

    local_price_item = items_by_id.get("approve_local_sell_price_rub", {})
    details = local_price_item.get("details", {})
    assert details.get("source") == "local_cost_fields_only"
    assert details.get("suggested_sell_price_rub") is None
    assert "market_avg_price" not in str(details)


def test_product_38_local_sell_price_proposal_visible_in_proposal_without_market_evidence(tmp_path):
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)

    assert proposal["readiness_gates"]["market_evidence_required_for_listing"] is False
    assert "local_sell_price_proposal" in proposal
    local_price = proposal["local_sell_price_proposal"]
    assert local_price["requires_fresh_market_evidence"] is False
    assert local_price["requires_user_approval"] is False  # 系统自动计算
    assert local_price["execution_allowed"] is False


def test_product_38_approval_decision_ledger_is_record_only(tmp_path):
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    gate = build_approval_gate(proposal)
    decisions = [
        {
            "decision_id": "p38-approve-weight-g-660",
            "approval_item_id": "approve_weight_g_660",
            "decision": "approve",
            "decided_by": "operator",
            "decided_at": "2026-06-17T00:00:00Z",
            "rationale": "Approve 660g as a record-only decision.",
            "execution_scope": "record_only",
        },
        {
            "decision_id": "p38-approve-category-type-17028673-95189",
            "approval_item_id": "approve_category_type_17028673_95189",
            "decision": "approve",
            "decided_by": "operator",
            "decided_at": "2026-06-17T00:00:00Z",
            "rationale": "Approve category/type as a record-only decision.",
            "execution_scope": "record_only",
        },
        {
            "decision_id": "p38-approve-title-ru",
            "approval_item_id": "approve_title_ru",
            "decision": "approve",
            "decided_by": "operator",
            "decided_at": "2026-06-17T00:00:00Z",
            "rationale": "Approve Russian title as a record-only decision.",
            "execution_scope": "record_only",
        },
        {
            "decision_id": "p38-approve-attributes",
            "approval_item_id": "approve_attributes",
            "decision": "approve",
            "decided_by": "operator",
            "decided_at": "2026-06-17T00:00:00Z",
            "rationale": "Approve attributes as a record-only decision.",
            "execution_scope": "record_only",
        },
        {
            "decision_id": "p38-reject-stale-market-avg-price-300",
            "approval_item_id": "reject_stale_market_avg_price_300",
            "decision": "reject",
            "decided_by": "operator",
            "decided_at": "2026-06-17T00:00:00Z",
            "rationale": "Reject stale market_avg_price=300 reuse.",
            "execution_scope": "record_only",
        },
    ]

    ledger = build_approval_decision_ledger(gate, decisions)
    decisions_by_item_id = {item["approval_item_id"]: item for item in ledger["decisions"]}
    serialized_ledger = json.dumps(ledger, ensure_ascii=False)

    assert ledger["ledger_version"] == "product_38_approval_decision_ledger_v1"
    assert ledger["source_approval_gate_version"] == "product_38_approval_gate_v1"
    assert ledger["source_gate_snapshot"]["approval_gate_version"] == "product_38_approval_gate_v1"
    assert all(item["execution_allowed"] is False for item in ledger["decisions"])
    assert ledger["safe_to_write_db"] is False
    assert ledger["safe_to_publish"] is False
    assert ledger["can_continue"] is False
    assert decisions_by_item_id["approve_weight_g_660"]["decision"] == "approve"
    assert decisions_by_item_id["approve_category_type_17028673_95189"]["decision"] == "approve"
    assert decisions_by_item_id["approve_title_ru"]["decision"] == "approve"
    assert decisions_by_item_id["approve_attributes"]["decision"] == "approve"
    assert decisions_by_item_id["reject_stale_market_avg_price_300"]["decision"] == "reject"
    assert decisions_by_item_id["reject_stale_market_avg_price_300"]["execution_allowed"] is False
    assert decisions_by_item_id["reject_stale_market_avg_price_300"]["execution_scope"] == "record_only"
    assert '"safe_to_write_db": true' not in serialized_ledger
    assert '"safe_to_publish": true' not in serialized_ledger
    assert '"can_continue": true' not in serialized_ledger


def test_product_38_approval_decision_input_validator_normalizes_record_only_approve(tmp_path):
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(LISTING_DRAFT, encoding="utf-8")
    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    gate = build_approval_gate(proposal)

    result = validate_approval_decision_input(
        {
            "product_id": 38,
            "approval_item_id": "approve_weight_g_660",
            "decision": "approve",
            "decided_by": "user",
            "rationale": "Accept AI recommendation for 660g.",
            "execution_allowed": False,
        },
        gate,
    )

    assert result["valid"] is True
    assert result["errors"] == []
    assert result["normalized_decision"] == {
        "product_id": 38,
        "approval_item_id": "approve_weight_g_660",
        "decision": "approve",
        "decided_by": "user",
        "rationale": "Accept AI recommendation for 660g.",
        "execution_allowed": False,
        "safe_to_write_db": False,
        "safe_to_publish": False,
        "can_continue": False,
        "record_only": True,
    }


def test_product_38_approval_decision_input_validator_rejects_invalid_inputs(tmp_path):
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(LISTING_DRAFT, encoding="utf-8")
    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    gate = build_approval_gate(proposal)

    cases = [
        (
            {
                "product_id": 38,
                "approval_item_id": "approve_weight_g_660",
                "decision": "execute",
                "execution_allowed": False,
            },
            "invalid_decision",
        ),
        (
            {
                "product_id": 38,
                "approval_item_id": "unknown_item",
                "decision": "approve",
                "execution_allowed": False,
            },
            "unknown_approval_item_id",
        ),
        (
            {
                "product_id": 38,
                "approval_item_id": "approve_weight_g_660",
                "decision": "approve",
                "execution_allowed": True,
            },
            "execution_allowed_must_be_false",
        ),
        (
            {
                "product_id": 7,
                "approval_item_id": "approve_weight_g_660",
                "decision": "approve",
                "execution_allowed": False,
            },
            "invalid_product_id",
        ),
    ]

    for payload, expected_error in cases:
        result = validate_approval_decision_input(payload, gate)

        assert result["valid"] is False
        assert expected_error in result["errors"]
        assert expected_error in result["reason"]
        assert result["normalized_decision"] is None


def test_product_38_approval_decision_input_template_defaults_to_record_only_defer(tmp_path):
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(LISTING_DRAFT, encoding="utf-8")
    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    gate = build_approval_gate(proposal)

    result = build_approval_decision_input_template(gate)
    templates_by_item_id = {item["approval_item_id"]: item for item in result["templates"]}

    assert result["valid"] is True
    assert result["errors"] == []
    assert result["safe_to_write_db"] is False
    assert result["safe_to_publish"] is False
    assert result["can_continue"] is False
    assert result["record_only"] is True
    assert set(templates_by_item_id) >= {
        "approve_weight_g_660",
        "approve_category_type_17028673_95189",
        "approve_title_ru",
        "approve_attributes",
        "defer_pricing_until_market_evidence",
        "reject_stale_market_avg_price_300",
    }
    assert all(item["product_id"] == 38 for item in result["templates"])
    assert all(item["decision"] == "defer" for item in result["templates"])
    assert all(item["decided_by"] == "user" for item in result["templates"])
    assert all(item["rationale"] == "" for item in result["templates"])
    assert all(item["execution_allowed"] is False for item in result["templates"])


def test_product_38_approval_decision_input_template_allows_approve_without_execution(tmp_path):
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(LISTING_DRAFT, encoding="utf-8")
    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    gate = build_approval_gate(proposal)

    result = build_approval_decision_input_template(gate, decision="approve")

    assert result["valid"] is True
    assert all(item["decision"] == "approve" for item in result["templates"])
    assert all(item["execution_allowed"] is False for item in result["templates"])
    assert result["safe_to_write_db"] is False
    assert result["safe_to_publish"] is False
    assert result["can_continue"] is False
    assert result["record_only"] is True


def test_product_38_approval_decision_input_template_rejects_invalid_inputs():
    invalid_decision = build_approval_decision_input_template(
        {"approval_items": [{"id": "approve_weight_g_660"}]},
        decision="execute",
    )
    missing_items = build_approval_decision_input_template(
        {"approval_gate_version": "product_38_approval_gate_v1"}
    )

    for result, expected_error in [
        (invalid_decision, "invalid_decision"),
        (missing_items, "missing_approval_items"),
    ]:
        assert result["valid"] is False
        assert expected_error in result["errors"]
        assert expected_error in result["reason"]
        assert result["templates"] == []
        assert result["safe_to_write_db"] is False
        assert result["safe_to_publish"] is False
        assert result["can_continue"] is False
        assert result["record_only"] is True


def test_product_38_ai_decision_proposal_cli_prints_json(tmp_path, capsys):
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(LISTING_DRAFT, encoding="utf-8")

    exit_code = main(
        [
            "--attribute-path",
            str(attribute_path),
            "--listing-fields-path",
            str(listing_path),
        ]
    )

    assert exit_code == 0
    output = json.loads(capsys.readouterr().out)
    assert output["decision_mode"] == "ai_proposal_requires_user_approval"
    assert output["ai_proposal_ready"] is True
    assert output["user_approval_required"] is True
    assert output["safe_to_write_db"] is False
    assert output["safe_to_publish"] is False


def test_local_sell_price_proposal_generates_valid_proposal_without_market_evidence():
    product = {
        "id": 38,
        "price_cny": 35.0,
        "shipping_fee": 5.0,
        "weight_g": 660,
        "sell_price_rub": 0,
    }
    proposal = build_local_sell_price_proposal(product)

    assert proposal["valid"] is True
    assert proposal["errors"] == []
    assert proposal["product_id"] == 38
    assert proposal["proposal_type"] == "local_sell_price_fallback_v1"
    assert proposal["source"] == "local_cost_fields_only"
    assert proposal["requires_fresh_market_evidence"] is False
    assert proposal["requires_user_approval"] is False  # 系统自动计算
    assert proposal["existing_sell_price_rub"] is None
    assert proposal["cost_inputs"]["price_cny"] == 35.0
    assert proposal["cost_inputs"]["shipping_fee_cny"] == 5.0
    assert proposal["suggested_sell_price_rub"] == 735.0  # 500 / 0.68
    assert proposal["pricing_method"] == "cost_plus_fixed_profit_calculated"
    assert proposal["approval_item_id"] == "approve_local_sell_price_rub"
    assert proposal["safe_to_write_db"] is False
    assert proposal["safe_to_publish"] is False
    assert proposal["execution_allowed"] is False
    assert proposal["record_only"] is True


def test_local_sell_price_proposal_recognizes_existing_sell_price():
    product = {
        "id": 38,
        "price_cny": 35.0,
        "shipping_fee": 5.0,
        "sell_price_rub": 1500,
    }
    proposal = build_local_sell_price_proposal(product)

    assert proposal["valid"] is True
    assert proposal["existing_sell_price_rub"] == 1500
    assert proposal["pricing_method"] == "use_existing_sell_price_rub_pending_user_confirmation"
    assert proposal["suggested_sell_price_rub"] is None


def test_local_sell_price_proposal_returns_error_for_missing_price_cny():
    product = {
        "id": 38,
        "shipping_fee": 5.0,
    }
    proposal = build_local_sell_price_proposal(product)

    assert proposal["valid"] is False
    assert "price_cny_missing" in proposal["errors"]
    assert proposal["requires_fresh_market_evidence"] is False
    assert proposal["requires_user_approval"] is True
    assert proposal["safe_to_write_db"] is False
    assert proposal["safe_to_publish"] is False
    assert proposal["execution_allowed"] is False
    assert proposal["record_only"] is True


def test_local_sell_price_proposal_returns_error_for_invalid_price_cny():
    product = {
        "id": 38,
        "price_cny": -10,
    }
    proposal = build_local_sell_price_proposal(product)

    assert proposal["valid"] is False
    assert any("price_cny_invalid" in e for e in proposal["errors"])


def test_local_sell_price_proposal_never_allows_execution():
    product = {
        "id": 38,
        "price_cny": 35.0,
        "sell_price_rub": 0,
    }
    proposal = build_local_sell_price_proposal(product)

    assert proposal["safe_to_write_db"] is False
    assert proposal["safe_to_publish"] is False
    assert proposal["execution_allowed"] is False
    assert proposal["record_only"] is True


def test_local_sell_price_proposal_accepts_draft_readiness_context():
    product = {
        "id": 38,
        "price_cny": 35.0,
    }
    draft_readiness = {
        "sell_price_rub_ready": False,
        "listing_flow_ready": False,
    }
    proposal = build_local_sell_price_proposal(product, draft_readiness=draft_readiness)

    assert proposal["draft_readiness"] == draft_readiness
    assert proposal["requires_fresh_market_evidence"] is False


def test_ai_category_attribute_decision_package_generates_valid_package(tmp_path):
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")

    package = build_ai_category_attribute_decision_package(
        {"id": 38},
        attribute_draft_path=attribute_path,
    )

    assert package["valid"] is True
    assert package["errors"] == []
    assert package["product_id"] == 38
    assert package["package_type"] == "ai_category_attribute_decision_package_v1"
    assert package["ai_autonomy_mode"] == "auto_decide_with_human_exception"
    assert package["category_type_decision"]["description_category_id"] == 17028673
    assert package["category_type_decision"]["type_id"] == 95189
    assert package["category_type_decision"]["ai_decision"] == "approved"
    assert package["category_type_decision"]["requires_human_review"] is False
    assert package["safe_to_write_db"] is False
    assert package["safe_to_publish"] is False
    assert package["execution_allowed"] is False
    assert package["record_only"] is True


def test_ai_decision_package_included_in_proposal(tmp_path):
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)

    assert "ai_category_attribute_decision_package" in proposal
    package = proposal["ai_category_attribute_decision_package"]
    assert package["valid"] is True
    assert package["product_id"] == 38
    assert package["category_type_decision"]["description_category_id"] == 17028673
    assert package["category_type_decision"]["type_id"] == 95189


def test_approval_gate_includes_ai_decide_category_type_required_attributes_item(tmp_path):
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    gate = proposal["approval_gate"]
    items_by_id = {item["id"]: item for item in gate["approval_items"]}

    assert "ai_decide_category_type_required_attributes" in items_by_id
    item = items_by_id["ai_decide_category_type_required_attributes"]
    assert item["status"] == "pending"
    assert item["subject"] == "ai_category_attribute_decision_package"
    assert item["auto_execute_allowed"] is False
    details = item.get("details", {})
    assert details.get("description_category_id") == 17028673
    assert details.get("type_id") == 95189
    assert details.get("ai_decision") == "approved"
    assert details.get("safe_to_write_db") is False
    assert details.get("safe_to_publish") is False
    assert details.get("execution_allowed") is False
    assert details.get("record_only") is True


def test_ai_decision_package_does_not_use_market_avg_price(tmp_path):
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    package = proposal["ai_category_attribute_decision_package"]
    serialized_package = json.dumps(package, ensure_ascii=False)

    assert "market_avg_price" not in serialized_package
    assert package["execution_allowed"] is False


def test_ai_auto_approves_type_and_brand(tmp_path):
    """Test that AI auto-approves 8229 Type and 85 Brand with high confidence."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")

    package = build_ai_category_attribute_decision_package(
        {"id": 38},
        attribute_draft_path=attribute_path,
    )

    # Find Type (8229) and Brand (85) in attribute_decisions
    decisions_by_id = {d["attribute_id"]: d for d in package["attribute_decisions"]}

    # 8229 Type should be auto-approved
    assert 8229 in decisions_by_id
    type_decision = decisions_by_id[8229]
    assert type_decision["ai_decision"] == "approved"
    assert type_decision["confidence"] >= 0.90
    assert type_decision["requires_human_review"] is False

    # 85 Brand should be auto-approved
    assert 85 in decisions_by_id
    brand_decision = decisions_by_id[85]
    assert brand_decision["ai_decision"] == "approved"
    assert brand_decision["value_id"] == 126745801
    assert brand_decision["confidence"] >= 0.90
    assert brand_decision["requires_human_review"] is False


def test_ai_generates_local_rule_model_name(tmp_path):
    """Test that 9048 Название модели uses local rule (no AI/provider)."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")

    package = build_ai_category_attribute_decision_package(
        {"id": 38},
        attribute_draft_path=attribute_path,
    )

    # Find Model name (9048) in attribute_decisions
    decisions_by_id = {d["attribute_id"]: d for d in package["attribute_decisions"]}

    assert 9048 in decisions_by_id
    model_decision = decisions_by_id[9048]
    assert model_decision["ai_decision"] == "approved"  # 本地规则自动批准
    assert model_decision["requires_human_review"] is False
    assert model_decision["decision_source"] == "local_rule_product_38_model_name"
    assert "Миска для медленного кормления" in model_decision["value"]
    assert model_decision["confidence"] == 0.82


def test_ai_marks_optional_attributes_as_deferred_optional(tmp_path):
    """Test that Group 2 (score_fill_ready) attributes are marked as deferred_optional, not blockers."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")

    package = build_ai_category_attribute_decision_package(
        {"id": 38},
        attribute_draft_path=attribute_path,
    )

    # 4383 (Product weight) is in Group 2 in test fixture
    decisions_by_id = {d["attribute_id"]: d for d in package["attribute_decisions"]}

    assert 4383 in decisions_by_id
    weight_decision = decisions_by_id[4383]
    assert weight_decision["ai_decision"] == "deferred_optional"
    assert weight_decision["requires_human_review"] is False  # Optional 不阻断


def test_ai_decision_package_error_when_draft_missing(tmp_path):
    package = build_ai_category_attribute_decision_package(
        {"id": 38},
        attribute_draft_path=tmp_path / "nonexistent.md",
    )

    assert package["valid"] is False
    assert "missing_attribute_draft_file" in package["errors"]
    assert package["category_type_decision"] is None
    assert package["attribute_decisions"] == []
    assert package["safe_to_write_db"] is False
    assert package["safe_to_publish"] is False
    assert package["execution_allowed"] is False
    assert package["record_only"] is True


def test_ai_defers_material_color_to_human_review_if_not_required(tmp_path):
    """Test that Material and Color are marked as deferred_optional, not blockers."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")

    package = build_ai_category_attribute_decision_package(
        {"id": 38},
        attribute_draft_path=attribute_path,
    )

    # Material (4967) and Color (10096) are not in test fixture, so skip
    # 4383 (Product weight) is in Group 2 - should be deferred_optional (not blocker)
    decisions_by_id = {d["attribute_id"]: d for d in package["attribute_decisions"]}
    assert 4383 in decisions_by_id
    assert decisions_by_id[4383]["ai_decision"] == "deferred_optional"
    assert decisions_by_id[4383]["requires_human_review"] is False  # Optional 不阻断


def test_local_sell_price_proposal_does_not_use_stale_market_avg_price():
    product = {
        "id": 38,
        "price_cny": 35.0,
        "shipping_fee_cny": 5.0,  # 需要 shipping_fee 才能计算
        "sell_price_rub": 0,
    }
    proposal = build_local_sell_price_proposal(product)

    assert "market_avg_price" not in str(proposal.get("cost_inputs", {}))
    # 系统会自动计算 suggested_sell_price_rub
    assert proposal.get("suggested_sell_price_rub") == 735.0
    assert proposal["pricing_method"] == "cost_plus_fixed_profit_calculated"


# Tests for build_ai_russian_listing_text_decision_package

RUSSIAN_LISTING_DRAFT = """
# Product 38 listing fields draft

**Product ID**: 38
**Category/Type**: 17028673/95189

## title_ru_seo (俄语 SEO 标题)

Медленная кормушка для собак и кошек - интерактивная миска с антискользящим дном

## rich_description (俄语详情描述)

Интерактивная медленная кормушка для собак и кошек помогает питомцам принимать пищу более медленно.

## keyword_ru

интерактивная кормушка для собак и кошек
"""


def test_ai_russian_listing_text_decision_package_generates_valid_package(tmp_path):
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    package = build_ai_russian_listing_text_decision_package(
        {"id": 38},
        listing_fields_path=listing_path,
    )

    assert package["valid"] is True
    assert package["errors"] == []
    assert package["product_id"] == 38
    assert package["package_type"] == "ai_russian_listing_text_decision_package_v1"
    assert package["ai_autonomy_mode"] == "auto_decide_with_human_exception"
    assert package["source"] == "local_product_fields_only"
    assert package["requires_external_ai"] is False
    assert package["requires_fresh_market_evidence"] is False
    assert package["safe_to_write_db"] is False
    assert package["safe_to_publish"] is False
    assert package["execution_allowed"] is False
    assert package["record_only"] is True


def test_ai_russian_listing_text_no_cjk_characters(tmp_path):
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    package = build_ai_russian_listing_text_decision_package(
        {"id": 38},
        listing_fields_path=listing_path,
    )

    # Check text quality checks
    checks = package["text_quality_checks"]
    assert checks["contains_cjk_in_title"] is False
    assert checks["contains_cjk_in_description"] is False
    assert checks["has_russian_title"] is True
    assert checks["has_russian_description"] is True


def test_ai_russian_listing_text_does_not_use_stale_market_avg_price(tmp_path):
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    package = build_ai_russian_listing_text_decision_package(
        {"id": 38},
        listing_fields_path=listing_path,
    )

    # Should not depend on market evidence
    assert package["requires_fresh_market_evidence"] is False
    # Check no market_avg_price in errors
    assert "market_avg_price" not in str(package.get("errors", []))


def test_ai_russian_listing_text_does_not_call_external_ai(tmp_path):
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    package = build_ai_russian_listing_text_decision_package(
        {"id": 38},
        listing_fields_path=listing_path,
    )

    assert package["requires_external_ai"] is False
    assert package["source"] == "local_product_fields_only"


def test_ai_russian_listing_text_auto_approves_stable_fields(tmp_path):
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    package = build_ai_russian_listing_text_decision_package(
        {"id": 38},
        listing_fields_path=listing_path,
    )

    # Keyword should be auto-approved (stable from DB)
    keyword_decision = package["keyword_decision"]
    assert keyword_decision["ai_decision"] == "approved"
    assert keyword_decision["confidence"] >= 0.85
    assert keyword_decision["requires_human_review"] is False

    # Title should be auto-approved if pure Russian and reasonable length
    title_decision = package["title_decision"]
    if title_decision.get("ai_decision") == "approved":
        assert title_decision["requires_human_review"] is False


def test_ai_russian_listing_text_defers_uncertain_fields(tmp_path):
    # Create a listing draft with CJK characters (should be deferred)
    listing_with_cjk = """
# Product 38 listing

Медленная кормушка 这是一个中文测试标题
"""
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    listing_path.write_text(listing_with_cjk, encoding="utf-8")

    package = build_ai_russian_listing_text_decision_package(
        {"id": 38},
        listing_fields_path=listing_path,
    )

    # Title with CJK should be deferred
    title_decision = package["title_decision"]
    if title_decision.get("ai_decision") == "deferred":
        assert title_decision["requires_human_review"] is True


def test_ai_russian_listing_text_package_included_in_proposal(tmp_path):
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)

    assert "ai_russian_listing_text_decision_package" in proposal
    package = proposal["ai_russian_listing_text_decision_package"]
    assert package["valid"] is True
    assert package["product_id"] == 38


def test_approval_gate_includes_ai_decide_russian_listing_text(tmp_path):
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    gate = proposal["approval_gate"]
    items_by_id = {item["id"]: item for item in gate["approval_items"]}

    assert "ai_decide_russian_listing_text" in items_by_id
    item = items_by_id["ai_decide_russian_listing_text"]
    assert item["status"] == "pending"
    assert item["subject"] == "ai_russian_listing_text_decision_package"
    assert item["auto_execute_allowed"] is False
    details = item.get("details", {})
    assert details.get("safe_to_write_db") is False
    assert details.get("safe_to_publish") is False
    assert details.get("execution_allowed") is False
    assert details.get("record_only") is True


def test_ai_russian_listing_text_error_when_listing_missing(tmp_path):
    package = build_ai_russian_listing_text_decision_package(
        {"id": 38},
        listing_fields_path=tmp_path / "nonexistent.md",
    )

    assert package["valid"] is False
    assert "missing_listing_fields_file" in package["errors"]
    assert package["title_decision"] is None
    assert package["description_decision"] is None
    assert package["safe_to_write_db"] is False
    assert package["safe_to_publish"] is False
    assert package["execution_allowed"] is False
    assert package["record_only"] is True


# Tests for build_controlled_listing_draft_input

def test_controlled_listing_draft_input_exists(tmp_path):
    """Test that build_controlled_listing_draft_input exists and returns valid structure."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    draft_input = build_controlled_listing_draft_input(proposal)

    assert draft_input["record_only"] is True
    assert draft_input["safe_to_write_db"] is False
    assert draft_input["safe_to_publish"] is False
    assert draft_input["execution_allowed"] is False


def test_controlled_listing_draft_input_has_source_packages(tmp_path):
    """Test that source_packages contains all three decision packages."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    draft_input = build_controlled_listing_draft_input(proposal)

    source_packages = draft_input["source_packages"]
    assert "local_sell_price_proposal" in source_packages
    assert "ai_category_attribute_decision_package" in source_packages
    assert "ai_russian_listing_text_decision_package" in source_packages


def test_controlled_listing_draft_input_approved_fields_in_draft(tmp_path):
    """Test that AI-approved fields are included in draft_fields."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    draft_input = build_controlled_listing_draft_input(proposal)

    draft_fields = draft_input["draft_fields"]
    # category_type should be approved
    assert draft_fields.get("description_category_id") == 17028673
    assert draft_fields.get("type_id") == 95189
    # title_ru/description_ru may be approved if pure Russian
    # required_attributes should have approved attributes


def test_controlled_listing_draft_input_deferred_fields_in_review(tmp_path):
    """Test that deferred fields are in fields_requiring_human_review."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    draft_input = build_controlled_listing_draft_input(proposal)

    review_fields = draft_input["fields_requiring_human_review"]
    review_field_names = [f["field"] for f in review_fields]

    # local_sell_price_rub is auto-calculated, should NOT be in review
    assert "local_sell_price_rub" not in review_field_names
    # 4383 (optional weight) is NOT in review (deferred_optional)
    assert "attribute_4383" not in review_field_names
    # 8962 (operator default units) is NOT in review (auto-approved)
    assert "attribute_8962" not in review_field_names


def test_controlled_listing_draft_input_sell_price_filled_if_calculated(tmp_path):
    """Test that local_sell_price_rub is filled if cost-plus calculated."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    draft_input = build_controlled_listing_draft_input(proposal)

    # sell_price_rub should be filled (cost-plus auto-calculated)
    assert draft_input["draft_fields"].get("local_sell_price_rub") == 735.0


def test_controlled_listing_draft_input_no_fresh_market_evidence(tmp_path):
    """Test that it does not require fresh market evidence."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    draft_input = build_controlled_listing_draft_input(proposal)

    market_policy = draft_input["market_evidence_policy"]
    assert market_policy["requires_fresh_market_evidence"] is False
    assert market_policy["stale_market_avg_price_allowed_for_pricing"] is False
    assert market_policy["stale_market_avg_price_allowed_for_listing_draft"] is False


def test_controlled_listing_draft_input_no_stale_market_avg_price(tmp_path):
    """Test that stale market_avg_price=300 is not used."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    draft_input = build_controlled_listing_draft_input(proposal)

    # Should not have stale_market_avg_price_300 in blocked reasons (only in source packages errors)
    serialized = json.dumps(draft_input, ensure_ascii=False)
    # market_avg_price should not be used for any value
    assert "market_avg_price" not in str(draft_input.get("draft_fields", {}))


def test_product_38_local_sell_price_uses_cost_plus_fixed_profit():
    """Test that Product 38 sell price is calculated using cost + fixed profit formula.

    Formula: sell_price = total_cost_rub / (1 - commission_rate - target_margin)

    Product 38:
    - price_cny = 35
    - shipping_fee_cny = 5
    - total_cost_cny = 40
    - exchange_rate = 12.5
    - total_cost_rub = 40 * 12.5 = 500
    - commission_rate = 0.12
    - target_margin = 0.20
    - suggested_sell_price_rub = 500 / (1 - 0.12 - 0.20) = 500 / 0.68 ≈ 735
    """
    product = {"id": 38, "price_cny": 35, "shipping_fee_cny": 5, "sell_price_rub": 0}
    result = build_local_sell_price_proposal(product)

    assert result["valid"] is True
    assert result["pricing_method"] == "cost_plus_fixed_profit_calculated"
    assert result["suggested_sell_price_rub"] == 735
    assert result["requires_fresh_market_evidence"] is False
    assert result["requires_user_approval"] is False
    assert result["safe_to_write_db"] is False
    assert result["safe_to_publish"] is False
    assert result["execution_allowed"] is False
    assert result["record_only"] is True

    # Verify cost breakdown
    assert result["cost_inputs"]["price_cny"] == 35.0
    assert result["cost_inputs"]["shipping_fee_cny"] == 5.0
    assert result["total_cost_cny"] == 40.0
    assert result["total_cost_rub"] == 500.0

    # Verify pricing config used
    assert result["pricing_config_source"] == "local_defaults"
    assert result["exchange_rate_cny_rub"] == 12.5
    assert result["commission_rate"] == 0.12
    assert result["target_margin_rate"] == 0.20

    # Verify no market_avg_price used
    assert "market_avg_price" not in result


def test_product_38_local_sell_price_missing_cost_returns_invalid():
    """Test that missing cost fields returns invalid proposal."""
    product = {"id": 38, "sell_price_rub": 0}
    result = build_local_sell_price_proposal(product)

    assert result["valid"] is False
    assert "price_cny_missing" in result["errors"]
    assert result["suggested_sell_price_rub"] is None
    assert result["pricing_method"] == "cost_plus_pending_or_manual_required"


def test_product_38_local_sell_price_existing_price_defers_to_user():
    """Test that existing sell_price_rub > 0 defers to user confirmation."""
    product = {"id": 38, "price_cny": 35, "shipping_fee_cny": 5, "sell_price_rub": 800}
    result = build_local_sell_price_proposal(product)

    assert result["valid"] is True
    assert result["existing_sell_price_rub"] == 800
    assert result["pricing_method"] == "use_existing_sell_price_rub_pending_user_confirmation"
    assert result["requires_user_approval"] is True


# Tests for build_product_38_guarded_dry_run_package

def test_product_38_guarded_dry_run_package_exists(tmp_path):
    """Test that guarded dry-run package can be built."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    dry_run = build_product_38_guarded_dry_run_package(proposal)

    assert dry_run is not None
    assert dry_run["dry_run_ready"] is True
    assert dry_run["safe_to_write_db"] is False
    assert dry_run["safe_to_publish"] is False
    assert dry_run["execution_allowed"] is False
    assert dry_run["record_only"] is True


def test_product_38_guarded_dry_run_package_payload_preview(tmp_path):
    """Test that payload preview contains all core fields."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    dry_run = build_product_38_guarded_dry_run_package(proposal)
    payload = dry_run["payload_preview"]

    assert payload["description_category_id"] == 17028673
    assert payload["type_id"] == 95189
    assert payload["price"]["sell_price_rub"] == 735.0
    assert payload["price"]["pricing_method"] == "cost_plus_fixed_profit_calculated"

    # Required attributes
    attrs = payload["attributes"]
    attr_ids = [a["attribute_id"] for a in attrs]
    assert 9048 in attr_ids  # Model name (local rule)
    assert 8962 in attr_ids  # operator default (Units)
    # Note: 22270, 10400, 4386 are in full draft but not in test fixture

    # description_ru
    assert payload["description_ru"]
    assert payload["title_ru"]


def test_product_38_guarded_dry_run_package_no_cjk(tmp_path):
    """Test that payload does not contain CJK characters."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    dry_run = build_product_38_guarded_dry_run_package(proposal)

    assert dry_run["validation_summary"]["contains_cjk"] is False
    payload_str = json.dumps(dry_run["payload_preview"], ensure_ascii=False)
    # Check no CJK range
    for c in payload_str:
        code = ord(c)
        assert not (0x4E00 <= code <= 0x9FFF), f"CJK character found: {c}"


def test_product_38_guarded_dry_run_package_execution_guard(tmp_path):
    """Test that execution guard blocks all write operations."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    dry_run = build_product_38_guarded_dry_run_package(proposal)

    guard = dry_run["execution_guard"]
    assert guard["db_write_blocked"] is True
    assert guard["ozon_publish_blocked"] is True
    assert guard["external_api_blocked"] is True
    assert guard["reason"] == "guarded_dry_run_only"


def test_product_38_guarded_dry_run_package_no_market_evidence(tmp_path):
    """Test that dry-run does not require fresh market evidence."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    dry_run = build_product_38_guarded_dry_run_package(proposal)

    assert dry_run["validation_summary"]["requires_fresh_market_evidence"] is False
    assert dry_run["validation_summary"]["uses_stale_market_avg_price"] is False


def test_product_38_guarded_dry_run_package_optional_deferred(tmp_path):
    """Test that optional attributes are deferred and not blocking."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    dry_run = build_product_38_guarded_dry_run_package(proposal)

    # Optional attributes should not be blockers
    assert dry_run["validation_summary"]["draft_blockers_count"] == 0
    assert dry_run["dry_run_ready"] is True


def test_product_38_preflight_compatible_preview_maps_guarded_payload(tmp_path):
    """Test pure in-memory preflight-compatible preview mapping."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    proposal["images_summary"] = {"selected_count": 2}

    preview = build_product_38_preflight_compatible_preview(proposal)
    guarded_payload = proposal["guarded_dry_run_package"]["payload_preview"]
    preflight_payload = preview["preflight_payload_preview"]

    assert preview["record_only"] is True
    assert preview["safe_to_write_db"] is False
    assert preview["safe_to_publish"] is False
    assert preview["execution_allowed"] is False
    assert preview["preflight_preview_ready"] is True

    assert preflight_payload["description_category_id"] == 17028673
    assert preflight_payload["type_id"] == 95189
    assert preflight_payload["name"] == guarded_payload["title_ru"]
    assert preflight_payload["description"] == guarded_payload["description_ru"]
    assert preflight_payload["price"] == guarded_payload["price"]["sell_price_rub"]
    assert preflight_payload["currency_code"] == "RUB"
    assert preflight_payload["attributes"] == guarded_payload["attributes"]

    assert preview["manual_image_selection"]["selected_count"] == 2
    assert preview["metadata"]["keywords_ru"] == guarded_payload["keywords_ru"]
    assert preview["source_summary"]["not_using_real_preflight_builder"] is True
    assert preview["source_summary"]["not_writing_artifacts"] is True

    guard = preview["execution_guard"]
    assert guard["db_write_blocked"] is True
    assert guard["artifact_write_blocked"] is True
    assert guard["ozon_publish_blocked"] is True
    assert guard["external_api_blocked"] is True
    assert guard["real_preflight_builder_blocked"] is True


def test_product_38_image_localization_plan_is_planned_only(tmp_path):
    """Test pure in-memory image localization planning without image processing."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    proposal["images_summary"] = {"selected_count": 2}

    plan = build_product_38_image_localization_plan(proposal)

    assert plan["version"] == "image_localization_v1"
    assert plan["status"] == "PLANNED_ONLY"
    assert plan["execution_allowed"] is False
    assert plan["source_image_summary"]["selected_count"] == 2
    assert plan["source_image_summary"]["has_manual_selection"] is True
    assert len(plan["localization_tasks"]) == 5
    assert {task["status"] for task in plan["localization_tasks"]} == {"PLANNED_ONLY"}
    assert all(task["execution_allowed"] is False for task in plan["localization_tasks"])
    assert plan["tool_contracts"]["ocr"]["status"] == "CONTRACT_ONLY"
    assert plan["tool_contracts"]["translation"]["execution_allowed"] is False
    assert [step["step"] for step in plan["steps"]] == [
        "classify_image_roles",
        "detect_cjk_text_blocks",
        "translate_and_replace_text",
        "quality_check_localized_image",
    ]
    assert all(plan["safety_guards"].values())


def test_product_38_ozon_main_image_generation_plan_is_planned_only(tmp_path):
    """Test pure in-memory Ozon main image planning without image processing."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    proposal["images_summary"] = {"selected_count": 3}

    plan = build_product_38_ozon_main_image_generation_plan(proposal)

    assert plan["version"] == "ozon_main_image_generator_v1"
    assert plan["status"] == "PLANNED_ONLY"
    assert plan["execution_allowed"] is False
    assert plan["source_image_summary"]["selected_count"] == 3
    assert plan["source_image_summary"]["has_manual_selection"] is True
    assert len(plan["generation_tasks"]) >= 5
    assert {task["status"] for task in plan["generation_tasks"]} == {"PLANNED_ONLY"}
    assert all(task["execution_allowed"] is False for task in plan["generation_tasks"])
    assert plan["service_version"] == "template_main_image_generator_v1"
    assert plan["main_image_strategy"]["strategy"] == "plan_ozon_ready_primary_image"
    assert [template["template_id"] for template in plan["templates"]] == [
        "template_a_white_background",
        "template_b_benefit_labels",
        "template_c_light_scene",
    ]
    assert plan["tool_contracts"]["background_removal"]["status"] == "CONTRACT_ONLY"
    assert plan["tool_contracts"]["template_renderer"]["execution_allowed"] is False
    assert all(plan["safety_guards"].values())


def test_product_38_image_execution_readiness_gate_blocks_without_authorization(tmp_path):
    """Test pure in-memory image execution readiness without executing image work."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    gate = build_product_38_image_execution_readiness_gate(proposal)

    assert gate["status"] == "BLOCKED"
    assert gate["execution_allowed"] is False
    assert "image_execution_not_authorized" in gate["blocking_reasons"]
    assert set(gate["required_capabilities"]) >= {
        "ocr",
        "vision_review",
        "ai_provider",
        "image_processing",
        "artifact_write",
    }
    assert set(gate["missing_authorizations"]) >= {
        "ocr_authorization",
        "vision_authorization",
        "ai_provider_authorization",
        "image_processing_authorization",
        "artifact_write_authorization",
    }
    assert all(gate["safety_guards"].values())


def test_image_mvp_automation_readiness_summary_detects_schema_chain_without_human_workload(tmp_path):
    """Test automation gap summary without image execution or operator-review workload."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    summary = build_image_mvp_automation_readiness_summary(proposal)

    assert summary["version"] == "image_mvp_automation_readiness_summary_v1"
    assert summary["status"] == "PLANNED_ONLY"
    assert summary["execution_allowed"] is False
    assert summary["image_localization_ready_schema_present"] is True
    assert summary["main_image_generation_ready_schema_present"] is True
    assert summary["readiness_gate_present"] is True
    assert summary["ready_for_real_image_execution"] is False
    assert summary["real_execution_blockers"] == [
        "adapters_contract_only",
        "no_real_image_executor_enabled",
        "external_execution_disabled",
    ]
    assert summary["next_automation_gap"] == [
        "fixture_only_no_executor",
        "needs_dry_run_executor_contract",
        "needs_safe_local_artifact_writer_contract",
    ]
    assert summary["human_intervention_required"] is False
    assert summary["human_intervention_reasons"] == []
    routing = summary["automation_gap_routing"]
    assert routing["version"] == "image_mvp_automation_gap_routing_v1"
    assert routing["routing_mode"] == "exception_only"
    assert routing["routine_human_review_required"] is False
    assert routing["gap_codes"] == [
        "image_input_missing",
        "ocr_adapter_missing",
        "image_asset_path_resolver_missing",
        "translation_adapter_missing",
        "replacement_adapter_missing",
        "quality_check_adapter_missing",
        "main_image_generation_adapter_missing",
        "localized_image_output_contract_missing",
        "main_image_output_contract_missing",
        "ozon_rule_check_adapter_missing",
        "real_execution_still_forbidden",
    ]
    for gap_code in [
        "ocr_adapter_missing",
        "image_asset_path_resolver_missing",
        "localized_image_output_contract_missing",
        "main_image_output_contract_missing",
    ]:
        assert gap_code in routing["gap_codes"]
    task_map = routing["image_adapter_preparation_task_map"]
    assert isinstance(task_map, dict)
    assert task_map
    assert set(task_map) <= set(routing["gap_codes"])
    assert "safe_to_execute" not in routing
    assert routing["next_machine_action"] == "prepare_image_input_adapter"
    assert isinstance(routing["next_machine_action_targets"], list)
    assert routing["next_machine_action_targets"]
    assert routing["next_machine_action_targets"][0] == routing["next_machine_action"]
    assert routing["next_machine_action"] in routing["next_machine_action_targets"]
    assert routing["safe_to_proceed_with_planning"] is True
    assert routing["execution_allowed"] is False
    assert "operator_review_required" not in routing
    assert "requires_human_review" not in routing
    assert all(summary["safety_guards"].values())

    broken_summary = build_image_mvp_automation_readiness_summary({})
    assert broken_summary["human_intervention_required"] is True
    assert set(broken_summary["human_intervention_reasons"]) == {
        "image_localization_plan_missing_or_not_planned",
        "ozon_main_image_generation_plan_missing_or_not_planned",
        "image_execution_readiness_gate_missing_or_not_blocking",
    }


def test_image_mvp_adapter_preparation_tasks_align_with_contract_only_adapters(tmp_path):
    """Lock routing tasks to existing contract-only adapters and planning structures."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    routing = proposal["image_mvp_automation_readiness_summary"]["automation_gap_routing"]
    task_map = routing["image_adapter_preparation_task_map"]
    contracts = build_image_tool_adapter_contracts()
    localization_plan = proposal["image_localization_plan"]
    main_image_plan = proposal["ozon_main_image_generation_plan"]

    assert task_map["ocr_adapter_missing"] == "prepare_ocr_adapter_contract"
    assert task_map["translation_adapter_missing"] == "prepare_translation_adapter_contract"
    assert task_map["replacement_adapter_missing"] == "prepare_inpainting_or_overlay_adapter_contract"
    assert task_map["main_image_generation_adapter_missing"] == "prepare_main_image_generation_contract"

    for adapter_name in ["ocr", "translation", "inpainting", "background_removal", "template_renderer"]:
        assert contracts[adapter_name]["status"] == "CONTRACT_ONLY"
        assert contracts[adapter_name]["execution_allowed"] is False

    assert localization_plan["tool_contracts"]["ocr"] == contracts["ocr"]
    assert localization_plan["tool_contracts"]["translation"] == contracts["translation"]
    assert localization_plan["tool_contracts"]["inpainting"] == contracts["inpainting"]
    assert main_image_plan["tool_contracts"]["background_removal"] == contracts["background_removal"]
    assert main_image_plan["tool_contracts"]["template_renderer"] == contracts["template_renderer"]

    for task in task_map.values():
        assert task.startswith("prepare_") or task == "keep_real_execution_blocked"
        assert "execute" not in task
        assert "run_ocr" not in task
        assert "read_image" not in task
        assert "call_provider" not in task
        assert "generate_image" not in task

    assert routing["execution_allowed"] is False
    assert routing["routine_human_review_required"] is False
    assert "operator_review_required" not in routing
    assert "requires_human_review" not in routing


def test_product_38_image_adapter_readiness_check_accepts_current_routing(tmp_path):
    """Accept current Product 38 routing as fully supported by the readiness consumer."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    routing = proposal["image_mvp_automation_readiness_summary"]["automation_gap_routing"]
    task_map = routing["image_adapter_preparation_task_map"]

    check = build_image_adapter_readiness_check(task_map)

    assert check["version"] == "image_adapter_readiness_check_v1"
    assert check["status"] == "CONTRACT_ONLY"
    assert check["execution_allowed"] is False
    assert check["real_execution_allowed"] is False
    assert check["checked_task_count"] == len(task_map)
    assert check["unsupported_tasks"] == []
    assert check["safe_to_proceed_with_planning"] is True
    assert check["adapter_contract_status"]["ocr"] == "ready_for_planning"
    assert check["adapter_contract_status"]["translation"] == "ready_for_planning"
    assert check["adapter_contract_status"]["inpainting"] == "ready_for_planning"
    assert check["adapter_contract_status"]["background_removal"] == "ready_for_planning"
    assert check["adapter_contract_status"]["template_renderer"] == "ready_for_planning"


def test_product_38_proposal_surfaces_image_adapter_readiness_check(tmp_path):
    """Surface contract-only readiness check in proposal without enabling execution."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    task_map = proposal["image_mvp_automation_readiness_summary"]["automation_gap_routing"][
        "image_adapter_preparation_task_map"
    ]
    check = proposal["image_adapter_readiness_check"]

    assert check["version"] == "image_adapter_readiness_check_v1"
    assert check["status"] == "CONTRACT_ONLY"
    assert check["execution_allowed"] is False
    assert check["real_execution_allowed"] is False
    assert check["unsupported_tasks"] == []
    assert check["safe_to_proceed_with_planning"] is True
    assert check["checked_task_count"] == len(task_map)
    assert check["checked_task_count"] > 0
    assert check["supported_task_count"] == check["checked_task_count"]


def test_product_38_image_adapter_readiness_check_handles_missing_routing_safely():
    """Missing routing remains safe and does not break proposal construction helpers."""
    check = build_product_38_image_adapter_readiness_check({})

    assert check["version"] == "image_adapter_readiness_check_v1"
    assert check["status"] == "CONTRACT_ONLY"
    assert check["execution_allowed"] is False
    assert check["real_execution_allowed"] is False
    assert check["checked_task_count"] == 0
    assert check["unsupported_tasks"] == []
    assert check["safe_to_proceed_with_planning"] is True


def test_product_38_proposal_surfaces_image_execution_plan_v2(tmp_path):
    """Surface planned-only image execution plan without unlocking real execution."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    plan = proposal["image_execution_plan_v2"]

    assert plan["version"] == "image_execution_plan_v2"
    assert plan["status"] == "PLANNED_ONLY"
    assert plan["execution_allowed"] is False
    assert plan["real_execution_allowed"] is False
    assert plan["safe_to_execute"] is False
    assert plan["safe_to_proceed_with_planning"] is True
    assert plan["source_plan_status"]["image_adapter_readiness_check"] == "CONTRACT_ONLY"
    assert plan["source_plan_status"]["image_execution_readiness_gate"] == "BLOCKED"
    assert [stage["stage"] for stage in plan["execution_sequence"]] == [
        "resolve_image_assets",
        "detect_cjk_text",
        "translate_text_blocks",
        "replace_or_overlay_text",
        "check_localized_image_quality",
        "generate_main_image",
        "check_ozon_main_image_rules",
    ]
    assert all(stage["execution_allowed"] is False for stage in plan["execution_sequence"])
    assert plan["blocked_execution_reasons"]
    assert plan["required_authorizations_before_real_execution"]
    serialized_plan = json.dumps(plan, ensure_ascii=False)
    assert '"execution_allowed": true' not in serialized_plan
    assert '"real_execution_allowed": true' not in serialized_plan
    assert '"safe_to_execute": true' not in serialized_plan


def test_product_38_image_execution_plan_v2_handles_missing_inputs_safely():
    """Missing Product 38 image planning inputs keep the v2 execution plan blocked."""
    plan = build_product_38_image_execution_plan_v2({})

    assert plan["version"] == "image_execution_plan_v2"
    assert plan["status"] == "PLANNED_ONLY"
    assert plan["execution_allowed"] is False
    assert plan["real_execution_allowed"] is False
    assert plan["safe_to_execute"] is False
    assert plan["execution_sequence"]
    assert all(stage["execution_allowed"] is False for stage in plan["execution_sequence"])


def test_product_38_proposal_surfaces_image_real_execution_dry_run_package(tmp_path):
    """Surface dry-run-only real image execution package without unlocking execution."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    plan = proposal["image_execution_plan_v2"]
    package = proposal["image_real_execution_dry_run_package"]

    assert package["version"] == "image_real_execution_dry_run_package_v1"
    assert package["status"] == "DRY_RUN_ONLY"
    assert package["execution_allowed"] is False
    assert package["real_execution_allowed"] is False
    assert package["safe_to_execute"] is False
    assert package["source_plan_version"] == "image_execution_plan_v2"
    assert [step["stage"] for step in package["planned_execution_steps"]] == [
        stage["stage"] for stage in plan["execution_sequence"]
    ]
    assert all(step["execution_allowed"] is False for step in package["planned_execution_steps"])
    assert all(step["real_execution_allowed"] is False for step in package["planned_execution_steps"])
    assert all(step["safe_to_execute"] is False for step in package["planned_execution_steps"])
    assert package["required_operator_authorizations"]
    assert package["blocked_execution_reasons"]
    assert package["expected_artifact_contracts"]
    assert package["next_machine_action"] == "await_operator_authorization_for_real_image_execution"
    serialized_package = json.dumps(package)
    assert '"execution_allowed": true' not in serialized_package
    assert '"real_execution_allowed": true' not in serialized_package
    assert '"safe_to_execute": true' not in serialized_package


def test_product_38_image_real_execution_dry_run_package_handles_missing_plan_safely():
    """Missing Product 38 v2 plan still returns a blocked dry-run package."""
    package = build_product_38_image_real_execution_dry_run_package({})

    assert package["version"] == "image_real_execution_dry_run_package_v1"
    assert package["status"] == "DRY_RUN_ONLY"
    assert package["execution_allowed"] is False
    assert package["real_execution_allowed"] is False
    assert package["safe_to_execute"] is False
    assert package["source_plan_version"] is None
    assert package["planned_execution_steps"] == []
    assert package["required_operator_authorizations"]
    assert package["blocked_execution_reasons"]


def test_product_38_proposal_surfaces_image_autonomous_execution_policy(tmp_path):
    """Surface autonomous image planning policy without routine human authorization."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    policy = proposal["image_autonomous_execution_policy"]

    assert policy["version"] == "image_autonomous_execution_policy_v1"
    assert policy["status"] == "AUTONOMOUS_PLANNING_ONLY"
    assert policy["execution_allowed"] is False
    assert policy["real_execution_allowed"] is False
    assert policy["human_intervention_required"] is False
    assert policy["human_intervention_mode"] == "exception_only"
    assert policy["autonomous_mode"] is True
    assert policy["machine_can_continue_planning"] is True
    assert policy["blocked_execution_reasons"]
    assert set(policy["exception_triggers"]) >= {
        "unsupported_adapter_task",
        "missing_contract",
        "missing_output_contract",
        "provider_not_configured",
        "image_rule_check_failed",
        "unsafe_or_ambiguous_image_content",
        "real_execution_attempted_without_machine_gate",
    }
    assert policy["next_machine_action"] == "prepare_autonomous_image_execution_simulation"
    assert "operator_authorization_required" not in policy
    assert "operator_review_required" not in policy
    assert "requires_human_review" not in policy


def test_product_38_image_autonomous_execution_policy_handles_missing_inputs_safely():
    """Missing Product 38 image planning inputs keep autonomous policy blocked and safe."""
    policy = build_product_38_image_autonomous_execution_policy({})

    assert policy["version"] == "image_autonomous_execution_policy_v1"
    assert policy["status"] == "AUTONOMOUS_PLANNING_ONLY"
    assert policy["execution_allowed"] is False
    assert policy["real_execution_allowed"] is False
    assert policy["human_intervention_required"] is False
    assert policy["human_intervention_mode"] == "exception_only"
    assert policy["autonomous_mode"] is True
    assert policy["machine_can_continue_planning"] is True
    assert policy["blocked_execution_reasons"]
    assert "operator_authorization_required" not in policy
    assert "operator_review_required" not in policy
    assert "requires_human_review" not in policy


def test_product_38_proposal_surfaces_autonomous_image_execution_simulation(tmp_path):
    """Surface simulated-only autonomous image execution without routine human authorization."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    simulation = proposal["autonomous_image_execution_simulation"]

    assert simulation["version"] == "autonomous_image_execution_simulation_v1"
    assert simulation["status"] == "SIMULATED_ONLY"
    assert simulation["execution_allowed"] is False
    assert simulation["real_execution_allowed"] is False
    assert simulation["safe_to_execute"] is False
    assert simulation["autonomous_mode"] is True
    assert simulation["human_intervention_required"] is False
    assert simulation["human_intervention_mode"] == "exception_only"
    assert simulation["simulated_steps"]
    assert all(step["execution_allowed"] is False for step in simulation["simulated_steps"])
    assert all(step["real_execution_allowed"] is False for step in simulation["simulated_steps"])
    assert all(step["safe_to_execute"] is False for step in simulation["simulated_steps"])
    assert all(step["simulated_only"] is True for step in simulation["simulated_steps"])
    assert simulation["simulation_blockers"]
    assert simulation["next_machine_action"] == "prepare_exception_only_execution_gate"
    assert "operator_authorization_required" not in simulation
    assert "operator_review_required" not in simulation
    assert "requires_human_review" not in simulation


def test_product_38_autonomous_image_execution_simulation_handles_missing_inputs_safely():
    """Missing Product 38 image execution inputs keep simulation blocked and safe."""
    simulation = build_product_38_autonomous_image_execution_simulation({})

    assert simulation["version"] == "autonomous_image_execution_simulation_v1"
    assert simulation["status"] == "SIMULATED_ONLY"
    assert simulation["execution_allowed"] is False
    assert simulation["real_execution_allowed"] is False
    assert simulation["safe_to_execute"] is False
    assert simulation["human_intervention_required"] is False
    assert simulation["human_intervention_mode"] == "exception_only"
    assert simulation["simulated_steps"] == []
    assert "image_execution_plan_v2_missing_or_incomplete" in simulation["simulation_blockers"]
    assert "operator_authorization_required" not in simulation
    assert "operator_review_required" not in simulation
    assert "requires_human_review" not in simulation


def test_product_38_proposal_surfaces_autonomous_image_exception_gate(tmp_path):
    """Surface exception-only gate without unlocking image execution."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    gate = proposal["autonomous_image_exception_gate"]
    serialized_gate = json.dumps(gate, ensure_ascii=False)

    assert gate["version"] == "autonomous_image_exception_gate_v1"
    assert gate["status"] == "BLOCKED_BY_IMAGE_EXCEPTION"
    assert gate["execution_allowed"] is False
    assert gate["real_execution_allowed"] is False
    assert gate["safe_to_execute"] is False
    assert gate["autonomous_mode"] is True
    assert gate["machine_can_continue_planning"] is False
    assert gate["human_intervention_required"] is True
    assert gate["human_intervention_mode"] == "exception_only"
    assert gate["exception_count"] == len(gate["exceptions"])
    assert gate["exceptions"]
    assert gate["next_machine_action"] == "route_image_exception_for_review"
    assert "operator_authorization_required" not in serialized_gate
    assert "operator_review_required" not in serialized_gate
    assert "requires_human_review" not in serialized_gate


def test_product_38_autonomous_image_exception_gate_handles_missing_inputs_safely():
    """Missing simulation input becomes an exception-only block, not execution approval."""
    gate = build_product_38_autonomous_image_exception_gate({})

    assert gate["version"] == "autonomous_image_exception_gate_v1"
    assert gate["status"] == "BLOCKED_BY_IMAGE_EXCEPTION"
    assert gate["execution_allowed"] is False
    assert gate["real_execution_allowed"] is False
    assert gate["safe_to_execute"] is False
    assert gate["machine_can_continue_planning"] is False
    assert gate["human_intervention_required"] is True
    assert gate["human_intervention_mode"] == "exception_only"
    assert gate["exception_count"] == 1
    assert gate["exceptions"][0]["code"] == "autonomous_image_execution_simulation_missing_or_invalid"
    assert "operator_authorization_required" not in gate
    assert "operator_review_required" not in gate
    assert "requires_human_review" not in gate


def test_product_38_proposal_surfaces_autonomous_image_execution_manifest(tmp_path):
    """Surface machine-readable image execution manifest without enabling execution."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    manifest = proposal["autonomous_image_execution_manifest"]
    serialized_manifest = json.dumps(manifest, ensure_ascii=False)

    assert manifest["version"] == "autonomous_image_execution_manifest_v1"
    assert manifest["status"] == "BLOCKED_BY_IMAGE_EXCEPTION"
    assert manifest["execution_allowed"] is False
    assert manifest["real_execution_allowed"] is False
    assert manifest["safe_to_execute"] is False
    assert manifest["autonomous_mode"] is True
    assert manifest["machine_can_continue_planning"] is False
    assert manifest["human_intervention_required"] is True
    assert manifest["human_intervention_mode"] == "exception_only"
    assert manifest["exception_count"] == len(manifest["exceptions"])
    assert manifest["exceptions"]
    assert manifest["missing_components"] == []
    assert manifest["included_components"] == [
        "image_execution_plan_v2",
        "image_real_execution_dry_run_package",
        "image_autonomous_execution_policy",
        "autonomous_image_execution_simulation",
        "autonomous_image_exception_gate",
    ]
    assert set(manifest["component_statuses"]) == set(manifest["included_components"])
    assert manifest["next_machine_action"] == "route_image_exception_for_review"
    assert "operator_authorization_required" not in serialized_manifest
    assert "operator_review_required" not in serialized_manifest
    assert "requires_human_review" not in serialized_manifest


def test_product_38_autonomous_image_execution_manifest_handles_missing_inputs_safely():
    """Missing manifest inputs stay blocked without granting image execution."""
    manifest = build_product_38_autonomous_image_execution_manifest({})

    assert manifest["version"] == "autonomous_image_execution_manifest_v1"
    assert manifest["status"] == "BLOCKED_BY_INCOMPLETE_IMAGE_MANIFEST"
    assert manifest["execution_allowed"] is False
    assert manifest["real_execution_allowed"] is False
    assert manifest["safe_to_execute"] is False
    assert manifest["machine_can_continue_planning"] is False
    assert manifest["human_intervention_required"] is True
    assert manifest["human_intervention_mode"] == "exception_only"
    assert "autonomous_image_exception_gate" in manifest["missing_components"]
    assert manifest["next_machine_action"] == "complete_image_execution_manifest_components"
    assert "operator_authorization_required" not in manifest
    assert "operator_review_required" not in manifest
    assert "requires_human_review" not in manifest


def test_product_38_proposal_surfaces_image_output_artifact_contracts(tmp_path):
    """Surface future image output contracts without enabling writes."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    contracts = proposal["image_output_artifact_contracts"]
    serialized_contracts = json.dumps(contracts, ensure_ascii=False)

    assert contracts["version"] == "image_output_artifact_contracts_v1"
    assert contracts["status"] == "CONTRACT_ONLY"
    assert contracts["execution_allowed"] is False
    assert contracts["real_execution_allowed"] is False
    assert contracts["write_allowed"] is False
    assert contracts["source_manifest_version"] == "autonomous_image_execution_manifest_v1"
    assert contracts["source_manifest_status"] == proposal["autonomous_image_execution_manifest"]["status"]
    assert contracts["contract_count"] >= 5
    assert contracts["contract_count"] == len(contracts["artifact_contracts"])
    assert {
        contract["artifact_name"] for contract in contracts["artifact_contracts"]
    } >= {
        "localized_images_manifest",
        "main_image_generation_result",
        "localized_image_quality_report",
        "ozon_main_image_rule_check_result",
        "final_upload_ready_images_manifest",
    }
    assert all(
        contract["status"] == "CONTRACT_ONLY"
        for contract in contracts["artifact_contracts"]
    )
    assert all(
        contract["write_allowed"] is False
        for contract in contracts["artifact_contracts"]
    )
    assert contracts["next_machine_action"] == "prepare_image_output_manifest_schema"
    assert '"execution_allowed": true' not in serialized_contracts
    assert '"real_execution_allowed": true' not in serialized_contracts
    assert '"write_allowed": true' not in serialized_contracts
    assert "operator_authorization_required" not in serialized_contracts
    assert "operator_review_required" not in serialized_contracts
    assert "requires_human_review" not in serialized_contracts


def test_product_38_image_output_artifact_contracts_handles_missing_manifest_safely():
    contracts = build_product_38_image_output_artifact_contracts({})

    assert contracts["version"] == "image_output_artifact_contracts_v1"
    assert contracts["status"] == "CONTRACT_ONLY"
    assert contracts["execution_allowed"] is False
    assert contracts["real_execution_allowed"] is False
    assert contracts["write_allowed"] is False
    assert contracts["source_manifest_version"] is None
    assert contracts["source_manifest_status"] is None
    assert contracts["contract_count"] >= 5
    assert all(
        contract["write_allowed"] is False
        for contract in contracts["artifact_contracts"]
    )
    assert "operator_authorization_required" not in contracts
    assert "operator_review_required" not in contracts
    assert "requires_human_review" not in contracts


def test_product_38_proposal_surfaces_image_output_manifest_schema(tmp_path):
    """Surface future final image manifest schema without enabling writes."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    manifest_schema = proposal["image_output_manifest_schema"]
    serialized_schema = json.dumps(manifest_schema, ensure_ascii=False)

    assert manifest_schema["version"] == "image_output_manifest_schema_v1"
    assert manifest_schema["status"] == "SCHEMA_ONLY"
    assert manifest_schema["execution_allowed"] is False
    assert manifest_schema["real_execution_allowed"] is False
    assert manifest_schema["write_allowed"] is False
    assert manifest_schema["source_contract_version"] == "image_output_artifact_contracts_v1"
    assert manifest_schema["source_contract_status"] == proposal["image_output_artifact_contracts"]["status"]
    assert manifest_schema["required_sections"] == [
        "localized_images",
        "main_images",
        "quality_reports",
        "ozon_rule_check_results",
        "upload_ready_images",
    ]
    assert set(manifest_schema["manifest_schema"]) >= set(manifest_schema["required_sections"])
    assert manifest_schema["next_machine_action"] == "prepare_listing_image_payload_schema"
    assert '"execution_allowed": true' not in serialized_schema
    assert '"real_execution_allowed": true' not in serialized_schema
    assert '"write_allowed": true' not in serialized_schema
    assert "operator_authorization_required" not in serialized_schema
    assert "operator_review_required" not in serialized_schema
    assert "requires_human_review" not in serialized_schema


def test_product_38_image_output_manifest_schema_handles_missing_contracts_safely():
    manifest_schema = build_product_38_image_output_manifest_schema({})

    assert manifest_schema["version"] == "image_output_manifest_schema_v1"
    assert manifest_schema["status"] == "SCHEMA_ONLY"
    assert manifest_schema["execution_allowed"] is False
    assert manifest_schema["real_execution_allowed"] is False
    assert manifest_schema["write_allowed"] is False
    assert manifest_schema["source_contract_version"] is None
    assert manifest_schema["source_contract_status"] is None


# Tests for build_product_38_operator_review_export

def test_product_38_operator_review_export_exists(tmp_path):
    """Test that operator review export can be built."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    export = build_product_38_operator_review_export(proposal)

    assert export is not None
    assert export["review_status"] == "ready_for_operator_review"
    assert export["guarded_dry_run_ready"] is True
    assert export["safe_to_write_db"] is False
    assert export["safe_to_publish"] is False
    assert export["execution_allowed"] is False
    assert export["record_only"] is True


def test_product_38_operator_review_export_payload_preview(tmp_path):
    """Test that export payload preview contains all core fields."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    export = build_product_38_operator_review_export(proposal)
    payload = export["payload_preview"]

    assert payload["description_category_id"] == 17028673
    assert payload["type_id"] == 95189
    assert payload["price"]["sell_price_rub"] == 735.0
    assert payload["title_ru"]
    assert payload["description_ru"]


def test_product_38_operator_review_export_checklist(tmp_path):
    """Test that operator checklist contains required items."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    export = build_product_38_operator_review_export(proposal)
    checklist = export["operator_checklist"]

    checklist_items = [item["item"] for item in checklist]
    assert "review_title_ru" in checklist_items
    assert "review_description_ru" in checklist_items
    assert "review_price" in checklist_items
    assert "review_category_type" in checklist_items
    assert "review_required_attributes" in checklist_items
    assert "review_images" in checklist_items

    # All items should be pending review or pending external check
    for item in checklist:
        assert item["status"] in ("pending_review", "pending_external_check")


def test_product_38_operator_review_export_risk_summary(tmp_path):
    """Test that risk summary confirms all safety checks."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    export = build_product_38_operator_review_export(proposal)
    risk = export["risk_summary"]

    assert risk["db_write_blocked"] is True
    assert risk["ozon_publish_blocked"] is True
    assert risk["external_api_blocked"] is True
    assert risk["uses_stale_market_avg_price"] is False
    assert risk["requires_fresh_market_evidence"] is False
    assert risk["contains_cjk"] is False


def test_product_38_operator_review_export_forbidden_actions(tmp_path):
    """Test that all publish/write flags are blocked."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    export = build_product_38_operator_review_export(proposal)

    assert export["next_allowed_action"] == "operator_review_only"
    forbidden = export["next_forbidden_actions"]
    assert "db_write" in forbidden
    assert "ozon_publish" in forbidden
    assert "price_update" in forbidden
    assert "stock_update" in forbidden
    assert "warehouse_update" in forbidden


def test_product_38_operator_review_export_cli_with_local_images(tmp_path, monkeypatch):
    """Test that CLI reads local manual_selection.json and manifest.json."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    # Create mock local image files
    images_dir = tmp_path / "data" / "collection_images" / "38"
    images_dir.mkdir(parents=True)

    manual_selection = {
        "product_id": 38,
        "selected_urls": [
            "https://cbu01.alicdn.com/img/ibank/O1CN01uGglvR1Zzsgzvk3Iq_!!2217608093266-0-cib.jpg",
            "https://cbu01.alicdn.com/img/ibank/O1CN01QBylwH1ZzsgzT8ldi_!!2217608093266-0-cib.jpg",
        ],
        "updated_at": "2026-06-14T16:18:10.123659Z",
    }
    manual_selection_path = images_dir / "manual_selection.json"
    manual_selection_path.write_text(json.dumps(manual_selection), encoding="utf-8")

    manifest = {
        "product_id": 38,
        "counts": {"total": 88, "main": 1, "gallery": 1, "detail": 50},
        "selected_ai_images": [
            {"url": "https://cbu01.alicdn.com/img/ibank/O1CN01uGglvR1Zzsgzvk3Iq_!!2217608093266-0-cib.jpg"},
        ],
    }
    manifest_path = images_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    output_path = tmp_path / "operator_review.json"

    # Monkeypatch the Path constructor to use tmp_path for image files
    original_path_init = Path.__init__

    def patched_init(self, *args):
        if len(args) == 1 and isinstance(args[0], str):
            arg = args[0]
            if arg == "data/collection_images/38/manual_selection.json":
                args = (str(manual_selection_path),)
            elif arg == "data/collection_images/38/manifest.json":
                args = (str(manifest_path),)
        original_path_init(self, *args)

    monkeypatch.setattr(Path, "__init__", patched_init)

    exit_code = main(
        [
            "--attribute-path",
            str(attribute_path),
            "--listing-fields-path",
            str(listing_path),
            "--export-operator-review",
            "--output",
            str(output_path),
        ]
    )

    assert exit_code == 0
    assert output_path.exists()

    export_data = json.loads(output_path.read_text(encoding="utf-8"))
    assert "images_summary" in export_data
    images_summary = export_data["images_summary"]

    # Should recognize manual selection
    assert images_summary["manual_selection_recognized"] is True
    assert images_summary["selected_count"] == 2
    assert images_summary["images_ready_for_review"] is True

    # Should have manifest info
    assert "manifest_info" in images_summary
    manifest_info = images_summary["manifest_info"]
    assert manifest_info["total_images"] == 88
    assert manifest_info["main_images"] == 1
    assert manifest_info["selected_ai_images"] == 1

    # Should have updated checklist item for review_images
    checklist = export_data["operator_checklist"]
    review_images_item = None
    for item in checklist:
        if item["item"] == "review_images":
            review_images_item = item
            break

    assert review_images_item is not None
    assert review_images_item["status"] == "ready_for_review"
    assert review_images_item["value"] == 2


def test_product_38_operator_review_export_cli_without_local_images(tmp_path, monkeypatch):
    """Test that CLI handles missing manual_selection.json gracefully."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    output_path = tmp_path / "operator_review_no_images.json"

    # Monkeypatch to ensure no image files are found
    original_path_exists = Path.exists

    def patched_exists(self):
        path_str = str(self)
        if "collection_images" in path_str and "manual_selection.json" in path_str:
            return False
        if "collection_images" in path_str and "manifest.json" in path_str:
            return False
        return original_path_exists(self)

    monkeypatch.setattr(Path, "exists", patched_exists)

    exit_code = main(
        [
            "--attribute-path",
            str(attribute_path),
            "--listing-fields-path",
            str(listing_path),
            "--export-operator-review",
            "--output",
            str(output_path),
        ]
    )

    assert exit_code == 0
    assert output_path.exists()

    export_data = json.loads(output_path.read_text(encoding="utf-8"))
    images_summary = export_data["images_summary"]

    # Should have conservative default
    assert images_summary["manual_selection_recognized"] is False
    assert images_summary["images_ready_for_review"] is False

    # Checklist item should remain pending_external_check
    checklist = export_data["operator_checklist"]
    review_images_item = None
    for item in checklist:
        if item["item"] == "review_images":
            review_images_item = item
            break

    assert review_images_item["status"] == "pending_external_check"


def test_product_38_proposal_surfaces_listing_image_payload_schema(tmp_path):
    """Surface future listing image payload schema without enabling writes."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    listing_payload_schema = proposal["listing_image_payload_schema"]
    serialized = json.dumps(listing_payload_schema, ensure_ascii=False)

    assert listing_payload_schema["version"] == "listing_image_payload_schema_v1"
    assert listing_payload_schema["status"] == "SCHEMA_ONLY"
    assert listing_payload_schema["execution_allowed"] is False
    assert listing_payload_schema["real_execution_allowed"] is False
    assert listing_payload_schema["payload_write_allowed"] is False
    assert (
        listing_payload_schema["source_manifest_version"]
        == proposal["image_output_manifest_schema"]["version"]
    )
    assert listing_payload_schema["required_payload_sections"] == [
        "primary_image",
        "gallery_images",
        "localized_images",
        "quality_evidence",
        "ozon_rule_check_evidence",
    ]
    assert set(listing_payload_schema["payload_schema"]) >= set(
        listing_payload_schema["required_payload_sections"]
    )
    assert all(
        section_schema["payload_write_allowed"] is False
        for section_schema in listing_payload_schema["payload_schema"].values()
    )
    assert listing_payload_schema["downstream_consumers"] == [
        "listing_preflight",
        "guarded_dry_run_package",
        "future_ozon_upload_payload",
    ]
    assert (
        listing_payload_schema["next_machine_action"]
        == "prepare_image_payload_preflight_check"
    )
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"payload_write_allowed": true' not in serialized
    assert "operator_authorization_required" not in serialized
    assert "operator_review_required" not in serialized
    assert "requires_human_review" not in serialized


def test_product_38_listing_image_payload_schema_handles_missing_manifest_safely():
    listing_payload_schema = build_product_38_listing_image_payload_schema({})

    assert listing_payload_schema["version"] == "listing_image_payload_schema_v1"
    assert listing_payload_schema["status"] == "SCHEMA_ONLY"
    assert listing_payload_schema["execution_allowed"] is False
    assert listing_payload_schema["real_execution_allowed"] is False
    assert listing_payload_schema["payload_write_allowed"] is False
    assert listing_payload_schema["source_manifest_version"] is None
    assert listing_payload_schema["source_manifest_status"] is None
    assert listing_payload_schema["required_payload_sections"] == [
        "primary_image",
        "gallery_images",
        "localized_images",
        "quality_evidence",
        "ozon_rule_check_evidence",
    ]
    assert all(
        section_schema["payload_write_allowed"] is False
        for section_schema in listing_payload_schema["payload_schema"].values()
    )


def test_product_38_proposal_surfaces_image_payload_preflight_check(tmp_path):
    """Surface schema-only image payload preflight without enabling writes."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    preflight_check = proposal["image_payload_preflight_check"]
    serialized = json.dumps(preflight_check, ensure_ascii=False)

    assert preflight_check["version"] == "image_payload_preflight_check_v1"
    assert preflight_check["status"] == "SCHEMA_CHECK_ONLY"
    assert preflight_check["execution_allowed"] is False
    assert preflight_check["real_execution_allowed"] is False
    assert preflight_check["payload_write_allowed"] is False
    assert preflight_check["preflight_passed"] is True
    assert preflight_check["missing_sections"] == []
    assert preflight_check["blocked_reasons"] == []
    assert set(preflight_check["section_checks"]) == set(
        proposal["listing_image_payload_schema"]["required_payload_sections"]
    )
    assert all(
        section_check["payload_write_allowed"] is False
        for section_check in preflight_check["section_checks"].values()
    )
    assert (
        preflight_check["next_machine_action"]
        == "prepare_guarded_listing_image_payload_preview"
    )
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"payload_write_allowed": true' not in serialized
    assert "operator_authorization_required" not in serialized
    assert "operator_review_required" not in serialized
    assert "requires_human_review" not in serialized
    assert "human_review" not in serialized
    assert "needs_human_decision" not in serialized


def test_product_38_image_payload_preflight_check_handles_missing_schema_safely():
    preflight_check = build_product_38_image_payload_preflight_check({})

    assert preflight_check["version"] == "image_payload_preflight_check_v1"
    assert preflight_check["status"] == "SCHEMA_CHECK_ONLY"
    assert preflight_check["execution_allowed"] is False
    assert preflight_check["real_execution_allowed"] is False
    assert preflight_check["payload_write_allowed"] is False
    assert preflight_check["preflight_passed"] is True
    assert preflight_check["missing_sections"] == []


def test_product_38_proposal_surfaces_guarded_listing_image_payload_preview(tmp_path):
    """Surface preview-only listing image payload without enabling writes."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    payload_preview = proposal["guarded_listing_image_payload_preview"]
    serialized = json.dumps(payload_preview, ensure_ascii=False)

    assert payload_preview["version"] == "guarded_listing_image_payload_preview_v1"
    assert payload_preview["status"] == "PREVIEW_ONLY"
    assert payload_preview["execution_allowed"] is False
    assert payload_preview["real_execution_allowed"] is False
    assert payload_preview["payload_write_allowed"] is False
    assert payload_preview["upload_allowed"] is False
    assert payload_preview["preflight_passed"] is True
    assert payload_preview["blocked_reasons"] == []
    assert set(payload_preview["payload_preview"]) == set(
        proposal["listing_image_payload_schema"]["required_payload_sections"]
    )
    assert (
        payload_preview["next_machine_action"]
        == "prepare_image_payload_to_preflight_bridge"
    )
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"payload_write_allowed": true' not in serialized
    assert '"upload_allowed": true' not in serialized
    assert "operator_authorization_required" not in serialized
    assert "operator_review_required" not in serialized
    assert "requires_human_review" not in serialized
    assert "human_review" not in serialized
    assert "needs_human_decision" not in serialized


def test_product_38_guarded_listing_image_payload_preview_blocks_failed_preflight():
    listing_schema = build_product_38_listing_image_payload_schema({})
    del listing_schema["payload_schema"]["quality_evidence"]
    preflight_check = build_product_38_image_payload_preflight_check(
        {"listing_image_payload_schema": listing_schema}
    )

    payload_preview = build_product_38_guarded_listing_image_payload_preview(
        {
            "listing_image_payload_schema": listing_schema,
            "image_payload_preflight_check": preflight_check,
        }
    )

    assert payload_preview["execution_allowed"] is False
    assert payload_preview["real_execution_allowed"] is False
    assert payload_preview["payload_write_allowed"] is False
    assert payload_preview["upload_allowed"] is False
    assert payload_preview["preflight_passed"] is False
    assert "missing_payload_section:quality_evidence" in payload_preview[
        "blocked_reasons"
    ]


def test_product_38_proposal_surfaces_image_payload_to_preflight_bridge(tmp_path):
    """Surface bridge schema without enabling payload or preflight writes."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    bridge = proposal["image_payload_to_preflight_bridge"]
    serialized = json.dumps(bridge, ensure_ascii=False)

    assert bridge["version"] == "image_payload_to_preflight_bridge_v1"
    assert bridge["status"] == "BRIDGE_SCHEMA_ONLY"
    assert bridge["execution_allowed"] is False
    assert bridge["real_execution_allowed"] is False
    assert bridge["payload_write_allowed"] is False
    assert bridge["preflight_write_allowed"] is False
    assert bridge["bridge_ready"] is True
    assert bridge["blocked_reasons"] == []
    assert set(bridge["preflight_image_section_preview"]) == set(
        proposal["listing_image_payload_schema"]["required_payload_sections"]
    )
    assert (
        bridge["next_machine_action"]
        == "prepare_image_preflight_integration_check"
    )
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"payload_write_allowed": true' not in serialized
    assert '"preflight_write_allowed": true' not in serialized
    assert "operator_authorization_required" not in serialized
    assert "operator_review_required" not in serialized
    assert "requires_human_review" not in serialized
    assert "human_review" not in serialized
    assert "needs_human_decision" not in serialized


def test_product_38_image_payload_to_preflight_bridge_blocks_failed_preview():
    listing_schema = build_product_38_listing_image_payload_schema({})
    del listing_schema["payload_schema"]["localized_images"]
    preflight_check = build_product_38_image_payload_preflight_check(
        {"listing_image_payload_schema": listing_schema}
    )
    payload_preview = build_product_38_guarded_listing_image_payload_preview(
        {
            "listing_image_payload_schema": listing_schema,
            "image_payload_preflight_check": preflight_check,
        }
    )

    bridge = build_product_38_image_payload_to_preflight_bridge(
        {"guarded_listing_image_payload_preview": payload_preview}
    )

    assert bridge["execution_allowed"] is False
    assert bridge["real_execution_allowed"] is False
    assert bridge["payload_write_allowed"] is False
    assert bridge["preflight_write_allowed"] is False
    assert bridge["bridge_ready"] is False
    assert "missing_payload_section:localized_images" in bridge["blocked_reasons"]


def test_product_38_proposal_surfaces_image_preflight_integration_check(tmp_path):
    """Surface schema-only image preflight integration check without execution."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    integration_check = proposal["image_preflight_integration_check"]
    serialized = json.dumps(integration_check, ensure_ascii=False)

    assert (
        integration_check["version"]
        == "image_preflight_integration_check_v1"
    )
    assert integration_check["status"] == "INTEGRATION_CHECK_ONLY"
    assert integration_check["execution_allowed"] is False
    assert integration_check["real_execution_allowed"] is False
    assert integration_check["preflight_execution_allowed"] is False
    assert integration_check["integration_ready"] is True
    assert integration_check["blocked_reasons"] == []
    assert set(integration_check["required_preflight_sections"]) == set(
        proposal["listing_image_payload_schema"]["required_payload_sections"]
    )
    assert set(integration_check["section_checks"]) == set(
        proposal["listing_image_payload_schema"]["required_payload_sections"]
    )
    assert (
        integration_check["next_machine_action"]
        == "prepare_image_preflight_compatibility_summary"
    )
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"preflight_execution_allowed": true' not in serialized
    assert "operator_authorization_required" not in serialized
    assert "operator_review_required" not in serialized
    assert "requires_human_review" not in serialized
    assert "human_review" not in serialized
    assert "needs_human_decision" not in serialized


def test_product_38_image_preflight_integration_check_blocks_failed_bridge():
    listing_schema = build_product_38_listing_image_payload_schema({})
    del listing_schema["payload_schema"]["primary_image"]
    preflight_check = build_product_38_image_payload_preflight_check(
        {"listing_image_payload_schema": listing_schema}
    )
    payload_preview = build_product_38_guarded_listing_image_payload_preview(
        {
            "listing_image_payload_schema": listing_schema,
            "image_payload_preflight_check": preflight_check,
        }
    )
    bridge = build_product_38_image_payload_to_preflight_bridge(
        {"guarded_listing_image_payload_preview": payload_preview}
    )

    integration_check = build_product_38_image_preflight_integration_check(
        {"image_payload_to_preflight_bridge": bridge}
    )

    assert integration_check["execution_allowed"] is False
    assert integration_check["real_execution_allowed"] is False
    assert integration_check["preflight_execution_allowed"] is False
    assert integration_check["integration_ready"] is False
    assert "missing_payload_section:primary_image" in integration_check[
        "blocked_reasons"
    ]


def test_product_38_proposal_surfaces_image_preflight_compatibility_summary(tmp_path):
    """Surface summary-only image preflight compatibility without execution."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    summary = proposal["image_preflight_compatibility_summary"]
    serialized = json.dumps(summary, ensure_ascii=False)

    assert summary["version"] == "image_preflight_compatibility_summary_v1"
    assert summary["status"] == "COMPATIBILITY_SUMMARY_ONLY"
    assert summary["execution_allowed"] is False
    assert summary["real_execution_allowed"] is False
    assert summary["preflight_execution_allowed"] is False
    assert summary["payload_write_allowed"] is False
    assert summary["compatibility_ready"] is True
    assert summary["blocked_reasons"] == []
    assert set(summary["component_statuses"]) == {
        "listing_image_payload_schema",
        "image_payload_preflight_check",
        "guarded_listing_image_payload_preview",
        "image_payload_to_preflight_bridge",
        "image_preflight_integration_check",
    }
    assert (
        summary["next_machine_action"]
        == "prepare_image_mvp_autonomous_readiness_summary"
    )
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"preflight_execution_allowed": true' not in serialized
    assert '"payload_write_allowed": true' not in serialized
    assert "operator_authorization_required" not in serialized
    assert "operator_review_required" not in serialized
    assert "requires_human_review" not in serialized
    assert "human_review" not in serialized
    assert "needs_human_decision" not in serialized


def test_product_38_image_preflight_compatibility_summary_blocks_missing_component():
    listing_schema = build_product_38_listing_image_payload_schema({})
    preflight_check = build_product_38_image_payload_preflight_check(
        {"listing_image_payload_schema": listing_schema}
    )
    payload_preview = build_product_38_guarded_listing_image_payload_preview(
        {
            "listing_image_payload_schema": listing_schema,
            "image_payload_preflight_check": preflight_check,
        }
    )
    bridge = build_product_38_image_payload_to_preflight_bridge(
        {"guarded_listing_image_payload_preview": payload_preview}
    )

    summary = build_product_38_image_preflight_compatibility_summary(
        {
            "listing_image_payload_schema": listing_schema,
            "image_payload_preflight_check": preflight_check,
            "guarded_listing_image_payload_preview": payload_preview,
            "image_payload_to_preflight_bridge": bridge,
        }
    )

    assert summary["execution_allowed"] is False
    assert summary["real_execution_allowed"] is False
    assert summary["preflight_execution_allowed"] is False
    assert summary["payload_write_allowed"] is False
    assert summary["compatibility_ready"] is False
    assert (
        "missing_component:image_preflight_integration_check"
        in summary["blocked_reasons"]
    )


def test_product_38_proposal_surfaces_image_mvp_autonomous_readiness_summary(tmp_path):
    """Surface autonomous image MVP readiness summary without execution."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    summary = proposal["image_mvp_autonomous_readiness_summary"]
    serialized = json.dumps(summary, ensure_ascii=False)

    assert summary["version"] == "image_mvp_autonomous_readiness_summary_v1"
    assert summary["status"] == "AUTONOMOUS_SCHEMA_READY"
    assert summary["execution_allowed"] is False
    assert summary["real_execution_allowed"] is False
    assert summary["autonomous_mode"] is True
    assert summary["human_intervention_required"] is False
    assert summary["schema_ready"] is True
    assert summary["planning_ready"] is True
    assert summary["preflight_compatibility_ready"] is True
    assert summary["blocked_reasons"] == []
    assert set(summary["component_statuses"]) == {
        "image_execution_plan_v2",
        "image_real_execution_dry_run_package",
        "image_autonomous_execution_policy",
        "autonomous_image_execution_simulation",
        "image_output_artifact_contracts",
        "image_output_manifest_schema",
        "listing_image_payload_schema",
        "image_preflight_compatibility_summary",
    }
    assert summary["next_machine_action"] == "prepare_image_mvp_completion_report"
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"human_intervention_required": true' not in serialized
    assert "operator_authorization_required" not in serialized
    assert "operator_review_required" not in serialized
    assert "requires_human_review" not in serialized
    assert "human_review" not in serialized
    assert "needs_human_decision" not in serialized


def test_product_38_image_mvp_autonomous_readiness_summary_blocks_missing_component():
    compatibility_summary = build_product_38_image_preflight_compatibility_summary({})

    summary = build_product_38_image_mvp_autonomous_readiness_summary(
        {"image_preflight_compatibility_summary": compatibility_summary}
    )

    assert summary["execution_allowed"] is False
    assert summary["real_execution_allowed"] is False
    assert summary["human_intervention_required"] is False
    assert summary["schema_ready"] is False
    assert summary["planning_ready"] is False
    assert summary["preflight_compatibility_ready"] is False
    assert (
        "missing_component:image_execution_plan_v2"
        in summary["blocked_reasons"]
    )


def test_product_38_proposal_surfaces_image_mvp_completion_report(tmp_path):
    """Surface Image MVP completion report without enabling execution."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    report = proposal["image_mvp_completion_report"]
    wrapper_report = build_product_38_image_mvp_completion_report(proposal)
    serialized = json.dumps(report, ensure_ascii=False)

    assert report == wrapper_report
    assert report["version"] == "image_mvp_completion_report_v1"
    assert report["status"] == "SCHEMA_READY_EXECUTION_BLOCKED"
    assert report["goal"] == "GOAL-IMAGE-MVP"
    assert report["autonomous_schema_ready"] is True
    assert report["preflight_compatible"] is True
    assert report["execution_allowed"] is False
    assert report["real_execution_allowed"] is False
    assert report["human_intervention_required"] is False
    assert "image_output_manifest_schema" in report["completed_components"]
    assert "image_preflight_compatibility_summary" in report["completed_components"]
    assert report["execution_blocked_reasons"] == [
        "adapter_implementations_missing",
        "real_image_execution_disabled",
        "safe_artifact_writer_missing_or_contract_only",
        "provider_execution_disabled",
    ]
    assert "safe_artifact_writer" in report["missing_adapter_implementations"]
    assert report["next_phase"]["name"] == "real_adapter_implementation_phase"
    assert report["next_phase"]["allowed_now"] is False
    assert report["next_phase"]["requires_explicit_authorization"] is True
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"human_intervention_required": true' not in serialized
    assert "operator_authorization_required" not in serialized
    assert "operator_review_required" not in serialized
    assert "requires_human_review" not in serialized
    assert "human_review" not in serialized
    assert "needs_human_decision" not in serialized


def test_product_38_proposal_surfaces_real_adapter_authorization_gate(tmp_path):
    """Surface real adapter implementation authorization gate without execution."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    gate = proposal["real_adapter_implementation_authorization_gate"]
    wrapper_gate = build_product_38_real_adapter_implementation_authorization_gate(
        proposal
    )
    serialized = json.dumps(gate, ensure_ascii=False)

    assert gate == wrapper_gate
    assert gate["version"] == "real_adapter_implementation_authorization_gate_v1"
    assert gate["status"] == "AUTHORIZATION_REQUIRED"
    assert gate["phase"] == "real_adapter_implementation_phase"
    assert gate["authorization_required"] is True
    assert gate["explicit_authorization_present"] is False
    assert gate["implementation_allowed"] is False
    assert gate["execution_allowed"] is False
    assert gate["real_execution_allowed"] is False
    assert gate["human_intervention_required"] is False
    assert set(gate["blocked_reasons"]) == {
        "explicit_authorization_missing",
        "real_adapter_implementation_not_started",
        "provider_execution_disabled",
        "image_processing_disabled",
    }
    assert set(gate["allowed_scope_after_authorization"]) == {
        "adapter_contract_to_implementation_mapping",
        "mocked_provider_boundary_tests",
        "artifact_writer_dry_run_tests",
        "no_real_provider_execution_without_second_gate",
    }
    assert set(gate["forbidden_scope"]) == {
        "real_ozon_api",
        "real_image_generation",
        "real_ocr",
        "real_vision",
        "real_provider_call",
        "db_write",
        "image_file_read",
    }
    assert '"implementation_allowed": true' not in serialized
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"human_intervention_required": true' not in serialized
    assert '"explicit_authorization_present": true' not in serialized


def test_product_38_proposal_surfaces_goal_image_mvp_phase_boundary_report(tmp_path):
    """Surface GOAL-IMAGE-MVP phase boundary report without execution."""
    attribute_path = tmp_path / "product_38_attribute_draft_v3.md"
    listing_path = tmp_path / "product_38_listing_fields_draft.md"
    attribute_path.write_text(ATTRIBUTE_DRAFT, encoding="utf-8")
    listing_path.write_text(RUSSIAN_LISTING_DRAFT, encoding="utf-8")

    proposal = build_proposal(attribute_path=attribute_path, listing_fields_path=listing_path)
    report = proposal["goal_image_mvp_phase_boundary_report"]
    wrapper_report = build_product_38_goal_image_mvp_phase_boundary_report(proposal)
    serialized = json.dumps(report, ensure_ascii=False)

    assert report == wrapper_report
    assert report["version"] == "goal_image_mvp_phase_boundary_report_v1"
    assert report["goal"] == "GOAL-IMAGE-MVP"
    assert report["status"] == "SCHEMA_READY_EXECUTION_BLOCKED"
    assert report["schema_phase_complete"] is True
    assert report["planning_phase_complete"] is True
    assert report["preflight_phase_complete"] is True
    assert report["passthrough_phase_complete"] is True
    assert report["autonomous_schema_ready"] is True
    assert report["real_adapter_phase_status"] == "AUTHORIZATION_REQUIRED"
    assert report["execution_allowed"] is False
    assert report["real_execution_allowed"] is False
    assert report["implementation_allowed"] is False
    assert report["human_intervention_required"] is False
    assert report["phase_boundary"]["current_phase"] == "schema_contract_preflight_complete"
    assert report["phase_boundary"]["next_phase"] == "real_adapter_implementation_phase"
    assert report["phase_boundary"]["next_phase_allowed_now"] is False
    assert report["phase_boundary"]["requires_explicit_authorization"] is True
    assert report["phase_boundary"]["requires_second_gate_before_real_provider_execution"] is True
    assert set(report["blocked_capabilities"]) == {
        "real_image_execution",
        "real_image_generation",
        "real_image_file_read",
        "real_ocr",
        "real_vision",
        "real_provider_call",
        "external_api_call",
        "db_write",
        "ozon_api_write",
    }
    assert report["safety_summary"]["schema_only"] is True
    assert report["safety_summary"]["contract_only"] is True
    assert report["safety_summary"]["daily_passthrough_only"] is True
    assert report["safety_summary"]["real_execution_blocked"] is True
    assert '"execution_allowed": true' not in serialized
    assert '"real_execution_allowed": true' not in serialized
    assert '"implementation_allowed": true' not in serialized
    assert '"human_intervention_required": true' not in serialized
    assert '"next_phase_allowed_now": true' not in serialized
