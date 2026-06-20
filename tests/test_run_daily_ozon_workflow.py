import json
from pathlib import Path

from tools.run_daily_ozon_workflow import build_daily_workflow


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _write_research_placeholders(root: Path) -> None:
    research_dir = root / "data" / "research"
    research_dir.mkdir(parents=True, exist_ok=True)
    body = "\n".join(
        [
            "## Wiki Pages Checked",
            "- wiki/projects/ozon/ozon.md",
            "## Adopted Old Conclusions",
            "- rejected pair 17028968/95238 is blocked",
            "## Stale Or Conflicting Conclusions",
            "- API write listing is paused",
            "TODO placeholder",
        ]
    )
    for name in (
        "ozon_upload_methods_hermes.md",
        "lp7_seller_backend_category_exploration_hermes.md",
        "lp7_xls_template_field_map_hermes.md",
    ):
        (research_dir / name).write_text(body, encoding="utf-8")


def test_daily_workflow_writes_blocked_dry_run_artifacts(tmp_path):
    _write_research_placeholders(tmp_path)
    (tmp_path / "data" / "ozon_templates").mkdir(parents=True)
    _write_json(
        tmp_path / "data" / "listing_preflight" / "LP-7-20260603121221" / "payload.json",
        {
            "offer_id": "PLATFORM-7",
            "name": "Игрушка для собак",
            "family_id": "FM-004",
            "family_key": "игрушка_собак",
            "description_category_id": 17028968,
            "type_id": 95238,
            "brand": "Нет бренда",
            "attributes": [{"id": 85, "values": [{"value": "Нет бренда"}]}],
            "price": 100,
            "stock": 9,
            "warehouse_id": 1,
        },
    )
    _write_json(
        tmp_path / "data" / "listing_preflight" / "LP-7-20260603121221" / "guarded_submit_import_status.json",
        {
            "status_result": {
                "result": {
                    "items": [
                        {
                            "offer_id": "PLATFORM-7",
                            "product_id": 4831438063,
                            "status": "imported",
                            "errors": [
                                {
                                    "code": "description_category_has_no_description_type",
                                    "field": "description_category_id",
                                }
                            ],
                        }
                    ]
                }
            }
        },
    )
    _write_json(
        tmp_path / "data" / "listing_preflight" / "LP-7-20260603121221" / "guarded_submit_product_list_check.json",
        {"product_list_result": {"result": {"items": [{"offer_id": "PLATFORM-7", "archived": True}]}}},
    )
    _write_json(
        tmp_path / "data" / "ozon_metadata" / "category_tree.json",
        {
            "source": "ozon_seller_api",
            "categories": [
                {
                    "description_category_id": 17028968,
                    "category_name": "Игрушки для животных",
                    "types": [{"type_id": 95238, "type_name": "Игрушка для животных"}],
                }
            ],
        },
    )
    _write_json(
        tmp_path / "data" / "ozon_metadata" / "rejected_category_type_pairs.json",
        {
            "pairs": [
                {
                    "description_category_id": 17028968,
                    "type_id": 95238,
                    "error_code": "description_category_has_no_description_type",
                }
            ]
        },
    )
    _write_json(
        tmp_path / "data" / "research" / "lp7_online_table_evidence_intake_template.json",
        {
            "source_type": "online_table",
            "family_id": "FM-004",
            "family_key": "игрушка_собак",
            "safety_flags": {},
            "forbidden_data_accessed": {},
        },
    )
    output_dir = tmp_path / "data" / "daily_ops" / "TEST-RUN"

    report = build_daily_workflow(
        project_root=tmp_path,
        output_dir=output_dir,
        run_id="LP-7-20260603121221",
        mode="dry-run",
    )

    saved_report = json.loads((output_dir / "daily_ops_report.json").read_text(encoding="utf-8"))
    draft = json.loads((output_dir / "listing_drafts" / "lp7_table_upload_draft.json").read_text(encoding="utf-8"))
    blocked = json.loads((output_dir / "blocked_reasons.json").read_text(encoding="utf-8"))
    family_queue = json.loads((output_dir / "family_review_queue.json").read_text(encoding="utf-8"))

    assert report["status"] == "blocked"
    assert saved_report["mode"] == "dry-run"
    assert saved_report["read_only"] is True
    assert draft["status"] == "blocked"
    assert "category_type_pair_rejected_by_ozon_import" in draft["blockers"]
    assert blocked["blocked"] is True
    assert "hermes_backend_exploration_missing_evidence" in blocked["blockers"]
    assert family_queue["family_review_queue"]
    assert all(value is False for value in saved_report["safety_flags"].values())
    assert "price" not in draft["template_row"]
    assert "stock" not in draft["template_row"]
    assert "warehouse_id" not in draft["template_row"]


def test_daily_workflow_reads_product_preflight_manual_image_selection(tmp_path):
    output_dir = tmp_path / "data" / "daily_ops" / "PRODUCT-38"
    preflight_dir = tmp_path / "data" / "listing_preflight" / "LP-38-20260614132612"
    _write_json(
        preflight_dir / "preflight_report.json",
        {
            "run_id": "LP-38-20260614132612",
            "product_id": 38,
            "quality_level": "PASS",
            "ready_for_dry_run": True,
            "manual_image_selection_recognized": True,
            "manual_image_selection_selected_count": 2,
            "manual_image_selection_updated_at": "2026-06-14T12:50:56.715431Z",
            "manual_image_selection_path": "data/collection_images/38/manual_selection.json",
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
        },
    )
    _write_json(
        preflight_dir / "operational_package.json",
        {
            "manual_image_selection": {
                "recognized": True,
                "selected_count": 2,
                "updated_at": "2026-06-14T12:50:56.715431Z",
                "path": "data/collection_images/38/manual_selection.json",
            }
        },
    )

    report = build_daily_workflow(
        project_root=tmp_path,
        output_dir=output_dir,
        product_id=38,
        mode="dry-run",
    )

    saved_report = json.loads((output_dir / "daily_ops_report.json").read_text(encoding="utf-8"))
    candidate_queue = json.loads((output_dir / "candidate_queue.json").read_text(encoding="utf-8"))
    markdown_report = (output_dir / "daily_ops_report.md").read_text(encoding="utf-8")

    assert report["product_id"] == 38
    assert saved_report["preflight_run_id"] == "LP-38-20260614132612"
    assert saved_report["status"] == "ready_for_human_review"
    assert saved_report["dry_run_ready"] is True
    assert saved_report["listing_continue_ready"] is True
    assert saved_report["manual_image_selection"]["recognized"] is True
    assert saved_report["manual_image_selection"]["selected_count"] == 2
    assert candidate_queue["candidate_queue"][0]["manual_image_selection"]["recognized"] is True
    assert candidate_queue["candidate_queue"][0]["listing_continue_ready"] is True
    assert all(value is False for value in saved_report["safety_flags"].values())
    assert "- product_id: `38`" in markdown_report
    assert "- preflight_run_id: `LP-38-20260614132612`" in markdown_report
    assert "- dry_run_ready: `True`" in markdown_report
    assert "- listing_continue_ready: `True`" in markdown_report
    assert "- recognized: `True`" in markdown_report
    assert "- selected_count: `2`" in markdown_report
    assert "- all_false: `True`" in markdown_report
    assert "- no Ozon write operations were triggered" in markdown_report
    assert "## Next Manual Actions" in markdown_report


def test_daily_workflow_blocks_product_when_latest_preflight_is_blocked(tmp_path):
    output_dir = tmp_path / "data" / "daily_ops" / "PRODUCT-38"
    preflight_dir = tmp_path / "data" / "listing_preflight" / "LP-38-20260614161816"
    _write_json(
        preflight_dir / "preflight_report.json",
        {
            "run_id": "LP-38-20260614161816",
            "product_id": 38,
            "quality_level": "BLOCKED",
            "ready_for_dry_run": False,
            "blockers": [
                "Ozon market evidence is incomplete.",
                "Ozon attributes are incomplete.",
            ],
            "manual_image_selection_recognized": True,
            "manual_image_selection_selected_count": 2,
            "manual_image_selection_updated_at": "2026-06-14T16:18:10.123659Z",
            "manual_image_selection_path": "data/collection_images/38/manual_selection.json",
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
        },
    )
    _write_json(
        preflight_dir / "operational_package.json",
        {
            "manual_image_selection": {
                "recognized": True,
                "selected_count": 2,
                "updated_at": "2026-06-14T16:18:10.123659Z",
                "path": "data/collection_images/38/manual_selection.json",
                "manifest_path": "data/collection_images/38/manifest.json",
            },
            "supply_evidence": {
                "url_1688": "https://detail.1688.com/offer/38.html",
                "purchase_price_cny": 35,
            },
            "logistics_evidence": {
                "weight_g": 0,
                "dimensions_cm": {"length": 24, "width": 20, "height": 15},
                "missing_fields": ["weight_g"],
            },
            "image_plan": {
                "manifest_exists": True,
                "detail_images": ["1.jpg", "2.jpg"],
            },
            "attribute_package": {
                "description_category_id": None,
                "type_id": None,
            },
            "listing_fact_package": {
                "missing_groups": ["season"],
                "untrusted_groups": [],
            },
            "keyword_plan": {
                "primary_keyword": "интерактивная кормушка для кошек и собак",
                "primary_keyword_source": "collected_product",
                "search_volume_backed": False,
            },
            "market_evidence": {
                "search_count": 0,
                "seller_count": 0,
                "market_avg_price": 300,
                "core_missing_fields": ["search_count", "seller_count", "market_avg_price"],
            },
            "pricing_readiness_evidence": {
                "pricing_ready": False,
                "pricing_input_missing": [],
                "suggested_price_rub": None,
                "existing_sell_price_rub": 0,
                "reason": "missing weight_g blocks reliable pricing suggestion",
            },
            "draft_readiness": {
                "product_id": 38,
                "safe_for_preflight_draft_input": True,
                "safe_for_pricing": False,
                "market_pricing_ready": False,
                "market_evidence_required_for_listing": False,
                "listing_flow_ready": False,
                "listing_flow_blockers": ["weight_g_needs_confirmation"],
                "safe_for_listing_package_update": False,
                "market_avg_price_valid": False,
                "sell_price_rub_ready": False,
                "weight_needs_confirmation": True,
                "blockers": [
                    "stale_market_avg_price_300_not_reusable",
                    "sell_price_rub_needs_human_decision",
                ],
                "warnings": ["weight_g_needs_confirmation"],
            }
        },
    )

    report = build_daily_workflow(
        project_root=tmp_path,
        output_dir=output_dir,
        product_id=38,
        mode="dry-run",
    )

    saved_report = json.loads((output_dir / "daily_ops_report.json").read_text(encoding="utf-8"))
    candidate_queue = json.loads((output_dir / "candidate_queue.json").read_text(encoding="utf-8"))
    blocked = json.loads((output_dir / "blocked_reasons.json").read_text(encoding="utf-8"))
    markdown_report = (output_dir / "daily_ops_report.md").read_text(encoding="utf-8")
    candidate = candidate_queue["candidate_queue"][0]

    assert report["status"] == "blocked"
    assert saved_report["status"] == "blocked"
    assert saved_report["preflight_quality_level"] == "BLOCKED"
    assert saved_report["ready_for_dry_run"] is False
    assert saved_report["human_review_ready"] is True
    assert saved_report["dry_run_ready"] is False
    assert saved_report["listing_continue_ready"] is False
    assert saved_report["blockers"] == [
        "Ozon market evidence is incomplete.",
        "Ozon attributes are incomplete.",
    ]
    assert blocked["blocked"] is True
    assert blocked["blockers"] == saved_report["blockers"]
    assert candidate["blockers"] == saved_report["blockers"]
    assert candidate["dry_run_ready"] is False
    assert candidate["listing_continue_ready"] is False
    overview = saved_report["readiness_overview"]
    assert overview["collection_status"]["product_id"] == 38
    assert overview["collection_status"]["source_1688_exists"] is True
    assert overview["collection_status"]["price_cny_exists"] is True
    assert overview["collection_status"]["dimensions_cm_exists"] is True
    assert overview["collection_status"]["weight_g_reliable"] is False
    assert overview["image_status"]["manifest_exists"] is True
    assert overview["image_status"]["selected_count"] == 2
    assert overview["attribute_status"]["season_confirmed"] is False
    assert overview["attribute_status"]["ozon_category_id_exists"] is False
    assert overview["attribute_status"]["type_id_exists"] is False
    assert overview["keyword_status"]["search_volume_backed"] is False
    assert overview["keyword_status"]["needs_search_volume_evidence"] is True
    assert overview["market_evidence_status"]["missing_market_avg_price"] is True
    assert overview["market_evidence_status"]["market_avg_price_exists"] is False
    assert overview["market_evidence_status"]["market_pricing_ready"] is False
    assert overview["market_evidence_status"]["market_evidence_required_for_listing"] is False
    assert overview["pricing_status"]["pricing_ready"] is False
    assert overview["pricing_status"]["existing_sell_price_rub"] == 0
    assert "weight_g" in overview["pricing_status"]["pricing_input_missing"]
    assert "market_avg_price" in overview["pricing_status"]["pricing_input_missing"]
    assert overview["draft_readiness_status"]["draft_input_ready"] is True
    assert overview["draft_readiness_status"]["pricing_ready"] is False
    assert overview["draft_readiness_status"]["market_pricing_ready"] is False
    assert overview["draft_readiness_status"]["market_evidence_required_for_listing"] is False
    assert overview["draft_readiness_status"]["listing_flow_ready"] is False
    assert overview["draft_readiness_status"]["listing_flow_blockers"] == ["weight_g_needs_confirmation"]
    assert overview["draft_readiness_status"]["listing_package_update_ready"] is False
    assert overview["draft_readiness_status"]["market_avg_price_reusable"] is False
    assert overview["draft_readiness_status"]["sell_price_rub_status"] == "approval_required"
    assert overview["draft_readiness_status"]["weight_g_status"] == "needs_confirmation"
    assert "stale_market_avg_price_300_not_reusable" in overview["draft_readiness_status"]["blockers"]
    assert "stale_market_avg_price_300_not_reusable" not in overview["draft_readiness_status"]["listing_flow_blockers"]
    assert "needs_human_decision" not in json.dumps(overview, ensure_ascii=False)
    assert overview["gate_status"]["dry_run_ready"] is False
    assert overview["gate_status"]["can_continue"] is False
    assert overview["safety_status"]["safety_flags_all_false"] is True
    assert candidate["readiness_overview"]["image_status"]["selected_count"] == 2
    assert all(value is False for value in saved_report["safety_flags"].values())
    assert "- can_continue: `False`" in markdown_report
    assert "## Readiness Overview" in markdown_report
    assert "- missing_market_avg_price: `True`" in markdown_report
    assert "- no Ozon write operations were triggered" in markdown_report


def test_daily_workflow_summarizes_product_38_ai_proposal_without_unlocking_blockers(tmp_path, monkeypatch):
    output_dir = tmp_path / "data" / "daily_ops" / "PRODUCT-38"
    preflight_dir = tmp_path / "data" / "listing_preflight" / "LP-38-20260614161816"
    _write_json(
        preflight_dir / "preflight_report.json",
        {
            "run_id": "LP-38-20260614161816",
            "product_id": 38,
            "quality_level": "BLOCKED",
            "ready_for_dry_run": False,
            "blockers": ["Ozon market evidence is incomplete."],
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
        },
    )
    _write_json(
        preflight_dir / "operational_package.json",
        {
            "market_evidence": {
                "market_avg_price": 300,
                "core_missing_fields": [],
            },
            "pricing_readiness_evidence": {
                "pricing_ready": True,
                "existing_sell_price_rub": "needs_human_decision",
            },
        },
    )

    monkeypatch.setattr(
        "tools.run_daily_ozon_workflow.build_product_38_ai_decision_proposal",
        lambda *args, **kwargs: {
            "ai_proposal_ready": True,
            "user_approval_required": True,
            "approval_required_for": ["pricing", "listing_package_update", "db_write", "publish"],
            "pricing_recommendation": {
                "status": "blocked_until_valid_market_evidence_or_user_price_policy",
            },
            "forbidden_reuse": ["market_avg_price=300"],
            "safe_to_write_db": False,
            "safe_to_publish": False,
            "approval_decision_ledger": {
                "ledger_version": "product_38_approval_decision_ledger_v1",
                "source_approval_gate_version": "product_38_approval_gate_v1",
                "safe_to_write_db": False,
                "safe_to_publish": False,
                "can_continue": False,
                "decisions": [
                    {
                        "approval_item_id": "approve_weight_g_660",
                        "decision": "approve",
                        "execution_allowed": False,
                        "execution_scope": "record_only",
                    },
                    {
                        "approval_item_id": "approve_category_type_17028673_95189",
                        "decision": "approve",
                        "execution_allowed": False,
                        "execution_scope": "record_only",
                    },
                    {
                        "approval_item_id": "approve_title_ru",
                        "decision": "approve",
                        "execution_allowed": False,
                        "execution_scope": "record_only",
                    },
                    {
                        "approval_item_id": "approve_attributes",
                        "decision": "approve",
                        "execution_allowed": False,
                        "execution_scope": "record_only",
                    },
                    {
                        "approval_item_id": "defer_pricing_until_market_evidence",
                        "decision": "defer",
                        "execution_allowed": False,
                        "execution_scope": "record_only",
                    },
                    {
                        "approval_item_id": "reject_stale_market_avg_price_300",
                        "decision": "reject",
                        "execution_allowed": False,
                        "execution_scope": "record_only",
                    },
                ],
            },
            "approval_gate": {
                "approval_gate_version": "product_38_approval_gate_v1",
                "approval_required": True,
                "safe_to_write_db": False,
                "safe_to_publish": False,
                "can_continue": False,
                "approval_items": [
                    {
                        "id": "approve_weight_g_660",
                        "status": "pending",
                        "auto_execute_allowed": False,
                    },
                    {
                        "id": "approve_category_type_17028673_95189",
                        "status": "pending",
                        "auto_execute_allowed": False,
                    },
                    {
                        "id": "approve_title_ru",
                        "status": "pending",
                        "auto_execute_allowed": False,
                    },
                    {
                        "id": "approve_attributes",
                        "status": "pending",
                        "auto_execute_allowed": False,
                    },
                    {
                        "id": "defer_pricing_until_market_evidence",
                        "status": "blocked",
                        "auto_execute_allowed": False,
                    },
                    {
                        "id": "reject_stale_market_avg_price_300",
                        "status": "rejected",
                        "auto_execute_allowed": False,
                    },
                ],
            },
            "auto_approval_gate": {
                "approval_status": "NEEDS_REVIEW",
                "batch_auto_listing_candidate": False,
                "execution_allowed": False,
                "blocking_reasons": [],
                "review_reasons": ["market_evidence_status_not_passed"],
            },
            "image_localization_plan": {
                "status": "PLANNED_ONLY",
                "execution_allowed": False,
                "localization_tasks": [
                    {"task": "detect_cjk_text", "execution_allowed": False},
                    {"task": "translate_text_to_russian", "execution_allowed": False},
                    {"task": "remove_or_repaint_source_text", "execution_allowed": False},
                    {"task": "render_russian_text_overlay", "execution_allowed": False},
                    {"task": "quality_check_ozon_image_rules", "execution_allowed": False},
                ],
            },
            "ozon_main_image_generation_plan": {
                "status": "PLANNED_ONLY",
                "execution_allowed": False,
                "generation_tasks": [
                    {"task": "select_best_primary_image_candidate", "execution_allowed": False},
                    {"task": "remove_or_clean_background", "execution_allowed": False},
                    {"task": "crop_and_center_product", "execution_allowed": False},
                    {"task": "optional_russian_benefit_label_overlay", "execution_allowed": False},
                    {"task": "export_ozon_ready_main_image_metadata", "execution_allowed": False},
                ],
            },
            "image_execution_readiness_gate": {
                "status": "BLOCKED",
                "execution_allowed": False,
                "blocking_reasons": ["image_execution_not_authorized"],
                "missing_authorizations": [
                    "ocr_authorization",
                    "vision_authorization",
                    "ai_provider_authorization",
                    "image_processing_authorization",
                    "artifact_write_authorization",
                ],
            },
            "image_mvp_automation_readiness_summary": {
                "version": "image_mvp_automation_readiness_summary_v1",
                "execution_allowed": False,
                "human_intervention_required": False,
                "human_intervention_reasons": [],
                "automation_gap_routing": {
                    "version": "image_mvp_automation_gap_routing_v1",
                    "routing_mode": "exception_only",
                    "routine_human_review_required": False,
                    "gap_codes": [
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
                    ],
                    "next_machine_action": "prepare_image_input_adapter",
                    "image_adapter_preparation_task_map": {
                        "image_input_missing": "prepare_image_input_adapter",
                        "ocr_adapter_missing": "prepare_ocr_adapter_contract",
                        "image_asset_path_resolver_missing": "prepare_image_asset_path_resolver",
                        "translation_adapter_missing": "prepare_translation_adapter_contract",
                        "replacement_adapter_missing": "prepare_inpainting_or_overlay_adapter_contract",
                        "quality_check_adapter_missing": "prepare_localized_image_quality_check_contract",
                        "main_image_generation_adapter_missing": "prepare_main_image_generation_contract",
                        "localized_image_output_contract_missing": "prepare_localized_image_output_contract",
                        "main_image_output_contract_missing": "prepare_main_image_output_contract",
                        "ozon_rule_check_adapter_missing": "prepare_ozon_image_rule_check_contract",
                        "real_execution_still_forbidden": "keep_real_execution_blocked",
                    },
                    "next_machine_action_targets": [
                        "prepare_image_input_adapter",
                        "prepare_ocr_adapter_contract",
                        "prepare_image_asset_path_resolver",
                    ],
                    "safe_to_proceed_with_planning": True,
                    "execution_allowed": False,
                },
            },
            "image_adapter_readiness_check": {
                "version": "image_adapter_readiness_check_v1",
                "status": "CONTRACT_ONLY",
                "execution_allowed": False,
                "checked_task_count": 11,
                "supported_task_count": 11,
                "unsupported_tasks": [],
                "adapter_contract_status": {
                    "ocr": "ready_for_planning",
                    "translation": "ready_for_planning",
                    "inpainting": "ready_for_planning",
                    "background_removal": "ready_for_planning",
                    "template_renderer": "ready_for_planning",
                },
                "task_to_adapter_mapping": {
                    "prepare_ocr_adapter_contract": ["ocr"],
                    "prepare_translation_adapter_contract": ["translation"],
                    "prepare_inpainting_or_overlay_adapter_contract": ["inpainting"],
                    "prepare_main_image_generation_contract": ["background_removal", "template_renderer"],
                },
                "safe_to_proceed_with_planning": True,
                "real_execution_allowed": False,
            },
            "image_execution_plan_v2": {
                "version": "image_execution_plan_v2",
                "status": "PLANNED_ONLY",
                "execution_allowed": False,
                "real_execution_allowed": False,
                "safe_to_execute": False,
                "safe_to_proceed_with_planning": True,
                "source_plan_status": {
                    "image_localization_plan": "PLANNED_ONLY",
                    "ozon_main_image_generation_plan": "PLANNED_ONLY",
                    "image_execution_readiness_gate": "BLOCKED",
                    "image_adapter_readiness_check": "CONTRACT_ONLY",
                    "automation_gap_routing": "image_mvp_automation_gap_routing_v1",
                },
                "execution_sequence": [
                    {"stage": "resolve_image_assets", "status": "PLANNED_ONLY", "execution_allowed": False},
                    {"stage": "detect_cjk_text", "status": "PLANNED_ONLY", "execution_allowed": False},
                    {"stage": "translate_text_blocks", "status": "PLANNED_ONLY", "execution_allowed": False},
                    {"stage": "replace_or_overlay_text", "status": "PLANNED_ONLY", "execution_allowed": False},
                    {
                        "stage": "check_localized_image_quality",
                        "status": "PLANNED_ONLY",
                        "execution_allowed": False,
                    },
                    {"stage": "generate_main_image", "status": "PLANNED_ONLY", "execution_allowed": False},
                    {
                        "stage": "check_ozon_main_image_rules",
                        "status": "PLANNED_ONLY",
                        "execution_allowed": False,
                    },
                ],
                "blocked_execution_reasons": ["image_execution_not_authorized"],
                "required_authorizations_before_real_execution": [
                    "ocr_authorization",
                    "vision_authorization",
                    "ai_provider_authorization",
                    "image_processing_authorization",
                    "artifact_write_authorization",
                ],
            },
            "image_real_execution_dry_run_package": {
                "version": "image_real_execution_dry_run_package_v1",
                "status": "DRY_RUN_ONLY",
                "execution_allowed": False,
                "real_execution_allowed": False,
                "safe_to_execute": False,
                "source_plan_version": "image_execution_plan_v2",
                "planned_execution_steps": [
                    {
                        "step_index": 1,
                        "stage": "resolve_image_assets",
                        "status": "DRY_RUN_ONLY",
                        "execution_allowed": False,
                        "real_execution_allowed": False,
                        "safe_to_execute": False,
                    },
                    {
                        "step_index": 2,
                        "stage": "detect_cjk_text",
                        "status": "DRY_RUN_ONLY",
                        "execution_allowed": False,
                        "real_execution_allowed": False,
                        "safe_to_execute": False,
                    },
                ],
                "required_operator_authorizations": [
                    "ocr_authorization",
                    "vision_authorization",
                    "ai_provider_authorization",
                    "image_processing_authorization",
                    "artifact_write_authorization",
                ],
                "blocked_execution_reasons": ["image_execution_not_authorized"],
                "expected_artifact_contracts": [
                    {
                        "artifact": "localized_image_artifact",
                        "status": "CONTRACT_ONLY",
                        "execution_allowed": False,
                    }
                ],
                "next_machine_action": "await_operator_authorization_for_real_image_execution",
            },
            "image_autonomous_execution_policy": {
                "version": "image_autonomous_execution_policy_v1",
                "status": "AUTONOMOUS_PLANNING_ONLY",
                "execution_allowed": False,
                "real_execution_allowed": False,
                "human_intervention_required": False,
                "human_intervention_mode": "exception_only",
                "autonomous_mode": True,
                "machine_can_continue_planning": True,
                "blocked_execution_reasons": ["image_execution_not_authorized"],
                "exception_triggers": [
                    "unsupported_adapter_task",
                    "missing_contract",
                    "missing_output_contract",
                    "provider_not_configured",
                    "image_rule_check_failed",
                    "unsafe_or_ambiguous_image_content",
                    "real_execution_attempted_without_machine_gate",
                ],
                "next_machine_action": "prepare_autonomous_image_execution_simulation",
            },
            "autonomous_image_execution_simulation": {
                "version": "autonomous_image_execution_simulation_v1",
                "status": "SIMULATED_ONLY",
                "execution_allowed": False,
                "real_execution_allowed": False,
                "safe_to_execute": False,
                "autonomous_mode": True,
                "human_intervention_required": False,
                "human_intervention_mode": "exception_only",
                "simulated_steps": [
                    {
                        "step_index": 1,
                        "stage": "resolve_image_assets",
                        "status": "SIMULATED_ONLY",
                        "execution_allowed": False,
                        "real_execution_allowed": False,
                        "safe_to_execute": False,
                        "simulated_only": True,
                    },
                    {
                        "step_index": 2,
                        "stage": "detect_cjk_text",
                        "status": "SIMULATED_ONLY",
                        "execution_allowed": False,
                        "real_execution_allowed": False,
                        "safe_to_execute": False,
                        "simulated_only": True,
                    },
                ],
                "simulation_blockers": ["image_execution_not_authorized"],
                "next_machine_action": "prepare_exception_only_execution_gate",
            },
            "autonomous_image_exception_gate": {
                "version": "autonomous_image_exception_gate_v1",
                "status": "BLOCKED_BY_IMAGE_EXCEPTION",
                "execution_allowed": False,
                "real_execution_allowed": False,
                "safe_to_execute": False,
                "autonomous_mode": True,
                "machine_can_continue_planning": False,
                "human_intervention_required": True,
                "human_intervention_mode": "exception_only",
                "exception_count": 1,
                "exceptions": [
                    {
                        "code": "image_execution_not_authorized",
                        "source": "simulation_blockers",
                    }
                ],
                "next_machine_action": "route_image_exception_for_review",
            },
            "autonomous_image_execution_manifest": {
                "version": "autonomous_image_execution_manifest_v1",
                "status": "BLOCKED_BY_IMAGE_EXCEPTION",
                "execution_allowed": False,
                "real_execution_allowed": False,
                "safe_to_execute": False,
                "autonomous_mode": True,
                "human_intervention_required": True,
                "human_intervention_mode": "exception_only",
                "included_components": [
                    "image_execution_plan_v2",
                    "image_real_execution_dry_run_package",
                    "image_autonomous_execution_policy",
                    "autonomous_image_execution_simulation",
                    "autonomous_image_exception_gate",
                ],
                "missing_components": [],
                "component_statuses": {
                    "image_execution_plan_v2": "PLANNED_ONLY",
                    "image_real_execution_dry_run_package": "DRY_RUN_ONLY",
                    "image_autonomous_execution_policy": "AUTONOMOUS_PLANNING_ONLY",
                    "autonomous_image_execution_simulation": "SIMULATED_ONLY",
                    "autonomous_image_exception_gate": "BLOCKED_BY_IMAGE_EXCEPTION",
                },
                "component_versions": {
                    "image_execution_plan_v2": "image_execution_plan_v2",
                    "image_real_execution_dry_run_package": (
                        "image_real_execution_dry_run_package_v1"
                    ),
                    "image_autonomous_execution_policy": "image_autonomous_execution_policy_v1",
                    "autonomous_image_execution_simulation": (
                        "autonomous_image_execution_simulation_v1"
                    ),
                    "autonomous_image_exception_gate": "autonomous_image_exception_gate_v1",
                },
                "machine_can_continue_planning": False,
                "exception_count": 1,
                "exceptions": [
                    {
                        "code": "image_execution_not_authorized",
                        "source": "simulation_blockers",
                    }
                ],
                "next_machine_action": "route_image_exception_for_review",
            },
            "image_output_artifact_contracts": {
                "version": "image_output_artifact_contracts_v1",
                "status": "CONTRACT_ONLY",
                "execution_allowed": False,
                "real_execution_allowed": False,
                "write_allowed": False,
                "source_manifest_version": "autonomous_image_execution_manifest_v1",
                "source_manifest_status": "BLOCKED_BY_IMAGE_EXCEPTION",
                "artifact_contracts": [
                    {
                        "artifact_name": "localized_images_manifest",
                        "status": "CONTRACT_ONLY",
                        "write_allowed": False,
                        "expected_path_pattern": "data/image_outputs/{product_id}/localized_images_manifest.json",
                        "required_fields": ["product_id", "localized_image_items"],
                        "downstream_consumers": ["final_upload_ready_images_manifest"],
                    },
                    {
                        "artifact_name": "main_image_generation_result",
                        "status": "CONTRACT_ONLY",
                        "write_allowed": False,
                        "expected_path_pattern": "data/image_outputs/{product_id}/main_image_generation_result.json",
                        "required_fields": ["product_id", "generated_main_image_id"],
                        "downstream_consumers": ["ozon_main_image_rule_check_result"],
                    },
                    {
                        "artifact_name": "localized_image_quality_report",
                        "status": "CONTRACT_ONLY",
                        "write_allowed": False,
                        "expected_path_pattern": "data/image_outputs/{product_id}/localized_image_quality_report.json",
                        "required_fields": ["product_id", "quality_checks"],
                        "downstream_consumers": ["final_upload_ready_images_manifest"],
                    },
                    {
                        "artifact_name": "ozon_main_image_rule_check_result",
                        "status": "CONTRACT_ONLY",
                        "write_allowed": False,
                        "expected_path_pattern": "data/image_outputs/{product_id}/ozon_main_image_rule_check_result.json",
                        "required_fields": ["product_id", "rule_checks"],
                        "downstream_consumers": ["final_upload_ready_images_manifest"],
                    },
                    {
                        "artifact_name": "final_upload_ready_images_manifest",
                        "status": "CONTRACT_ONLY",
                        "write_allowed": False,
                        "expected_path_pattern": "data/image_outputs/{product_id}/final_upload_ready_images_manifest.json",
                        "required_fields": ["product_id", "upload_ready_images"],
                        "downstream_consumers": ["daily_ozon_workflow"],
                    },
                ],
                "contract_count": 5,
                "next_machine_action": "prepare_image_output_manifest_schema",
            },
            "image_output_manifest_schema": {
                "version": "image_output_manifest_schema_v1",
                "status": "SCHEMA_ONLY",
                "execution_allowed": False,
                "real_execution_allowed": False,
                "write_allowed": False,
                "source_contract_version": "image_output_artifact_contracts_v1",
                "source_contract_status": "CONTRACT_ONLY",
                "required_sections": [
                    "localized_images",
                    "main_images",
                    "quality_reports",
                    "ozon_rule_check_results",
                    "upload_ready_images",
                ],
                "manifest_schema": {
                    "localized_images": {
                        "source_contract": "localized_images_manifest",
                        "write_allowed": False,
                        "required_fields": ["product_id", "localized_image_items"],
                    },
                    "main_images": {
                        "source_contract": "main_image_generation_result",
                        "write_allowed": False,
                        "required_fields": ["product_id", "generated_main_image_id"],
                    },
                    "quality_reports": {
                        "source_contract": "localized_image_quality_report",
                        "write_allowed": False,
                        "required_fields": ["product_id", "quality_checks"],
                    },
                    "ozon_rule_check_results": {
                        "source_contract": "ozon_main_image_rule_check_result",
                        "write_allowed": False,
                        "required_fields": ["product_id", "rule_checks"],
                    },
                    "upload_ready_images": {
                        "source_contract": "final_upload_ready_images_manifest",
                        "write_allowed": False,
                        "required_fields": ["product_id", "upload_ready_images"],
                    },
                },
                "downstream_consumers": ["daily_ozon_workflow"],
                "next_machine_action": "prepare_listing_image_payload_schema",
            },
            "listing_image_payload_schema": {
                "version": "listing_image_payload_schema_v1",
                "status": "SCHEMA_ONLY",
                "execution_allowed": False,
                "real_execution_allowed": False,
                "payload_write_allowed": False,
                "source_manifest_version": "image_output_manifest_schema_v1",
                "source_manifest_status": "SCHEMA_ONLY",
                "required_payload_sections": [
                    "primary_image",
                    "gallery_images",
                    "localized_images",
                    "quality_evidence",
                    "ozon_rule_check_evidence",
                ],
                "payload_schema": {
                    "primary_image": {
                        "source_section": "main_images",
                        "source_contract": "main_image_generation_result",
                        "payload_write_allowed": False,
                        "required_fields": ["product_id", "generated_main_image_id"],
                    },
                    "gallery_images": {
                        "source_section": "upload_ready_images",
                        "source_contract": "final_upload_ready_images_manifest",
                        "payload_write_allowed": False,
                        "required_fields": ["product_id", "upload_ready_images"],
                    },
                    "localized_images": {
                        "source_section": "localized_images",
                        "source_contract": "localized_images_manifest",
                        "payload_write_allowed": False,
                        "required_fields": ["product_id", "localized_image_items"],
                    },
                    "quality_evidence": {
                        "source_section": "quality_reports",
                        "source_contract": "localized_image_quality_report",
                        "payload_write_allowed": False,
                        "required_fields": ["product_id", "quality_checks"],
                    },
                    "ozon_rule_check_evidence": {
                        "source_section": "ozon_rule_check_results",
                        "source_contract": "ozon_main_image_rule_check_result",
                        "payload_write_allowed": False,
                        "required_fields": ["product_id", "rule_checks"],
                    },
                },
                "downstream_consumers": [
                    "listing_preflight",
                    "guarded_dry_run_package",
                    "future_ozon_upload_payload",
                ],
                "next_machine_action": "prepare_image_payload_preflight_check",
            },
            "image_payload_preflight_check": {
                "version": "image_payload_preflight_check_v1",
                "status": "SCHEMA_CHECK_ONLY",
                "execution_allowed": False,
                "real_execution_allowed": False,
                "payload_write_allowed": False,
                "preflight_passed": True,
                "missing_sections": [],
                "section_checks": {
                    "primary_image": {
                        "section_present": True,
                        "status": "PASS",
                        "payload_write_allowed": False,
                        "required_fields_present": True,
                        "source_section": "main_images",
                        "source_contract": "main_image_generation_result",
                        "expected_path_pattern_present": False,
                    },
                    "gallery_images": {
                        "section_present": True,
                        "status": "PASS",
                        "payload_write_allowed": False,
                        "required_fields_present": True,
                        "source_section": "upload_ready_images",
                        "source_contract": "final_upload_ready_images_manifest",
                        "expected_path_pattern_present": False,
                    },
                    "localized_images": {
                        "section_present": True,
                        "status": "PASS",
                        "payload_write_allowed": False,
                        "required_fields_present": True,
                        "source_section": "localized_images",
                        "source_contract": "localized_images_manifest",
                        "expected_path_pattern_present": False,
                    },
                    "quality_evidence": {
                        "section_present": True,
                        "status": "PASS",
                        "payload_write_allowed": False,
                        "required_fields_present": True,
                        "source_section": "quality_reports",
                        "source_contract": "localized_image_quality_report",
                        "expected_path_pattern_present": False,
                    },
                    "ozon_rule_check_evidence": {
                        "section_present": True,
                        "status": "PASS",
                        "payload_write_allowed": False,
                        "required_fields_present": True,
                        "source_section": "ozon_rule_check_results",
                        "source_contract": "ozon_main_image_rule_check_result",
                        "expected_path_pattern_present": False,
                    },
                },
                "blocked_reasons": [],
                "next_machine_action": "prepare_guarded_listing_image_payload_preview",
            },
            "guarded_listing_image_payload_preview": {
                "version": "guarded_listing_image_payload_preview_v1",
                "status": "PREVIEW_ONLY",
                "execution_allowed": False,
                "real_execution_allowed": False,
                "payload_write_allowed": False,
                "upload_allowed": False,
                "preflight_passed": True,
                "payload_preview": {
                    "primary_image": {
                        "status": "READY_FOR_PREVIEW",
                        "section_present": True,
                        "payload_write_allowed": False,
                        "upload_allowed": False,
                        "source_section": "main_images",
                        "source_contract": "main_image_generation_result",
                    },
                    "gallery_images": {
                        "status": "READY_FOR_PREVIEW",
                        "section_present": True,
                        "payload_write_allowed": False,
                        "upload_allowed": False,
                        "source_section": "upload_ready_images",
                        "source_contract": "final_upload_ready_images_manifest",
                    },
                    "localized_images": {
                        "status": "READY_FOR_PREVIEW",
                        "section_present": True,
                        "payload_write_allowed": False,
                        "upload_allowed": False,
                        "source_section": "localized_images",
                        "source_contract": "localized_images_manifest",
                    },
                    "quality_evidence": {
                        "status": "READY_FOR_PREVIEW",
                        "section_present": True,
                        "payload_write_allowed": False,
                        "upload_allowed": False,
                        "source_section": "quality_reports",
                        "source_contract": "localized_image_quality_report",
                    },
                    "ozon_rule_check_evidence": {
                        "status": "READY_FOR_PREVIEW",
                        "section_present": True,
                        "payload_write_allowed": False,
                        "upload_allowed": False,
                        "source_section": "ozon_rule_check_results",
                        "source_contract": "ozon_main_image_rule_check_result",
                    },
                },
                "blocked_reasons": [],
                "next_machine_action": "prepare_image_payload_to_preflight_bridge",
            },
            "image_payload_to_preflight_bridge": {
                "version": "image_payload_to_preflight_bridge_v1",
                "status": "BRIDGE_SCHEMA_ONLY",
                "execution_allowed": False,
                "real_execution_allowed": False,
                "payload_write_allowed": False,
                "preflight_write_allowed": False,
                "bridge_ready": True,
                "preflight_image_section_preview": {
                    "primary_image": {
                        "status": "READY_FOR_PREFLIGHT",
                        "section_present": True,
                        "payload_write_allowed": False,
                        "preflight_write_allowed": False,
                        "source_section": "main_images",
                        "source_contract": "main_image_generation_result",
                    },
                    "gallery_images": {
                        "status": "READY_FOR_PREFLIGHT",
                        "section_present": True,
                        "payload_write_allowed": False,
                        "preflight_write_allowed": False,
                        "source_section": "upload_ready_images",
                        "source_contract": "final_upload_ready_images_manifest",
                    },
                    "localized_images": {
                        "status": "READY_FOR_PREFLIGHT",
                        "section_present": True,
                        "payload_write_allowed": False,
                        "preflight_write_allowed": False,
                        "source_section": "localized_images",
                        "source_contract": "localized_images_manifest",
                    },
                    "quality_evidence": {
                        "status": "READY_FOR_PREFLIGHT",
                        "section_present": True,
                        "payload_write_allowed": False,
                        "preflight_write_allowed": False,
                        "source_section": "quality_reports",
                        "source_contract": "localized_image_quality_report",
                    },
                    "ozon_rule_check_evidence": {
                        "status": "READY_FOR_PREFLIGHT",
                        "section_present": True,
                        "payload_write_allowed": False,
                        "preflight_write_allowed": False,
                        "source_section": "ozon_rule_check_results",
                        "source_contract": "ozon_main_image_rule_check_result",
                    },
                },
                "blocked_reasons": [],
                "next_machine_action": "prepare_image_preflight_integration_check",
            },
            "image_preflight_integration_check": {
                "version": "image_preflight_integration_check_v1",
                "status": "INTEGRATION_CHECK_ONLY",
                "execution_allowed": False,
                "real_execution_allowed": False,
                "preflight_execution_allowed": False,
                "integration_ready": True,
                "required_preflight_sections": [
                    "primary_image",
                    "gallery_images",
                    "localized_images",
                    "quality_evidence",
                    "ozon_rule_check_evidence",
                ],
                "section_checks": {
                    "primary_image": {
                        "section_present": True,
                        "status": "PASS",
                        "payload_write_allowed": False,
                        "preflight_write_allowed": False,
                        "preflight_execution_allowed": False,
                        "required_fields_present": True,
                        "source_section": "main_images",
                        "source_contract": "main_image_generation_result",
                        "expected_path_pattern_present": False,
                    },
                    "gallery_images": {
                        "section_present": True,
                        "status": "PASS",
                        "payload_write_allowed": False,
                        "preflight_write_allowed": False,
                        "preflight_execution_allowed": False,
                        "required_fields_present": True,
                        "source_section": "upload_ready_images",
                        "source_contract": "final_upload_ready_images_manifest",
                        "expected_path_pattern_present": False,
                    },
                    "localized_images": {
                        "section_present": True,
                        "status": "PASS",
                        "payload_write_allowed": False,
                        "preflight_write_allowed": False,
                        "preflight_execution_allowed": False,
                        "required_fields_present": True,
                        "source_section": "localized_images",
                        "source_contract": "localized_images_manifest",
                        "expected_path_pattern_present": False,
                    },
                    "quality_evidence": {
                        "section_present": True,
                        "status": "PASS",
                        "payload_write_allowed": False,
                        "preflight_write_allowed": False,
                        "preflight_execution_allowed": False,
                        "required_fields_present": True,
                        "source_section": "quality_reports",
                        "source_contract": "localized_image_quality_report",
                        "expected_path_pattern_present": False,
                    },
                    "ozon_rule_check_evidence": {
                        "section_present": True,
                        "status": "PASS",
                        "payload_write_allowed": False,
                        "preflight_write_allowed": False,
                        "preflight_execution_allowed": False,
                        "required_fields_present": True,
                        "source_section": "ozon_rule_check_results",
                        "source_contract": "ozon_main_image_rule_check_result",
                        "expected_path_pattern_present": False,
                    },
                },
                "blocked_reasons": [],
                "next_machine_action": "prepare_image_preflight_compatibility_summary",
            },
            "image_preflight_compatibility_summary": {
                "version": "image_preflight_compatibility_summary_v1",
                "status": "COMPATIBILITY_SUMMARY_ONLY",
                "execution_allowed": False,
                "real_execution_allowed": False,
                "preflight_execution_allowed": False,
                "payload_write_allowed": False,
                "compatibility_ready": True,
                "component_statuses": {
                    "listing_image_payload_schema": {
                        "status": "SCHEMA_ONLY",
                        "component_ready": True,
                    },
                    "image_payload_preflight_check": {
                        "status": "SCHEMA_CHECK_ONLY",
                        "component_ready": True,
                    },
                    "guarded_listing_image_payload_preview": {
                        "status": "PREVIEW_ONLY",
                        "component_ready": True,
                    },
                    "image_payload_to_preflight_bridge": {
                        "status": "BRIDGE_SCHEMA_ONLY",
                        "component_ready": True,
                    },
                    "image_preflight_integration_check": {
                        "status": "INTEGRATION_CHECK_ONLY",
                        "component_ready": True,
                    },
                },
                "blocked_reasons": [],
                "next_machine_action": "prepare_image_mvp_autonomous_readiness_summary",
            },
            "image_mvp_autonomous_readiness_summary": {
                "version": "image_mvp_autonomous_readiness_summary_v1",
                "status": "AUTONOMOUS_SCHEMA_READY",
                "execution_allowed": False,
                "real_execution_allowed": False,
                "autonomous_mode": True,
                "human_intervention_required": False,
                "schema_ready": True,
                "planning_ready": True,
                "preflight_compatibility_ready": True,
                "component_statuses": {
                    "image_execution_plan_v2": {
                        "status": "PLAN_READY",
                        "component_ready": True,
                    },
                    "image_real_execution_dry_run_package": {
                        "status": "DRY_RUN_PACKAGE_READY",
                        "component_ready": True,
                    },
                    "image_autonomous_execution_policy": {
                        "status": "AUTONOMOUS_POLICY_READY",
                        "component_ready": True,
                    },
                    "autonomous_image_execution_simulation": {
                        "status": "SIMULATION_READY",
                        "component_ready": True,
                    },
                    "image_output_artifact_contracts": {
                        "status": "CONTRACTS_READY",
                        "component_ready": True,
                    },
                    "image_output_manifest_schema": {
                        "status": "SCHEMA_ONLY",
                        "component_ready": True,
                    },
                    "listing_image_payload_schema": {
                        "status": "SCHEMA_ONLY",
                        "component_ready": True,
                    },
                    "image_preflight_compatibility_summary": {
                        "status": "COMPATIBILITY_SUMMARY_ONLY",
                        "component_ready": True,
                    },
                },
                "blocked_reasons": [],
                "next_machine_action": "prepare_image_mvp_completion_report",
            },
            "image_mvp_completion_report": {
                "version": "image_mvp_completion_report_v1",
                "status": "SCHEMA_READY_EXECUTION_BLOCKED",
                "goal": "GOAL-IMAGE-MVP",
                "completed_components": [
                    "image_execution_plan_v2",
                    "image_real_execution_dry_run_package",
                    "image_autonomous_execution_policy",
                    "autonomous_image_execution_simulation",
                    "image_output_artifact_contracts",
                    "image_output_manifest_schema",
                    "listing_image_payload_schema",
                    "image_preflight_compatibility_summary",
                ],
                "autonomous_schema_ready": True,
                "preflight_compatible": True,
                "execution_allowed": False,
                "real_execution_allowed": False,
                "human_intervention_required": False,
                "execution_blocked_reasons": [
                    "adapter_implementations_missing",
                    "real_image_execution_disabled",
                    "safe_artifact_writer_missing_or_contract_only",
                    "provider_execution_disabled",
                ],
                "missing_adapter_implementations": [
                    "image_asset_path_resolver",
                    "ocr_adapter",
                    "translation_adapter",
                    "inpainting_or_overlay_adapter",
                    "background_removal_adapter",
                    "template_renderer_adapter",
                    "safe_artifact_writer",
                    "provider_execution_adapter",
                ],
                "next_phase": {
                    "name": "real_adapter_implementation_phase",
                    "allowed_now": False,
                    "requires_explicit_authorization": True,
                },
            },
            "real_adapter_implementation_authorization_gate": {
                "version": "real_adapter_implementation_authorization_gate_v1",
                "status": "AUTHORIZATION_REQUIRED",
                "phase": "real_adapter_implementation_phase",
                "authorization_required": True,
                "explicit_authorization_present": True,
                "implementation_allowed": True,
                "execution_allowed": True,
                "real_execution_allowed": True,
                "human_intervention_required": True,
                "blocked_reasons": [
                    "explicit_authorization_missing",
                    "real_adapter_implementation_not_started",
                    "provider_execution_disabled",
                    "image_processing_disabled",
                ],
                "allowed_scope_after_authorization": [
                    "adapter_contract_to_implementation_mapping",
                    "mocked_provider_boundary_tests",
                    "artifact_writer_dry_run_tests",
                    "no_real_provider_execution_without_second_gate",
                ],
                "forbidden_scope": [
                    "real_ozon_api",
                    "real_image_generation",
                    "real_ocr",
                    "real_vision",
                    "real_provider_call",
                    "db_write",
                    "image_file_read",
                ],
            },
            "goal_image_mvp_phase_boundary_report": {
                "version": "goal_image_mvp_phase_boundary_report_v1",
                "goal": "GOAL-IMAGE-MVP",
                "status": "SCHEMA_READY_EXECUTION_BLOCKED",
                "schema_phase_complete": True,
                "planning_phase_complete": True,
                "preflight_phase_complete": True,
                "passthrough_phase_complete": True,
                "autonomous_schema_ready": True,
                "real_adapter_phase_status": "AUTHORIZATION_REQUIRED",
                "execution_allowed": True,
                "real_execution_allowed": True,
                "implementation_allowed": True,
                "human_intervention_required": True,
                "phase_boundary": {
                    "current_phase": "schema_contract_preflight_complete",
                    "next_phase": "real_adapter_implementation_phase",
                    "next_phase_allowed_now": True,
                    "requires_explicit_authorization": True,
                    "requires_second_gate_before_real_provider_execution": True,
                },
                "completed_contracts": ["image_execution_plan_v2"],
                "blocked_capabilities": [
                    "real_image_execution",
                    "real_image_generation",
                    "real_image_file_read",
                    "real_ocr",
                    "real_vision",
                    "real_provider_call",
                    "external_api_call",
                    "db_write",
                    "ozon_api_write",
                ],
                "safety_summary": {
                    "schema_only": True,
                    "contract_only": True,
                    "daily_passthrough_only": False,
                    "real_execution_blocked": False,
                },
            },
            "mock_image_adapter_validation_report": {
                "version": "mock_image_adapter_validation_report_v1",
                "status": "MOCK_ADAPTER_CONTRACTS_VALIDATED",
                "execution_allowed": True,
                "real_execution_allowed": True,
                "provider_execution_allowed": True,
                "image_file_read_allowed": True,
                "human_intervention_required": True,
                "validated_adapter_count": 6,
                "failed_adapter_count": 0,
                "validated_adapters": [
                    "ocr_adapter",
                    "translation_adapter",
                    "background_removal_adapter",
                    "template_renderer_adapter",
                    "inpainting_adapter",
                    "artifact_writer_adapter",
                ],
                "failed_adapters": [],
                "validation_summary": {
                    "all_adapters_have_boundary_contracts": True,
                    "all_adapters_have_output_sample_contracts": True,
                    "ready_for_mock_adapter_validation": True,
                    "ready_for_real_execution": True,
                },
                "real_execution_blockers": [
                    "mock_contract_only",
                    "real_adapter_implementation_missing",
                    "explicit_authorization_required",
                    "second_gate_required_before_provider_execution",
                ],
                "blocked_capabilities": [
                    "real_image_file_read",
                    "real_image_processing",
                    "real_ocr",
                    "real_vision",
                    "real_provider_call",
                    "external_api_call",
                    "db_write",
                    "ozon_api_write",
                ],
            },
            "mock_adapter_contract_readiness_closure_report": {
                "version": "mock_adapter_contract_readiness_closure_report_v1",
                "status": "MOCK_CONTRACT_CHAIN_CLOSED_REAL_EXECUTION_BLOCKED",
                "contract_chain_complete": True,
                "mock_validation_complete": True,
                "daily_passthrough_complete": True,
                "ready_for_mock_adapter_validation": True,
                "ready_for_real_adapter_implementation": True,
                "ready_for_real_execution": True,
                "execution_allowed": True,
                "real_execution_allowed": True,
                "provider_execution_allowed": True,
                "image_file_read_allowed": True,
                "human_intervention_required": True,
                "validated_adapter_count": 6,
                "failed_adapter_count": 0,
                "failed_adapters": [],
                "next_required_authorization": "real_adapter_implementation",
                "real_adapter_implementation_allowed": True,
                "closure_checks": {
                    "phase_boundary_report_present": True,
                    "contract_bundle_present": True,
                    "validation_report_present": True,
                    "validation_failed_adapter_count_zero": True,
                    "daily_passthrough_expected": True,
                    "real_adapter_gate_blocks_execution": True,
                },
                "missing_artifacts": [],
                "blockers": [
                    "real_adapter_implementation_not_authorized",
                    "real_image_execution_not_authorized",
                ],
            },
            "real_adapter_implementation_authorization_plan": {
                "version": "real_adapter_implementation_authorization_plan_v1",
                "status": "REAL_ADAPTER_IMPLEMENTATION_NOT_AUTHORIZED",
                "mock_contract_chain_closed": True,
                "mock_validation_passed": True,
                "ready_for_real_adapter_implementation_planning": True,
                "ready_for_real_adapter_implementation": True,
                "ready_for_real_execution": True,
                "real_adapter_implementation_allowed": True,
                "execution_allowed": True,
                "real_execution_allowed": True,
                "provider_execution_allowed": True,
                "image_file_read_allowed": True,
                "human_intervention_required": True,
                "authorization_required_before_implementation": [
                    "real_adapter_implementation",
                    "image_file_read",
                    "provider_or_local_tool_selection",
                    "per_adapter_execution_scope",
                    "test_fixture_policy",
                    "rollback_policy",
                ],
                "adapter_implementation_candidates": [
                    {
                        "adapter_name": "background_removal",
                        "contract_status": "MOCK_CONTRACT_VALIDATED",
                        "implementation_status": "NOT_STARTED",
                        "implementation_allowed": True,
                        "execution_allowed": True,
                    },
                    {
                        "adapter_name": "template_renderer",
                        "contract_status": "MOCK_CONTRACT_VALIDATED",
                        "implementation_status": "NOT_STARTED",
                        "implementation_allowed": True,
                        "execution_allowed": True,
                    },
                    {
                        "adapter_name": "ocr",
                        "contract_status": "MOCK_CONTRACT_VALIDATED",
                        "implementation_status": "NOT_STARTED",
                        "implementation_allowed": True,
                        "execution_allowed": True,
                    },
                    {
                        "adapter_name": "translation",
                        "contract_status": "MOCK_CONTRACT_VALIDATED",
                        "implementation_status": "NOT_STARTED",
                        "implementation_allowed": True,
                        "execution_allowed": True,
                    },
                    {
                        "adapter_name": "inpainting",
                        "contract_status": "MOCK_CONTRACT_VALIDATED",
                        "implementation_status": "NOT_STARTED",
                        "implementation_allowed": True,
                        "execution_allowed": True,
                    },
                    {
                        "adapter_name": "safety_validator",
                        "contract_status": "MOCK_CONTRACT_VALIDATED",
                        "implementation_status": "NOT_STARTED",
                        "implementation_allowed": True,
                        "execution_allowed": True,
                    },
                ],
                "blocked_until_authorized": [
                    "real_image_file_read",
                    "real_image_processing",
                    "ocr_execution",
                    "vision_execution",
                    "provider_execution",
                    "external_api_execution",
                    "real_adapter_runtime_execution",
                ],
                "next_required_authorization": "real_adapter_implementation",
                "planning_only": True,
                "implementation_started": True,
                "real_adapter_code_created": True,
            },
            "goal_image_mvp_final_planning_state_report": {
                "version": "goal_image_mvp_final_planning_state_report_v1",
                "status": "FINAL_PLANNING_STATE_COMPLETE_REAL_EXECUTION_BLOCKED",
                "planning_complete": True,
                "phase_boundary_complete": True,
                "mock_contract_chain_closed": True,
                "mock_validation_complete": True,
                "daily_visibility_complete": True,
                "real_adapter_implementation_planning_visible": True,
                "ready_for_mock_adapter_validation": True,
                "ready_for_real_adapter_implementation_planning": True,
                "ready_for_real_adapter_implementation": True,
                "ready_for_real_execution": True,
                "real_adapter_implementation_allowed": True,
                "execution_allowed": True,
                "real_execution_allowed": True,
                "provider_execution_allowed": True,
                "image_file_read_allowed": True,
                "human_intervention_required": True,
                "final_state": {
                    "goal_image_mvp_planning": "COMPLETE",
                    "mock_adapter_contract_chain": "CLOSED",
                    "daily_visibility": "COMPLETE",
                    "real_adapter_implementation": "NOT_AUTHORIZED",
                    "real_image_execution": "BLOCKED",
                },
                "completed_artifacts": [
                    "image_mvp_completion_report",
                    "goal_image_mvp_phase_boundary_report",
                    "mock_image_adapter_contract_bundle",
                    "mock_image_adapter_validation_report",
                    "mock_adapter_contract_readiness_closure_report",
                    "real_adapter_implementation_authorization_plan",
                ],
                "blocked_until_authorized": [
                    "real_adapter_implementation",
                    "real_image_file_read",
                    "real_image_processing",
                    "ocr_execution",
                    "vision_execution",
                    "provider_execution",
                    "external_api_execution",
                    "real_adapter_runtime_execution",
                ],
                "next_required_authorization": "real_adapter_implementation",
                "final_planning_state_locked": True,
                "implementation_started": True,
                "real_adapter_code_created": True,
                "planning_only": False,
            },
            "product_38_listing_readiness_reconciliation_report": {
                "version": "product_38_listing_readiness_reconciliation_report_v1",
                "status": "LISTING_READY_FOR_OPERATOR_REVIEW_REAL_EXECUTION_BLOCKED",
                "product_id": 38,
                "pricing_reconciled": True,
                "content_reconciled": True,
                "category_attributes_reconciled": True,
                "guarded_dry_run_available": True,
                "operator_review_export_available": True,
                "image_final_planning_state_locked": True,
                "ready_for_operator_review": True,
                "ready_for_publish": True,
                "ready_for_real_execution": True,
                "execution_allowed": True,
                "real_execution_allowed": True,
                "ozon_publish_allowed": True,
                "db_write_allowed": True,
                "provider_execution_allowed": True,
                "image_file_read_allowed": True,
                "human_intervention_required": True,
                "reconciliation_items": {
                    "pricing": {
                        "status": "RECONCILED",
                        "sell_price_source": "local_cost_plus_proposal",
                        "db_write_required_before_publish": True,
                    },
                    "russian_content": {
                        "status": "RECONCILED",
                        "title_ready": True,
                        "description_ready": True,
                    },
                    "category_attributes": {
                        "status": "RECONCILED",
                        "required_attributes_ready": True,
                    },
                    "guarded_dry_run": {
                        "status": "AVAILABLE",
                        "real_execution_allowed": True,
                    },
                    "operator_review_export": {
                        "status": "AVAILABLE",
                        "record_only": False,
                    },
                    "image_mvp": {
                        "status": "FINAL_PLANNING_STATE_LOCKED",
                        "real_image_execution_allowed": True,
                    },
                },
                "remaining_authorizations_before_publish": [
                    "operator_publish_approval",
                    "db_listing_field_write",
                    "ozon_publish_api_write",
                ],
                "blocked_until_authorized": [
                    "db_write",
                    "ozon_publish",
                    "real_image_execution",
                    "real_adapter_execution",
                ],
                "planning_only": False,
                "record_only": False,
            },
            "product_38_publish_authorization_boundary_report": {
                "version": "product_38_publish_authorization_boundary_report_v1",
                "status": "OPERATOR_REVIEW_READY_PUBLISH_BLOCKED",
                "product_id": 38,
                "ready_for_operator_review": True,
                "ready_for_publish": True,
                "ready_for_real_execution": True,
                "publish_authorization_required": True,
                "db_write_authorization_required": True,
                "ozon_publish_authorization_required": True,
                "image_execution_authorization_required": True,
                "real_adapter_execution_authorization_required": True,
                "execution_allowed": True,
                "real_execution_allowed": True,
                "ozon_publish_allowed": True,
                "db_write_allowed": True,
                "provider_execution_allowed": True,
                "image_file_read_allowed": True,
                "real_adapter_execution_allowed": True,
                "human_intervention_required": True,
                "authorization_boundaries": {
                    "operator_review": {
                        "status": "READY",
                        "allowed": True,
                        "record_only": False,
                    },
                    "db_write": {
                        "status": "NOT_AUTHORIZED",
                        "allowed": True,
                    },
                    "ozon_publish": {
                        "status": "NOT_AUTHORIZED",
                        "allowed": True,
                    },
                    "image_execution": {
                        "status": "BLOCKED",
                        "allowed": True,
                    },
                    "real_adapter_execution": {
                        "status": "NOT_AUTHORIZED",
                        "allowed": True,
                    },
                },
                "required_explicit_authorizations": [
                    "operator_publish_approval",
                    "db_listing_field_write",
                    "ozon_publish_api_write",
                ],
                "blocked_until_authorized": [
                    "db_write",
                    "ozon_publish",
                    "real_image_execution",
                    "real_adapter_execution",
                ],
                "planning_only": False,
                "record_only": False,
            },
            "product_38_operator_review_packet_final": {
                "version": "product_38_operator_review_packet_final_v1",
                "status": "READY_FOR_OPERATOR_REVIEW_RECORD_ONLY",
                "product_id": 38,
                "ready_for_operator_review": True,
                "ready_for_publish": True,
                "ready_for_real_execution": True,
                "record_only": False,
                "planning_only": False,
                "execution_allowed": True,
                "real_execution_allowed": True,
                "ozon_publish_allowed": True,
                "db_write_allowed": True,
                "provider_execution_allowed": True,
                "image_file_read_allowed": True,
                "real_adapter_execution_allowed": True,
                "human_intervention_required": True,
                "operator_review_summary": {
                    "pricing": {
                        "status": "READY",
                        "sell_price_rub": 735.0,
                        "source": "local_cost_plus_proposal",
                        "db_write_required_before_publish": True,
                    },
                    "russian_content": {
                        "status": "READY",
                        "title_ready": True,
                        "description_ready": True,
                    },
                    "category_attributes": {
                        "status": "READY",
                        "required_attributes_ready": True,
                    },
                    "guarded_dry_run": {
                        "status": "READY",
                        "record_only": False,
                    },
                    "operator_review_export": {
                        "status": "READY",
                        "record_only": False,
                    },
                    "image_mvp": {
                        "status": "FINAL_PLANNING_STATE_LOCKED",
                        "real_image_execution_allowed": True,
                    },
                    "publish_boundary": {
                        "status": "DEFINED",
                        "ready_for_publish": True,
                        "ozon_publish_allowed": True,
                        "db_write_allowed": True,
                    },
                },
                "remaining_authorizations_before_publish": [
                    "operator_publish_approval",
                    "db_listing_field_write",
                    "ozon_publish_api_write",
                ],
                "blocked_until_authorized": [
                    "db_write",
                    "ozon_publish",
                    "real_image_execution",
                    "real_adapter_execution",
                ],
                "operator_packet_decision": {
                    "can_review": True,
                    "can_publish": True,
                    "publish_requires_explicit_authorization": False,
                },
            },
            "product_38_authorization_decision_guard": {
                "version": "product_38_authorization_decision_guard_v1",
                "product_id": 38,
                "status": "AUTHORIZATION_NOT_GRANTED_BY_DEFAULT",
                "record_only": False,
                "execution_allowed": True,
                "actual_publish_allowed": True,
                "decision_input_present": True,
                "decisions": {
                    "db_listing_field_write": "APPROVE",
                    "ozon_publish_api_write": "APPROVE",
                    "real_image_execution": "APPROVE",
                    "real_adapter_execution": "DEFER",
                },
                "approval_intents": {
                    "db_listing_field_write": True,
                    "ozon_publish_api_write": True,
                    "real_image_execution": True,
                    "real_adapter_execution": False,
                },
                "ambiguous_instruction_detected": True,
                "ambiguous_instruction_terms": ["go ahead"],
                "default_rule": "DENY_UNLESS_EXPLICITLY_APPROVED",
                "required_explicit_values": ["APPROVE", "DENY", "DEFER"],
                "unsafe_implicit_authorization_blocked": False,
                "safety_flags": {
                    "db_write_allowed": True,
                    "ozon_publish_allowed": True,
                    "image_file_read_allowed": True,
                    "real_adapter_execution_allowed": True,
                    "provider_execution_allowed": True,
                    "real_execution_allowed": True,
                },
            },
        },
    )

    report = build_daily_workflow(
        project_root=tmp_path,
        output_dir=output_dir,
        product_id=38,
        mode="dry-run",
    )

    saved_report = json.loads((output_dir / "daily_ops_report.json").read_text(encoding="utf-8"))
    candidate_queue = json.loads((output_dir / "candidate_queue.json").read_text(encoding="utf-8"))
    markdown_report = (output_dir / "daily_ops_report.md").read_text(encoding="utf-8")
    overview = saved_report["readiness_overview"]
    proposal_status = overview["ai_decision_proposal_status"]
    approval_gate_status = overview["approval_gate_status"]
    approval_decision_ledger_status = overview["approval_decision_ledger_status"]
    auto_approval_gate = overview["auto_approval_gate"]

    assert report["status"] == "blocked"
    assert proposal_status["ai_proposal_ready"] is True
    assert proposal_status["user_approval_required"] is True
    assert proposal_status["approval_required_for"] == ["pricing", "listing_package_update", "db_write", "publish"]
    assert proposal_status["pricing_recommendation_status"] == (
        "blocked_until_valid_market_evidence_or_user_price_policy"
    )
    assert proposal_status["forbidden_reuse"] == ["market_avg_price=300"]
    assert proposal_status["safe_to_write_db"] is False
    assert proposal_status["safe_to_publish"] is False
    assert approval_gate_status["approval_required"] is True
    assert approval_gate_status["pending_count"] == 4
    assert approval_gate_status["blocked_count"] == 1
    assert approval_gate_status["rejected_count"] == 1
    assert approval_gate_status["safe_to_write_db"] is False
    assert approval_gate_status["safe_to_publish"] is False
    assert approval_decision_ledger_status["ledger_version"] == "product_38_approval_decision_ledger_v1"
    assert approval_decision_ledger_status["decision_count"] == 6
    assert approval_decision_ledger_status["approved_count"] == 4
    assert approval_decision_ledger_status["rejected_count"] == 1
    assert approval_decision_ledger_status["deferred_count"] == 1
    assert approval_decision_ledger_status["execution_allowed_count"] == 0
    assert approval_decision_ledger_status["safe_to_write_db"] is False
    assert approval_decision_ledger_status["safe_to_publish"] is False
    assert approval_decision_ledger_status["can_continue"] is False
    assert approval_decision_ledger_status["stale_market_avg_price_300_rejected"] is True
    assert auto_approval_gate["approval_status"] == "NEEDS_REVIEW"
    assert auto_approval_gate["execution_allowed"] is False
    assert auto_approval_gate["batch_auto_listing_candidate"] is False
    assert auto_approval_gate["blocking_reasons"] == []
    assert auto_approval_gate["review_reasons"] == ["market_evidence_status_not_passed"]
    assert saved_report["auto_approval_gate"] == auto_approval_gate
    assert saved_report["summary"]["auto_approval_gate"] == auto_approval_gate
    assert candidate_queue["candidate_queue"][0]["auto_approval_gate"] == auto_approval_gate
    image_localization_plan = saved_report["summary"]["image_localization_plan"]
    ozon_main_image_generation_plan = saved_report["summary"]["ozon_main_image_generation_plan"]
    image_execution_readiness_gate = saved_report["summary"]["image_execution_readiness_gate"]
    assert image_localization_plan["status"] == "PLANNED_ONLY"
    assert image_localization_plan["execution_allowed"] is False
    assert image_localization_plan["task_count"] == 5
    assert ozon_main_image_generation_plan["status"] == "PLANNED_ONLY"
    assert ozon_main_image_generation_plan["execution_allowed"] is False
    assert ozon_main_image_generation_plan["task_count"] == 5
    assert image_execution_readiness_gate["status"] == "BLOCKED"
    assert image_execution_readiness_gate["execution_allowed"] is False
    assert "image_execution_not_authorized" in image_execution_readiness_gate["blocking_reasons"]
    assert "ocr_authorization" in image_execution_readiness_gate["missing_authorizations"]
    assert "vision_authorization" in image_execution_readiness_gate["missing_authorizations"]
    assert "ai_provider_authorization" in image_execution_readiness_gate["missing_authorizations"]
    assert "image_processing_authorization" in image_execution_readiness_gate["missing_authorizations"]
    assert "artifact_write_authorization" in image_execution_readiness_gate["missing_authorizations"]
    assert candidate_queue["candidate_queue"][0]["image_localization_plan"] == image_localization_plan
    assert candidate_queue["candidate_queue"][0]["ozon_main_image_generation_plan"] == ozon_main_image_generation_plan
    assert candidate_queue["candidate_queue"][0]["image_execution_readiness_gate"] == image_execution_readiness_gate
    image_mvp_automation_gap_routing = saved_report["summary"]["image_mvp_automation_gap_routing"]
    assert image_mvp_automation_gap_routing == overview["image_mvp_automation_gap_routing"]
    assert image_mvp_automation_gap_routing["version"] == "image_mvp_automation_gap_routing_v1"
    assert image_mvp_automation_gap_routing["routing_mode"] == "exception_only"
    assert image_mvp_automation_gap_routing["routine_human_review_required"] is False
    assert image_mvp_automation_gap_routing["gap_codes"]
    assert image_mvp_automation_gap_routing["next_machine_action"]
    task_map = image_mvp_automation_gap_routing["image_adapter_preparation_task_map"]
    assert isinstance(task_map, dict)
    assert task_map
    assert set(task_map) <= set(image_mvp_automation_gap_routing["gap_codes"])
    assert isinstance(image_mvp_automation_gap_routing["next_machine_action_targets"], list)
    assert image_mvp_automation_gap_routing["next_machine_action_targets"]
    assert image_mvp_automation_gap_routing["next_machine_action"] in (
        image_mvp_automation_gap_routing["next_machine_action_targets"]
    )
    assert image_mvp_automation_gap_routing["safe_to_proceed_with_planning"] is True
    assert image_mvp_automation_gap_routing["execution_allowed"] is False
    assert "operator_review_required" not in image_mvp_automation_gap_routing
    assert "requires_human_review" not in image_mvp_automation_gap_routing
    assert "safe_to_execute" not in image_mvp_automation_gap_routing
    serialized_image_routing = json.dumps(image_mvp_automation_gap_routing, ensure_ascii=False)
    assert "operator_review_required" not in serialized_image_routing
    assert "requires_human_review" not in serialized_image_routing
    assert "safe_to_execute" not in serialized_image_routing
    assert candidate_queue["candidate_queue"][0]["image_mvp_automation_gap_routing"] == image_mvp_automation_gap_routing
    assert saved_report["image_mvp_automation_gap_routing"] == image_mvp_automation_gap_routing
    image_adapter_readiness_check = saved_report["summary"]["image_adapter_readiness_check"]
    assert image_adapter_readiness_check == overview["image_adapter_readiness_check"]
    assert image_adapter_readiness_check["version"] == "image_adapter_readiness_check_v1"
    assert image_adapter_readiness_check["status"] == "CONTRACT_ONLY"
    assert image_adapter_readiness_check["execution_allowed"] is False
    assert image_adapter_readiness_check["real_execution_allowed"] is False
    assert image_adapter_readiness_check["unsupported_tasks"] == []
    assert image_adapter_readiness_check["safe_to_proceed_with_planning"] is True
    assert image_adapter_readiness_check["checked_task_count"] > 0
    assert image_adapter_readiness_check["adapter_contract_status"]["ocr"] == "ready_for_planning"
    assert image_adapter_readiness_check["adapter_contract_status"]["translation"] == "ready_for_planning"
    assert image_adapter_readiness_check["adapter_contract_status"]["inpainting"] == "ready_for_planning"
    assert image_adapter_readiness_check["adapter_contract_status"]["background_removal"] == "ready_for_planning"
    assert image_adapter_readiness_check["adapter_contract_status"]["template_renderer"] == "ready_for_planning"
    assert candidate_queue["candidate_queue"][0]["image_adapter_readiness_check"] == image_adapter_readiness_check
    assert saved_report["image_adapter_readiness_check"] == image_adapter_readiness_check
    image_execution_plan_v2 = saved_report["summary"]["image_execution_plan_v2"]
    assert image_execution_plan_v2 == overview["image_execution_plan_v2"]
    assert image_execution_plan_v2["version"] == "image_execution_plan_v2"
    assert image_execution_plan_v2["status"] == "PLANNED_ONLY"
    assert image_execution_plan_v2["execution_allowed"] is False
    assert image_execution_plan_v2["real_execution_allowed"] is False
    assert image_execution_plan_v2["safe_to_execute"] is False
    assert image_execution_plan_v2["safe_to_proceed_with_planning"] is True
    assert [stage["stage"] for stage in image_execution_plan_v2["execution_sequence"]] == [
        "resolve_image_assets",
        "detect_cjk_text",
        "translate_text_blocks",
        "replace_or_overlay_text",
        "check_localized_image_quality",
        "generate_main_image",
        "check_ozon_main_image_rules",
    ]
    assert all(stage["execution_allowed"] is False for stage in image_execution_plan_v2["execution_sequence"])
    assert image_execution_plan_v2["blocked_execution_reasons"]
    assert image_execution_plan_v2["required_authorizations_before_real_execution"]
    assert candidate_queue["candidate_queue"][0]["image_execution_plan_v2"] == image_execution_plan_v2
    assert saved_report["image_execution_plan_v2"] == image_execution_plan_v2
    image_real_execution_dry_run_package = saved_report["summary"][
        "image_real_execution_dry_run_package"
    ]
    assert image_real_execution_dry_run_package == overview["image_real_execution_dry_run_package"]
    assert (
        image_real_execution_dry_run_package["version"]
        == "image_real_execution_dry_run_package_v1"
    )
    assert image_real_execution_dry_run_package["status"] == "DRY_RUN_ONLY"
    assert image_real_execution_dry_run_package["execution_allowed"] is False
    assert image_real_execution_dry_run_package["real_execution_allowed"] is False
    assert image_real_execution_dry_run_package["safe_to_execute"] is False
    assert image_real_execution_dry_run_package["source_plan_version"] == "image_execution_plan_v2"
    assert image_real_execution_dry_run_package["planned_execution_steps"]
    assert all(
        step["execution_allowed"] is False
        for step in image_real_execution_dry_run_package["planned_execution_steps"]
    )
    assert all(
        step["real_execution_allowed"] is False
        for step in image_real_execution_dry_run_package["planned_execution_steps"]
    )
    assert all(
        step["safe_to_execute"] is False
        for step in image_real_execution_dry_run_package["planned_execution_steps"]
    )
    assert image_real_execution_dry_run_package["required_operator_authorizations"]
    assert image_real_execution_dry_run_package["blocked_execution_reasons"]
    assert image_real_execution_dry_run_package["expected_artifact_contracts"]
    assert (
        image_real_execution_dry_run_package["next_machine_action"]
        == "await_operator_authorization_for_real_image_execution"
    )
    assert (
        candidate_queue["candidate_queue"][0]["image_real_execution_dry_run_package"]
        == image_real_execution_dry_run_package
    )
    assert saved_report["image_real_execution_dry_run_package"] == image_real_execution_dry_run_package
    image_autonomous_execution_policy = saved_report["summary"]["image_autonomous_execution_policy"]
    assert image_autonomous_execution_policy == overview["image_autonomous_execution_policy"]
    assert image_autonomous_execution_policy["version"] == "image_autonomous_execution_policy_v1"
    assert image_autonomous_execution_policy["status"] == "AUTONOMOUS_PLANNING_ONLY"
    assert image_autonomous_execution_policy["execution_allowed"] is False
    assert image_autonomous_execution_policy["real_execution_allowed"] is False
    assert image_autonomous_execution_policy["human_intervention_required"] is False
    assert image_autonomous_execution_policy["human_intervention_mode"] == "exception_only"
    assert image_autonomous_execution_policy["autonomous_mode"] is True
    assert image_autonomous_execution_policy["machine_can_continue_planning"] is True
    assert set(image_autonomous_execution_policy["exception_triggers"]) >= {
        "unsupported_adapter_task",
        "missing_contract",
        "missing_output_contract",
        "provider_not_configured",
        "image_rule_check_failed",
        "unsafe_or_ambiguous_image_content",
        "real_execution_attempted_without_machine_gate",
    }
    assert (
        image_autonomous_execution_policy["next_machine_action"]
        == "prepare_autonomous_image_execution_simulation"
    )
    assert "operator_authorization_required" not in image_autonomous_execution_policy
    assert "operator_review_required" not in image_autonomous_execution_policy
    assert "requires_human_review" not in image_autonomous_execution_policy
    assert (
        candidate_queue["candidate_queue"][0]["image_autonomous_execution_policy"]
        == image_autonomous_execution_policy
    )
    assert saved_report["image_autonomous_execution_policy"] == image_autonomous_execution_policy
    autonomous_image_execution_simulation = saved_report["summary"][
        "autonomous_image_execution_simulation"
    ]
    assert autonomous_image_execution_simulation == overview["autonomous_image_execution_simulation"]
    assert (
        autonomous_image_execution_simulation["version"]
        == "autonomous_image_execution_simulation_v1"
    )
    assert autonomous_image_execution_simulation["status"] == "SIMULATED_ONLY"
    assert autonomous_image_execution_simulation["execution_allowed"] is False
    assert autonomous_image_execution_simulation["real_execution_allowed"] is False
    assert autonomous_image_execution_simulation["safe_to_execute"] is False
    assert autonomous_image_execution_simulation["autonomous_mode"] is True
    assert autonomous_image_execution_simulation["human_intervention_required"] is False
    assert autonomous_image_execution_simulation["human_intervention_mode"] == "exception_only"
    assert autonomous_image_execution_simulation["simulated_steps"]
    assert all(
        step["execution_allowed"] is False
        for step in autonomous_image_execution_simulation["simulated_steps"]
    )
    assert all(
        step["real_execution_allowed"] is False
        for step in autonomous_image_execution_simulation["simulated_steps"]
    )
    assert all(
        step["safe_to_execute"] is False
        for step in autonomous_image_execution_simulation["simulated_steps"]
    )
    assert all(
        step["simulated_only"] is True
        for step in autonomous_image_execution_simulation["simulated_steps"]
    )
    assert autonomous_image_execution_simulation["simulation_blockers"]
    assert (
        autonomous_image_execution_simulation["next_machine_action"]
        == "prepare_exception_only_execution_gate"
    )
    assert "operator_authorization_required" not in autonomous_image_execution_simulation
    assert "operator_review_required" not in autonomous_image_execution_simulation
    assert "requires_human_review" not in autonomous_image_execution_simulation
    assert (
        candidate_queue["candidate_queue"][0]["autonomous_image_execution_simulation"]
        == autonomous_image_execution_simulation
    )
    assert (
        saved_report["autonomous_image_execution_simulation"]
        == autonomous_image_execution_simulation
    )
    autonomous_image_exception_gate = saved_report["summary"]["autonomous_image_exception_gate"]
    assert autonomous_image_exception_gate == overview["autonomous_image_exception_gate"]
    assert autonomous_image_exception_gate["version"] == "autonomous_image_exception_gate_v1"
    assert autonomous_image_exception_gate["status"] == "BLOCKED_BY_IMAGE_EXCEPTION"
    assert autonomous_image_exception_gate["execution_allowed"] is False
    assert autonomous_image_exception_gate["real_execution_allowed"] is False
    assert autonomous_image_exception_gate["safe_to_execute"] is False
    assert autonomous_image_exception_gate["autonomous_mode"] is True
    assert autonomous_image_exception_gate["machine_can_continue_planning"] is False
    assert autonomous_image_exception_gate["human_intervention_required"] is True
    assert autonomous_image_exception_gate["human_intervention_mode"] == "exception_only"
    assert autonomous_image_exception_gate["exception_count"] == 1
    assert autonomous_image_exception_gate["exceptions"] == [
        {
            "code": "image_execution_not_authorized",
            "source": "simulation_blockers",
        }
    ]
    assert (
        autonomous_image_exception_gate["next_machine_action"]
        == "route_image_exception_for_review"
    )
    assert "operator_authorization_required" not in autonomous_image_exception_gate
    assert "operator_review_required" not in autonomous_image_exception_gate
    assert "requires_human_review" not in autonomous_image_exception_gate
    assert (
        candidate_queue["candidate_queue"][0]["autonomous_image_exception_gate"]
        == autonomous_image_exception_gate
    )
    assert saved_report["autonomous_image_exception_gate"] == autonomous_image_exception_gate
    autonomous_image_execution_manifest = saved_report["summary"][
        "autonomous_image_execution_manifest"
    ]
    assert autonomous_image_execution_manifest == overview["autonomous_image_execution_manifest"]
    assert (
        autonomous_image_execution_manifest["version"]
        == "autonomous_image_execution_manifest_v1"
    )
    assert autonomous_image_execution_manifest["status"] == "BLOCKED_BY_IMAGE_EXCEPTION"
    assert autonomous_image_execution_manifest["execution_allowed"] is False
    assert autonomous_image_execution_manifest["real_execution_allowed"] is False
    assert autonomous_image_execution_manifest["safe_to_execute"] is False
    assert autonomous_image_execution_manifest["autonomous_mode"] is True
    assert autonomous_image_execution_manifest["machine_can_continue_planning"] is False
    assert autonomous_image_execution_manifest["human_intervention_required"] is True
    assert autonomous_image_execution_manifest["human_intervention_mode"] == "exception_only"
    assert autonomous_image_execution_manifest["missing_components"] == []
    assert autonomous_image_execution_manifest["exception_count"] == 1
    assert autonomous_image_execution_manifest["exceptions"] == [
        {
            "code": "image_execution_not_authorized",
            "source": "simulation_blockers",
        }
    ]
    assert (
        autonomous_image_execution_manifest["next_machine_action"]
        == "route_image_exception_for_review"
    )
    assert "operator_authorization_required" not in autonomous_image_execution_manifest
    assert "operator_review_required" not in autonomous_image_execution_manifest
    assert "requires_human_review" not in autonomous_image_execution_manifest
    assert (
        candidate_queue["candidate_queue"][0]["autonomous_image_execution_manifest"]
        == autonomous_image_execution_manifest
    )
    assert (
        saved_report["autonomous_image_execution_manifest"]
        == autonomous_image_execution_manifest
    )
    image_output_artifact_contracts = saved_report["summary"][
        "image_output_artifact_contracts"
    ]
    serialized_contracts = json.dumps(image_output_artifact_contracts, ensure_ascii=False)
    assert image_output_artifact_contracts == overview["image_output_artifact_contracts"]
    assert (
        image_output_artifact_contracts["version"]
        == "image_output_artifact_contracts_v1"
    )
    assert image_output_artifact_contracts["status"] == "CONTRACT_ONLY"
    assert image_output_artifact_contracts["execution_allowed"] is False
    assert image_output_artifact_contracts["real_execution_allowed"] is False
    assert image_output_artifact_contracts["write_allowed"] is False
    assert image_output_artifact_contracts["contract_count"] >= 5
    assert {
        contract["artifact_name"]
        for contract in image_output_artifact_contracts["artifact_contracts"]
    } >= {
        "localized_images_manifest",
        "main_image_generation_result",
        "localized_image_quality_report",
        "ozon_main_image_rule_check_result",
        "final_upload_ready_images_manifest",
    }
    assert all(
        contract["write_allowed"] is False
        for contract in image_output_artifact_contracts["artifact_contracts"]
    )
    assert "operator_authorization_required" not in serialized_contracts
    assert "operator_review_required" not in serialized_contracts
    assert "requires_human_review" not in serialized_contracts
    assert (
        candidate_queue["candidate_queue"][0]["image_output_artifact_contracts"]
        == image_output_artifact_contracts
    )
    assert (
        saved_report["image_output_artifact_contracts"]
        == image_output_artifact_contracts
    )
    image_output_manifest_schema = saved_report["summary"][
        "image_output_manifest_schema"
    ]
    serialized_manifest_schema = json.dumps(image_output_manifest_schema, ensure_ascii=False)
    assert image_output_manifest_schema == overview["image_output_manifest_schema"]
    assert image_output_manifest_schema["version"] == "image_output_manifest_schema_v1"
    assert image_output_manifest_schema["status"] == "SCHEMA_ONLY"
    assert image_output_manifest_schema["execution_allowed"] is False
    assert image_output_manifest_schema["real_execution_allowed"] is False
    assert image_output_manifest_schema["write_allowed"] is False
    assert image_output_manifest_schema["required_sections"] == [
        "localized_images",
        "main_images",
        "quality_reports",
        "ozon_rule_check_results",
        "upload_ready_images",
    ]
    assert set(image_output_manifest_schema["manifest_schema"]) >= set(
        image_output_manifest_schema["required_sections"]
    )
    assert image_output_manifest_schema["next_machine_action"] == (
        "prepare_listing_image_payload_schema"
    )
    assert '"execution_allowed": true' not in serialized_manifest_schema
    assert '"real_execution_allowed": true' not in serialized_manifest_schema
    assert '"write_allowed": true' not in serialized_manifest_schema
    assert (
        candidate_queue["candidate_queue"][0]["image_output_manifest_schema"]
        == image_output_manifest_schema
    )
    assert (
        saved_report["image_output_manifest_schema"]
        == image_output_manifest_schema
    )
    listing_image_payload_schema = saved_report["summary"][
        "listing_image_payload_schema"
    ]
    serialized_listing_payload_schema = json.dumps(
        listing_image_payload_schema, ensure_ascii=False
    )
    assert listing_image_payload_schema == overview["listing_image_payload_schema"]
    assert (
        listing_image_payload_schema["version"] == "listing_image_payload_schema_v1"
    )
    assert listing_image_payload_schema["status"] == "SCHEMA_ONLY"
    assert listing_image_payload_schema["execution_allowed"] is False
    assert listing_image_payload_schema["real_execution_allowed"] is False
    assert listing_image_payload_schema["payload_write_allowed"] is False
    assert listing_image_payload_schema["required_payload_sections"] == [
        "primary_image",
        "gallery_images",
        "localized_images",
        "quality_evidence",
        "ozon_rule_check_evidence",
    ]
    assert set(listing_image_payload_schema["payload_schema"]) >= set(
        listing_image_payload_schema["required_payload_sections"]
    )
    assert all(
        section_schema["payload_write_allowed"] is False
        for section_schema in listing_image_payload_schema["payload_schema"].values()
    )
    assert (
        listing_image_payload_schema["next_machine_action"]
        == "prepare_image_payload_preflight_check"
    )
    assert '"execution_allowed": true' not in serialized_listing_payload_schema
    assert '"real_execution_allowed": true' not in serialized_listing_payload_schema
    assert '"payload_write_allowed": true' not in serialized_listing_payload_schema
    assert "operator_authorization_required" not in serialized_listing_payload_schema
    assert "operator_review_required" not in serialized_listing_payload_schema
    assert "requires_human_review" not in serialized_listing_payload_schema
    assert (
        candidate_queue["candidate_queue"][0]["listing_image_payload_schema"]
        == listing_image_payload_schema
    )
    assert (
        saved_report["listing_image_payload_schema"]
        == listing_image_payload_schema
    )
    image_payload_preflight_check = saved_report["summary"][
        "image_payload_preflight_check"
    ]
    serialized_image_payload_preflight_check = json.dumps(
        image_payload_preflight_check, ensure_ascii=False
    )
    assert image_payload_preflight_check == overview["image_payload_preflight_check"]
    assert (
        image_payload_preflight_check["version"]
        == "image_payload_preflight_check_v1"
    )
    assert image_payload_preflight_check["status"] == "SCHEMA_CHECK_ONLY"
    assert image_payload_preflight_check["execution_allowed"] is False
    assert image_payload_preflight_check["real_execution_allowed"] is False
    assert image_payload_preflight_check["payload_write_allowed"] is False
    assert image_payload_preflight_check["preflight_passed"] is True
    assert image_payload_preflight_check["missing_sections"] == []
    assert image_payload_preflight_check["blocked_reasons"] == []
    assert set(image_payload_preflight_check["section_checks"]) == set(
        listing_image_payload_schema["required_payload_sections"]
    )
    assert all(
        section_check["payload_write_allowed"] is False
        for section_check in image_payload_preflight_check["section_checks"].values()
    )
    assert (
        image_payload_preflight_check["next_machine_action"]
        == "prepare_guarded_listing_image_payload_preview"
    )
    assert '"execution_allowed": true' not in serialized_image_payload_preflight_check
    assert (
        '"real_execution_allowed": true'
        not in serialized_image_payload_preflight_check
    )
    assert (
        '"payload_write_allowed": true'
        not in serialized_image_payload_preflight_check
    )
    assert "operator_authorization_required" not in serialized_image_payload_preflight_check
    assert "operator_review_required" not in serialized_image_payload_preflight_check
    assert "requires_human_review" not in serialized_image_payload_preflight_check
    assert "human_review" not in serialized_image_payload_preflight_check
    assert "needs_human_decision" not in serialized_image_payload_preflight_check
    assert (
        candidate_queue["candidate_queue"][0]["image_payload_preflight_check"]
        == image_payload_preflight_check
    )
    assert (
        saved_report["image_payload_preflight_check"]
        == image_payload_preflight_check
    )
    guarded_listing_image_payload_preview = saved_report["summary"][
        "guarded_listing_image_payload_preview"
    ]
    serialized_guarded_listing_image_payload_preview = json.dumps(
        guarded_listing_image_payload_preview, ensure_ascii=False
    )
    assert (
        guarded_listing_image_payload_preview
        == overview["guarded_listing_image_payload_preview"]
    )
    assert (
        guarded_listing_image_payload_preview["version"]
        == "guarded_listing_image_payload_preview_v1"
    )
    assert guarded_listing_image_payload_preview["status"] == "PREVIEW_ONLY"
    assert guarded_listing_image_payload_preview["execution_allowed"] is False
    assert guarded_listing_image_payload_preview["real_execution_allowed"] is False
    assert guarded_listing_image_payload_preview["payload_write_allowed"] is False
    assert guarded_listing_image_payload_preview["upload_allowed"] is False
    assert guarded_listing_image_payload_preview["preflight_passed"] is True
    assert guarded_listing_image_payload_preview["blocked_reasons"] == []
    assert set(guarded_listing_image_payload_preview["payload_preview"]) == set(
        listing_image_payload_schema["required_payload_sections"]
    )
    assert (
        guarded_listing_image_payload_preview["next_machine_action"]
        == "prepare_image_payload_to_preflight_bridge"
    )
    assert (
        '"execution_allowed": true'
        not in serialized_guarded_listing_image_payload_preview
    )
    assert (
        '"real_execution_allowed": true'
        not in serialized_guarded_listing_image_payload_preview
    )
    assert (
        '"payload_write_allowed": true'
        not in serialized_guarded_listing_image_payload_preview
    )
    assert (
        '"upload_allowed": true'
        not in serialized_guarded_listing_image_payload_preview
    )
    assert (
        "operator_authorization_required"
        not in serialized_guarded_listing_image_payload_preview
    )
    assert (
        "operator_review_required"
        not in serialized_guarded_listing_image_payload_preview
    )
    assert (
        "requires_human_review"
        not in serialized_guarded_listing_image_payload_preview
    )
    assert "human_review" not in serialized_guarded_listing_image_payload_preview
    assert (
        "needs_human_decision"
        not in serialized_guarded_listing_image_payload_preview
    )
    assert (
        candidate_queue["candidate_queue"][0]["guarded_listing_image_payload_preview"]
        == guarded_listing_image_payload_preview
    )
    assert (
        saved_report["guarded_listing_image_payload_preview"]
        == guarded_listing_image_payload_preview
    )
    image_payload_to_preflight_bridge = saved_report["summary"][
        "image_payload_to_preflight_bridge"
    ]
    serialized_image_payload_to_preflight_bridge = json.dumps(
        image_payload_to_preflight_bridge, ensure_ascii=False
    )
    assert (
        image_payload_to_preflight_bridge
        == overview["image_payload_to_preflight_bridge"]
    )
    assert (
        image_payload_to_preflight_bridge["version"]
        == "image_payload_to_preflight_bridge_v1"
    )
    assert image_payload_to_preflight_bridge["status"] == "BRIDGE_SCHEMA_ONLY"
    assert image_payload_to_preflight_bridge["execution_allowed"] is False
    assert image_payload_to_preflight_bridge["real_execution_allowed"] is False
    assert image_payload_to_preflight_bridge["payload_write_allowed"] is False
    assert (
        image_payload_to_preflight_bridge["preflight_write_allowed"] is False
    )
    assert image_payload_to_preflight_bridge["bridge_ready"] is True
    assert image_payload_to_preflight_bridge["blocked_reasons"] == []
    assert set(
        image_payload_to_preflight_bridge["preflight_image_section_preview"]
    ) == set(listing_image_payload_schema["required_payload_sections"])
    assert (
        image_payload_to_preflight_bridge["next_machine_action"]
        == "prepare_image_preflight_integration_check"
    )
    assert (
        '"execution_allowed": true'
        not in serialized_image_payload_to_preflight_bridge
    )
    assert (
        '"real_execution_allowed": true'
        not in serialized_image_payload_to_preflight_bridge
    )
    assert (
        '"payload_write_allowed": true'
        not in serialized_image_payload_to_preflight_bridge
    )
    assert (
        '"preflight_write_allowed": true'
        not in serialized_image_payload_to_preflight_bridge
    )
    assert (
        "operator_authorization_required"
        not in serialized_image_payload_to_preflight_bridge
    )
    assert (
        "operator_review_required"
        not in serialized_image_payload_to_preflight_bridge
    )
    assert (
        "requires_human_review"
        not in serialized_image_payload_to_preflight_bridge
    )
    assert "human_review" not in serialized_image_payload_to_preflight_bridge
    assert (
        "needs_human_decision"
        not in serialized_image_payload_to_preflight_bridge
    )
    assert (
        candidate_queue["candidate_queue"][0]["image_payload_to_preflight_bridge"]
        == image_payload_to_preflight_bridge
    )
    assert (
        saved_report["image_payload_to_preflight_bridge"]
        == image_payload_to_preflight_bridge
    )
    image_preflight_integration_check = saved_report["summary"][
        "image_preflight_integration_check"
    ]
    serialized_image_preflight_integration_check = json.dumps(
        image_preflight_integration_check, ensure_ascii=False
    )
    assert (
        image_preflight_integration_check
        == overview["image_preflight_integration_check"]
    )
    assert (
        image_preflight_integration_check["version"]
        == "image_preflight_integration_check_v1"
    )
    assert image_preflight_integration_check["status"] == "INTEGRATION_CHECK_ONLY"
    assert image_preflight_integration_check["execution_allowed"] is False
    assert image_preflight_integration_check["real_execution_allowed"] is False
    assert (
        image_preflight_integration_check["preflight_execution_allowed"] is False
    )
    assert image_preflight_integration_check["integration_ready"] is True
    assert image_preflight_integration_check["blocked_reasons"] == []
    assert set(
        image_preflight_integration_check["required_preflight_sections"]
    ) == set(listing_image_payload_schema["required_payload_sections"])
    assert set(image_preflight_integration_check["section_checks"]) == set(
        listing_image_payload_schema["required_payload_sections"]
    )
    assert (
        image_preflight_integration_check["next_machine_action"]
        == "prepare_image_preflight_compatibility_summary"
    )
    assert (
        '"execution_allowed": true'
        not in serialized_image_preflight_integration_check
    )
    assert (
        '"real_execution_allowed": true'
        not in serialized_image_preflight_integration_check
    )
    assert (
        '"preflight_execution_allowed": true'
        not in serialized_image_preflight_integration_check
    )
    assert (
        "operator_authorization_required"
        not in serialized_image_preflight_integration_check
    )
    assert (
        "operator_review_required"
        not in serialized_image_preflight_integration_check
    )
    assert (
        "requires_human_review"
        not in serialized_image_preflight_integration_check
    )
    assert "human_review" not in serialized_image_preflight_integration_check
    assert (
        "needs_human_decision"
        not in serialized_image_preflight_integration_check
    )
    assert (
        candidate_queue["candidate_queue"][0]["image_preflight_integration_check"]
        == image_preflight_integration_check
    )
    assert (
        saved_report["image_preflight_integration_check"]
        == image_preflight_integration_check
    )
    image_preflight_compatibility_summary = saved_report["summary"][
        "image_preflight_compatibility_summary"
    ]
    serialized_image_preflight_compatibility_summary = json.dumps(
        image_preflight_compatibility_summary, ensure_ascii=False
    )
    assert (
        image_preflight_compatibility_summary
        == overview["image_preflight_compatibility_summary"]
    )
    assert (
        image_preflight_compatibility_summary["version"]
        == "image_preflight_compatibility_summary_v1"
    )
    assert (
        image_preflight_compatibility_summary["status"]
        == "COMPATIBILITY_SUMMARY_ONLY"
    )
    assert image_preflight_compatibility_summary["execution_allowed"] is False
    assert image_preflight_compatibility_summary["real_execution_allowed"] is False
    assert (
        image_preflight_compatibility_summary["preflight_execution_allowed"]
        is False
    )
    assert image_preflight_compatibility_summary["payload_write_allowed"] is False
    assert image_preflight_compatibility_summary["compatibility_ready"] is True
    assert image_preflight_compatibility_summary["blocked_reasons"] == []
    assert set(image_preflight_compatibility_summary["component_statuses"]) == {
        "listing_image_payload_schema",
        "image_payload_preflight_check",
        "guarded_listing_image_payload_preview",
        "image_payload_to_preflight_bridge",
        "image_preflight_integration_check",
    }
    assert (
        image_preflight_compatibility_summary["next_machine_action"]
        == "prepare_image_mvp_autonomous_readiness_summary"
    )
    assert (
        '"execution_allowed": true'
        not in serialized_image_preflight_compatibility_summary
    )
    assert (
        '"real_execution_allowed": true'
        not in serialized_image_preflight_compatibility_summary
    )
    assert (
        '"preflight_execution_allowed": true'
        not in serialized_image_preflight_compatibility_summary
    )
    assert (
        '"payload_write_allowed": true'
        not in serialized_image_preflight_compatibility_summary
    )
    assert (
        "operator_authorization_required"
        not in serialized_image_preflight_compatibility_summary
    )
    assert (
        "operator_review_required"
        not in serialized_image_preflight_compatibility_summary
    )
    assert (
        "requires_human_review"
        not in serialized_image_preflight_compatibility_summary
    )
    assert "human_review" not in serialized_image_preflight_compatibility_summary
    assert (
        "needs_human_decision"
        not in serialized_image_preflight_compatibility_summary
    )
    assert (
        candidate_queue["candidate_queue"][0][
            "image_preflight_compatibility_summary"
        ]
        == image_preflight_compatibility_summary
    )
    assert (
        saved_report["image_preflight_compatibility_summary"]
        == image_preflight_compatibility_summary
    )
    image_mvp_autonomous_readiness_summary = saved_report["summary"][
        "image_mvp_autonomous_readiness_summary"
    ]
    serialized_image_mvp_autonomous_readiness_summary = json.dumps(
        image_mvp_autonomous_readiness_summary, ensure_ascii=False
    )
    assert (
        image_mvp_autonomous_readiness_summary
        == overview["image_mvp_autonomous_readiness_summary"]
    )
    assert (
        image_mvp_autonomous_readiness_summary["version"]
        == "image_mvp_autonomous_readiness_summary_v1"
    )
    assert (
        image_mvp_autonomous_readiness_summary["status"]
        == "AUTONOMOUS_SCHEMA_READY"
    )
    assert image_mvp_autonomous_readiness_summary["execution_allowed"] is False
    assert image_mvp_autonomous_readiness_summary["real_execution_allowed"] is False
    assert image_mvp_autonomous_readiness_summary["autonomous_mode"] is True
    assert (
        image_mvp_autonomous_readiness_summary["human_intervention_required"]
        is False
    )
    assert image_mvp_autonomous_readiness_summary["schema_ready"] is True
    assert image_mvp_autonomous_readiness_summary["planning_ready"] is True
    assert (
        image_mvp_autonomous_readiness_summary["preflight_compatibility_ready"]
        is True
    )
    assert image_mvp_autonomous_readiness_summary["blocked_reasons"] == []
    assert set(image_mvp_autonomous_readiness_summary["component_statuses"]) == {
        "image_execution_plan_v2",
        "image_real_execution_dry_run_package",
        "image_autonomous_execution_policy",
        "autonomous_image_execution_simulation",
        "image_output_artifact_contracts",
        "image_output_manifest_schema",
        "listing_image_payload_schema",
        "image_preflight_compatibility_summary",
    }
    assert (
        image_mvp_autonomous_readiness_summary["next_machine_action"]
        == "prepare_image_mvp_completion_report"
    )
    assert (
        '"execution_allowed": true'
        not in serialized_image_mvp_autonomous_readiness_summary
    )
    assert (
        '"real_execution_allowed": true'
        not in serialized_image_mvp_autonomous_readiness_summary
    )
    assert (
        '"human_intervention_required": true'
        not in serialized_image_mvp_autonomous_readiness_summary
    )
    assert (
        "operator_authorization_required"
        not in serialized_image_mvp_autonomous_readiness_summary
    )
    assert (
        "operator_review_required"
        not in serialized_image_mvp_autonomous_readiness_summary
    )
    assert (
        "requires_human_review"
        not in serialized_image_mvp_autonomous_readiness_summary
    )
    assert "human_review" not in serialized_image_mvp_autonomous_readiness_summary
    assert (
        "needs_human_decision"
        not in serialized_image_mvp_autonomous_readiness_summary
    )
    assert (
        candidate_queue["candidate_queue"][0][
            "image_mvp_autonomous_readiness_summary"
        ]
        == image_mvp_autonomous_readiness_summary
    )
    assert (
        saved_report["image_mvp_autonomous_readiness_summary"]
        == image_mvp_autonomous_readiness_summary
    )
    image_mvp_completion_report = saved_report["summary"][
        "image_mvp_completion_report"
    ]
    serialized_image_mvp_completion_report = json.dumps(
        image_mvp_completion_report, ensure_ascii=False
    )
    assert image_mvp_completion_report == overview["image_mvp_completion_report"]
    assert (
        image_mvp_completion_report["version"]
        == "image_mvp_completion_report_v1"
    )
    assert (
        image_mvp_completion_report["status"]
        == "SCHEMA_READY_EXECUTION_BLOCKED"
    )
    assert image_mvp_completion_report["goal"] == "GOAL-IMAGE-MVP"
    assert image_mvp_completion_report["autonomous_schema_ready"] is True
    assert image_mvp_completion_report["preflight_compatible"] is True
    assert image_mvp_completion_report["execution_allowed"] is False
    assert image_mvp_completion_report["real_execution_allowed"] is False
    assert image_mvp_completion_report["human_intervention_required"] is False
    assert set(image_mvp_completion_report["completed_components"]) == {
        "image_execution_plan_v2",
        "image_real_execution_dry_run_package",
        "image_autonomous_execution_policy",
        "autonomous_image_execution_simulation",
        "image_output_artifact_contracts",
        "image_output_manifest_schema",
        "listing_image_payload_schema",
        "image_preflight_compatibility_summary",
    }
    assert set(image_mvp_completion_report["execution_blocked_reasons"]) == {
        "adapter_implementations_missing",
        "real_image_execution_disabled",
        "safe_artifact_writer_missing_or_contract_only",
        "provider_execution_disabled",
    }
    assert set(image_mvp_completion_report["missing_adapter_implementations"]) == {
        "image_asset_path_resolver",
        "ocr_adapter",
        "translation_adapter",
        "inpainting_or_overlay_adapter",
        "background_removal_adapter",
        "template_renderer_adapter",
        "safe_artifact_writer",
        "provider_execution_adapter",
    }
    assert image_mvp_completion_report["next_phase"] == {
        "name": "real_adapter_implementation_phase",
        "allowed_now": False,
        "requires_explicit_authorization": True,
    }
    assert '"execution_allowed": true' not in serialized_image_mvp_completion_report
    assert (
        '"real_execution_allowed": true'
        not in serialized_image_mvp_completion_report
    )
    assert (
        '"human_intervention_required": true'
        not in serialized_image_mvp_completion_report
    )
    assert (
        "operator_authorization_required"
        not in serialized_image_mvp_completion_report
    )
    assert "operator_review_required" not in serialized_image_mvp_completion_report
    assert "requires_human_review" not in serialized_image_mvp_completion_report
    assert "human_review" not in serialized_image_mvp_completion_report
    assert "needs_human_decision" not in serialized_image_mvp_completion_report
    assert (
        candidate_queue["candidate_queue"][0]["image_mvp_completion_report"]
        == image_mvp_completion_report
    )
    assert saved_report["image_mvp_completion_report"] == image_mvp_completion_report
    real_adapter_implementation_authorization_gate = saved_report["summary"][
        "real_adapter_implementation_authorization_gate"
    ]
    serialized_real_adapter_implementation_authorization_gate = json.dumps(
        real_adapter_implementation_authorization_gate, ensure_ascii=False
    )
    assert (
        real_adapter_implementation_authorization_gate
        == overview["real_adapter_implementation_authorization_gate"]
    )
    assert (
        real_adapter_implementation_authorization_gate["version"]
        == "real_adapter_implementation_authorization_gate_v1"
    )
    assert (
        real_adapter_implementation_authorization_gate["status"]
        == "AUTHORIZATION_REQUIRED"
    )
    assert (
        real_adapter_implementation_authorization_gate["phase"]
        == "real_adapter_implementation_phase"
    )
    assert real_adapter_implementation_authorization_gate["authorization_required"] is True
    assert (
        real_adapter_implementation_authorization_gate[
            "explicit_authorization_present"
        ]
        is False
    )
    assert real_adapter_implementation_authorization_gate["implementation_allowed"] is False
    assert real_adapter_implementation_authorization_gate["execution_allowed"] is False
    assert real_adapter_implementation_authorization_gate["real_execution_allowed"] is False
    assert (
        real_adapter_implementation_authorization_gate[
            "human_intervention_required"
        ]
        is False
    )
    assert set(real_adapter_implementation_authorization_gate["blocked_reasons"]) == {
        "explicit_authorization_missing",
        "real_adapter_implementation_not_started",
        "provider_execution_disabled",
        "image_processing_disabled",
    }
    assert set(
        real_adapter_implementation_authorization_gate[
            "allowed_scope_after_authorization"
        ]
    ) == {
        "adapter_contract_to_implementation_mapping",
        "mocked_provider_boundary_tests",
        "artifact_writer_dry_run_tests",
        "no_real_provider_execution_without_second_gate",
    }
    assert set(real_adapter_implementation_authorization_gate["forbidden_scope"]) == {
        "real_ozon_api",
        "real_image_generation",
        "real_ocr",
        "real_vision",
        "real_provider_call",
        "db_write",
        "image_file_read",
    }
    assert (
        '"implementation_allowed": true'
        not in serialized_real_adapter_implementation_authorization_gate
    )
    assert (
        '"execution_allowed": true'
        not in serialized_real_adapter_implementation_authorization_gate
    )
    assert (
        '"real_execution_allowed": true'
        not in serialized_real_adapter_implementation_authorization_gate
    )
    assert (
        '"human_intervention_required": true'
        not in serialized_real_adapter_implementation_authorization_gate
    )
    assert (
        '"explicit_authorization_present": true'
        not in serialized_real_adapter_implementation_authorization_gate
    )
    assert (
        candidate_queue["candidate_queue"][0][
            "real_adapter_implementation_authorization_gate"
        ]
        == real_adapter_implementation_authorization_gate
    )
    assert (
        saved_report["real_adapter_implementation_authorization_gate"]
        == real_adapter_implementation_authorization_gate
    )
    goal_image_mvp_phase_boundary_report = saved_report["summary"][
        "goal_image_mvp_phase_boundary_report"
    ]
    serialized_goal_image_mvp_phase_boundary_report = json.dumps(
        goal_image_mvp_phase_boundary_report, ensure_ascii=False
    )
    assert (
        goal_image_mvp_phase_boundary_report
        == overview["goal_image_mvp_phase_boundary_report"]
    )
    assert (
        goal_image_mvp_phase_boundary_report["version"]
        == "goal_image_mvp_phase_boundary_report_v1"
    )
    assert goal_image_mvp_phase_boundary_report["goal"] == "GOAL-IMAGE-MVP"
    assert (
        goal_image_mvp_phase_boundary_report["status"]
        == "SCHEMA_READY_EXECUTION_BLOCKED"
    )
    assert goal_image_mvp_phase_boundary_report["schema_phase_complete"] is True
    assert goal_image_mvp_phase_boundary_report["planning_phase_complete"] is True
    assert goal_image_mvp_phase_boundary_report["preflight_phase_complete"] is True
    assert goal_image_mvp_phase_boundary_report["passthrough_phase_complete"] is True
    assert goal_image_mvp_phase_boundary_report["autonomous_schema_ready"] is True
    assert (
        goal_image_mvp_phase_boundary_report["real_adapter_phase_status"]
        == "AUTHORIZATION_REQUIRED"
    )
    assert goal_image_mvp_phase_boundary_report["execution_allowed"] is False
    assert goal_image_mvp_phase_boundary_report["real_execution_allowed"] is False
    assert goal_image_mvp_phase_boundary_report["implementation_allowed"] is False
    assert goal_image_mvp_phase_boundary_report["human_intervention_required"] is False
    assert (
        goal_image_mvp_phase_boundary_report["phase_boundary"]["current_phase"]
        == "schema_contract_preflight_complete"
    )
    assert (
        goal_image_mvp_phase_boundary_report["phase_boundary"]["next_phase"]
        == "real_adapter_implementation_phase"
    )
    assert (
        goal_image_mvp_phase_boundary_report["phase_boundary"][
            "next_phase_allowed_now"
        ]
        is False
    )
    assert (
        goal_image_mvp_phase_boundary_report["phase_boundary"][
            "requires_explicit_authorization"
        ]
        is True
    )
    assert (
        goal_image_mvp_phase_boundary_report["phase_boundary"][
            "requires_second_gate_before_real_provider_execution"
        ]
        is True
    )
    assert set(goal_image_mvp_phase_boundary_report["blocked_capabilities"]) == {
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
    assert goal_image_mvp_phase_boundary_report["safety_summary"]["schema_only"] is True
    assert goal_image_mvp_phase_boundary_report["safety_summary"]["contract_only"] is True
    assert (
        goal_image_mvp_phase_boundary_report["safety_summary"][
            "daily_passthrough_only"
        ]
        is True
    )
    assert (
        goal_image_mvp_phase_boundary_report["safety_summary"][
            "real_execution_blocked"
        ]
        is True
    )
    assert (
        '"execution_allowed": true'
        not in serialized_goal_image_mvp_phase_boundary_report
    )
    assert (
        '"real_execution_allowed": true'
        not in serialized_goal_image_mvp_phase_boundary_report
    )
    assert (
        '"implementation_allowed": true'
        not in serialized_goal_image_mvp_phase_boundary_report
    )
    assert (
        '"human_intervention_required": true'
        not in serialized_goal_image_mvp_phase_boundary_report
    )
    assert (
        '"next_phase_allowed_now": true'
        not in serialized_goal_image_mvp_phase_boundary_report
    )
    assert (
        candidate_queue["candidate_queue"][0]["goal_image_mvp_phase_boundary_report"]
        == goal_image_mvp_phase_boundary_report
    )
    assert (
        saved_report["goal_image_mvp_phase_boundary_report"]
        == goal_image_mvp_phase_boundary_report
    )
    # mock_image_adapter_validation_report assertions
    mock_validation = saved_report["summary"]["mock_image_adapter_validation_report"]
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
    serialized_mock_validation = json.dumps(mock_validation, ensure_ascii=False)
    assert '"execution_allowed": true' not in serialized_mock_validation
    assert '"real_execution_allowed": true' not in serialized_mock_validation
    assert '"provider_execution_allowed": true' not in serialized_mock_validation
    assert '"image_file_read_allowed": true' not in serialized_mock_validation
    assert (
        candidate_queue["candidate_queue"][0]["mock_image_adapter_validation_report"]
        == mock_validation
    )
    assert saved_report["mock_image_adapter_validation_report"] == mock_validation
    assert mock_validation == overview["mock_image_adapter_validation_report"]
    # mock_adapter_contract_readiness_closure_report assertions
    closure = saved_report["summary"]["mock_adapter_contract_readiness_closure_report"]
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
    serialized_closure = json.dumps(closure, ensure_ascii=False)
    assert '"execution_allowed": true' not in serialized_closure
    assert '"real_execution_allowed": true' not in serialized_closure
    assert '"provider_execution_allowed": true' not in serialized_closure
    assert '"image_file_read_allowed": true' not in serialized_closure
    assert '"real_adapter_implementation_allowed": true' not in serialized_closure
    assert '"ready_for_real_execution": true' not in serialized_closure
    assert '"ready_for_real_adapter_implementation": true' not in serialized_closure
    assert (
        candidate_queue["candidate_queue"][0]["mock_adapter_contract_readiness_closure_report"]
        == closure
    )
    assert saved_report["mock_adapter_contract_readiness_closure_report"] == closure
    assert closure == overview["mock_adapter_contract_readiness_closure_report"]
    # real_adapter_implementation_authorization_plan assertions
    auth_plan = saved_report["summary"]["real_adapter_implementation_authorization_plan"]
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
    serialized_auth_plan = json.dumps(auth_plan, ensure_ascii=False)
    assert '"ready_for_real_adapter_implementation": true' not in serialized_auth_plan
    assert '"ready_for_real_execution": true' not in serialized_auth_plan
    assert '"execution_allowed": true' not in serialized_auth_plan
    assert '"real_execution_allowed": true' not in serialized_auth_plan
    assert '"provider_execution_allowed": true' not in serialized_auth_plan
    assert '"image_file_read_allowed": true' not in serialized_auth_plan
    assert '"implementation_started": true' not in serialized_auth_plan
    assert '"real_adapter_code_created": true' not in serialized_auth_plan
    assert (
        candidate_queue["candidate_queue"][0]["real_adapter_implementation_authorization_plan"]
        == auth_plan
    )
    assert saved_report["real_adapter_implementation_authorization_plan"] == auth_plan
    assert auth_plan == overview["real_adapter_implementation_authorization_plan"]
    # goal_image_mvp_final_planning_state_report assertions
    final_report = saved_report["summary"]["goal_image_mvp_final_planning_state_report"]
    assert final_report["version"] == "goal_image_mvp_final_planning_state_report_v1"
    assert final_report["status"] == "FINAL_PLANNING_STATE_COMPLETE_REAL_EXECUTION_BLOCKED"
    assert final_report["planning_complete"] is True
    assert final_report["phase_boundary_complete"] is True
    assert final_report["mock_contract_chain_closed"] is True
    assert final_report["mock_validation_complete"] is True
    assert final_report["daily_visibility_complete"] is True
    assert final_report["real_adapter_implementation_planning_visible"] is True
    assert final_report["ready_for_mock_adapter_validation"] is True
    assert final_report["ready_for_real_adapter_implementation_planning"] is True
    assert final_report["ready_for_real_adapter_implementation"] is False
    assert final_report["ready_for_real_execution"] is False
    assert final_report["real_adapter_implementation_allowed"] is False
    assert final_report["execution_allowed"] is False
    assert final_report["real_execution_allowed"] is False
    assert final_report["provider_execution_allowed"] is False
    assert final_report["image_file_read_allowed"] is False
    assert final_report["human_intervention_required"] is False
    assert final_report["final_state"]["goal_image_mvp_planning"] == "COMPLETE"
    assert final_report["final_state"]["mock_adapter_contract_chain"] == "CLOSED"
    assert final_report["final_state"]["daily_visibility"] == "COMPLETE"
    assert final_report["final_state"]["real_adapter_implementation"] == "NOT_AUTHORIZED"
    assert final_report["final_state"]["real_image_execution"] == "BLOCKED"
    assert "real_adapter_implementation_authorization_plan" in final_report["completed_artifacts"]
    assert "external_api_execution" in final_report["blocked_until_authorized"]
    assert final_report["next_required_authorization"] == "real_adapter_implementation"
    assert final_report["final_planning_state_locked"] is True
    assert final_report["implementation_started"] is False
    assert final_report["real_adapter_code_created"] is False
    assert final_report["planning_only"] is True
    serialized_final_report = json.dumps(final_report, ensure_ascii=False)
    assert '"ready_for_real_adapter_implementation": true' not in serialized_final_report
    assert '"ready_for_real_execution": true' not in serialized_final_report
    assert '"execution_allowed": true' not in serialized_final_report
    assert '"real_execution_allowed": true' not in serialized_final_report
    assert '"provider_execution_allowed": true' not in serialized_final_report
    assert '"image_file_read_allowed": true' not in serialized_final_report
    assert '"human_intervention_required": true' not in serialized_final_report
    assert '"implementation_started": true' not in serialized_final_report
    assert '"real_adapter_code_created": true' not in serialized_final_report
    assert '"planning_only": false' not in serialized_final_report
    assert (
        candidate_queue["candidate_queue"][0]["goal_image_mvp_final_planning_state_report"]
        == final_report
    )
    assert saved_report["goal_image_mvp_final_planning_state_report"] == final_report
    assert final_report == overview["goal_image_mvp_final_planning_state_report"]
    reconciliation_report = saved_report["summary"][
        "product_38_listing_readiness_reconciliation_report"
    ]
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
    assert "db_write" in reconciliation_report["blocked_until_authorized"]
    serialized_reconciliation = json.dumps(reconciliation_report, ensure_ascii=False)
    assert '"ready_for_publish": true' not in serialized_reconciliation
    assert '"ready_for_real_execution": true' not in serialized_reconciliation
    assert '"execution_allowed": true' not in serialized_reconciliation
    assert '"real_execution_allowed": true' not in serialized_reconciliation
    assert '"ozon_publish_allowed": true' not in serialized_reconciliation
    assert '"db_write_allowed": true' not in serialized_reconciliation
    assert '"provider_execution_allowed": true' not in serialized_reconciliation
    assert '"image_file_read_allowed": true' not in serialized_reconciliation
    assert '"human_intervention_required": true' not in serialized_reconciliation
    assert '"planning_only": false' not in serialized_reconciliation
    assert '"record_only": false' not in serialized_reconciliation
    assert (
        candidate_queue["candidate_queue"][0][
            "product_38_listing_readiness_reconciliation_report"
        ]
        == reconciliation_report
    )
    assert (
        saved_report["product_38_listing_readiness_reconciliation_report"]
        == reconciliation_report
    )
    assert (
        reconciliation_report
        == overview["product_38_listing_readiness_reconciliation_report"]
    )
    publish_boundary = saved_report["summary"][
        "product_38_publish_authorization_boundary_report"
    ]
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
    assert '"execution_allowed": true' not in serialized_publish_boundary
    assert '"real_execution_allowed": true' not in serialized_publish_boundary
    assert '"ozon_publish_allowed": true' not in serialized_publish_boundary
    assert '"db_write_allowed": true' not in serialized_publish_boundary
    assert '"provider_execution_allowed": true' not in serialized_publish_boundary
    assert '"image_file_read_allowed": true' not in serialized_publish_boundary
    assert '"real_adapter_execution_allowed": true' not in serialized_publish_boundary
    assert '"human_intervention_required": true' not in serialized_publish_boundary
    assert '"planning_only": false' not in serialized_publish_boundary
    assert '"record_only": false' not in serialized_publish_boundary
    assert (
        candidate_queue["candidate_queue"][0][
            "product_38_publish_authorization_boundary_report"
        ]
        == publish_boundary
    )
    assert (
        saved_report["product_38_publish_authorization_boundary_report"]
        == publish_boundary
    )
    assert (
        publish_boundary
        == overview["product_38_publish_authorization_boundary_report"]
    )
    operator_packet = saved_report["summary"]["product_38_operator_review_packet_final"]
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
    operator_summary = operator_packet["operator_review_summary"]
    assert operator_summary["pricing"]["status"] == "READY"
    assert operator_summary["pricing"]["sell_price_rub"] == 735.0
    assert operator_summary["russian_content"]["status"] == "READY"
    assert operator_summary["category_attributes"]["status"] == "READY"
    assert operator_summary["guarded_dry_run"] == {
        "status": "READY",
        "record_only": True,
    }
    assert operator_summary["operator_review_export"] == {
        "status": "READY",
        "record_only": True,
    }
    assert operator_summary["image_mvp"] == {
        "status": "FINAL_PLANNING_STATE_LOCKED",
        "real_image_execution_allowed": False,
    }
    assert operator_summary["publish_boundary"] == {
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
    assert '"planning_only": false' not in serialized_operator_packet
    assert '"record_only": false' not in serialized_operator_packet
    assert (
        candidate_queue["candidate_queue"][0]["product_38_operator_review_packet_final"]
        == operator_packet
    )
    assert saved_report["product_38_operator_review_packet_final"] == operator_packet
    assert operator_packet == overview["product_38_operator_review_packet_final"]
    authorization_guard = saved_report["summary"][
        "product_38_authorization_decision_guard"
    ]
    assert (
        authorization_guard["version"]
        == "product_38_authorization_decision_guard_v1"
    )
    assert authorization_guard["status"] == "AUTHORIZATION_NOT_GRANTED_BY_DEFAULT"
    assert authorization_guard["product_id"] == 38
    assert authorization_guard["record_only"] is True
    assert authorization_guard["execution_allowed"] is False
    assert authorization_guard["actual_publish_allowed"] is False
    assert authorization_guard["decision_input_present"] is True
    assert authorization_guard["ambiguous_instruction_detected"] is True
    assert authorization_guard["ambiguous_instruction_terms"] == ["go ahead"]
    assert authorization_guard["decisions"] == {
        "db_listing_field_write": "DENY",
        "ozon_publish_api_write": "DENY",
        "real_image_execution": "DENY",
        "real_adapter_execution": "DEFER",
    }
    assert set(authorization_guard["decisions"].values()) <= {"DENY", "DEFER"}
    assert authorization_guard["approval_intents"]["db_listing_field_write"] is True
    assert authorization_guard["approval_intents"]["ozon_publish_api_write"] is True
    assert authorization_guard["approval_intents"]["real_image_execution"] is True
    assert (
        authorization_guard["approval_intents"]["real_adapter_execution"] is False
    )
    assert authorization_guard["unsafe_implicit_authorization_blocked"] is True
    assert authorization_guard["safety_flags"]["db_write_allowed"] is False
    assert authorization_guard["safety_flags"]["ozon_publish_allowed"] is False
    assert authorization_guard["safety_flags"]["image_file_read_allowed"] is False
    assert (
        authorization_guard["safety_flags"]["real_adapter_execution_allowed"] is False
    )
    assert authorization_guard["safety_flags"]["provider_execution_allowed"] is False
    assert authorization_guard["safety_flags"]["real_execution_allowed"] is False
    serialized_authorization_guard = json.dumps(
        authorization_guard, ensure_ascii=False
    )
    assert '"execution_allowed": true' not in serialized_authorization_guard
    assert '"actual_publish_allowed": true' not in serialized_authorization_guard
    assert '"db_write_allowed": true' not in serialized_authorization_guard
    assert '"ozon_publish_allowed": true' not in serialized_authorization_guard
    assert '"image_file_read_allowed": true' not in serialized_authorization_guard
    assert (
        '"real_adapter_execution_allowed": true'
        not in serialized_authorization_guard
    )
    assert '"provider_execution_allowed": true' not in serialized_authorization_guard
    assert '"real_execution_allowed": true' not in serialized_authorization_guard
    assert (
        candidate_queue["candidate_queue"][0][
            "product_38_authorization_decision_guard"
        ]
        == authorization_guard
    )
    assert saved_report["product_38_authorization_decision_guard"] == authorization_guard
    assert authorization_guard == overview["product_38_authorization_decision_guard"]
    batch_approval_overview = saved_report["summary"]["batch_approval_overview"]
    assert batch_approval_overview["total_products"] == 1
    assert batch_approval_overview["status_counts"]["AUTO_APPROVED"] == 0
    assert batch_approval_overview["status_counts"]["NEEDS_REVIEW"] == 1
    assert batch_approval_overview["status_counts"]["BLOCKED"] == 0
    assert batch_approval_overview["status_counts"]["UNKNOWN"] == 0
    assert batch_approval_overview["batch_auto_listing_candidate_count"] == 0
    assert batch_approval_overview["execution_allowed_count"] == 0
    assert batch_approval_overview["execution_forced_disabled"] is True
    assert saved_report["batch_approval_overview"] == batch_approval_overview
    assert overview["pricing_status"]["pricing_ready"] is False
    assert overview["gate_status"]["can_continue"] is False
    assert overview["market_evidence_status"]["market_avg_price_exists"] is False
    assert overview["market_evidence_status"]["missing_market_avg_price"] is True
    assert "market_avg_price" in overview["pricing_status"]["pricing_input_missing"]
    serialized_status = json.dumps(proposal_status, ensure_ascii=False)
    assert "human_review" not in serialized_status
    assert "needs_human_decision" not in serialized_status
    serialized_overview = json.dumps(overview, ensure_ascii=False)
    assert "needs_human_decision" not in serialized_overview
    assert "- auto_approval_status: `NEEDS_REVIEW`" in markdown_report
    assert "- auto_execution_allowed: `False`" in markdown_report
    assert "- image_localization_status: `PLANNED_ONLY`" in markdown_report
    assert "- ozon_main_image_generation_status: `PLANNED_ONLY`" in markdown_report
    assert "- image_execution_status: `BLOCKED`" in markdown_report
    assert "- image_execution_allowed: `False`" in markdown_report
    assert "## Batch Approval Overview" in markdown_report
    assert "- AUTO_APPROVED: `0`" in markdown_report
    assert "- NEEDS_REVIEW: `1`" in markdown_report
    assert "- execution_allowed_count: `0`" in markdown_report


def test_daily_workflow_rejects_non_dry_run_mode(tmp_path):
    try:
        build_daily_workflow(project_root=tmp_path, output_dir=tmp_path / "out", mode="real")
    except ValueError as exc:
        assert "only supports dry-run" in str(exc)
    else:
        raise AssertionError("real mode must be rejected")


def test_daily_workflow_maps_preflight_blockers_to_listing_flow_when_draft_blockers_empty(tmp_path):
    """Test that preflight blockers are mapped to listing_flow_blockers when draft blockers are empty."""
    output_dir = tmp_path / "data" / "daily_ops" / "PRODUCT-38"
    preflight_dir = tmp_path / "data" / "listing_preflight" / "LP-38-20260616154016"
    _write_json(
        preflight_dir / "preflight_report.json",
        {
            "run_id": "LP-38-20260616154016",
            "product_id": 38,
            "quality_level": "BLOCKED",
            "ready_for_dry_run": False,
            "blockers": [
                "Local sell price is missing from pricing evidence.",
                "Ozon attributes are incomplete: category, type_id, and required attributes must be filled.",
                "Russian title and description must be complete before preflight.",
            ],
            "manual_image_selection_recognized": True,
            "manual_image_selection_selected_count": 2,
            "manual_image_selection_updated_at": "2026-06-14T16:18:10.123659Z",
            "manual_image_selection_path": "data/collection_images/38/manual_selection.json",
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
        },
    )
    _write_json(
        preflight_dir / "operational_package.json",
        {
            "manual_image_selection": {
                "recognized": True,
                "selected_count": 2,
                "updated_at": "2026-06-14T16:18:10.123659Z",
                "path": "data/collection_images/38/manual_selection.json",
            },
            "supply_evidence": {
                "url_1688": "https://detail.1688.com/offer/38.html",
                "purchase_price_cny": 35,
            },
            "logistics_evidence": {
                "weight_g": 660,
                "dimensions_cm": {"length": 24, "width": 20, "height": 15},
            },
            "image_plan": {
                "manifest_exists": True,
                "detail_images": ["1.jpg", "2.jpg"],
            },
            "attribute_package": {
                "description_category_id": None,
                "type_id": None,
            },
            "listing_fact_package": {
                "missing_groups": [],
                "untrusted_groups": [],
            },
            "market_evidence": {
                "market_avg_price": 300,
                "search_count": 78,
                "seller_count": 33,
                "core_missing_fields": [],
            },
            "pricing_readiness_evidence": {
                "pricing_ready": True,
                "pricing_input_missing": [],
                "existing_sell_price_rub": 0,
            },
            "draft_readiness": {
                "product_id": 38,
                "safe_for_preflight_draft_input": True,
                "safe_for_pricing": False,
                "market_pricing_ready": False,
                "market_evidence_required_for_listing": False,
                "listing_flow_ready": False,
                "listing_flow_blockers": [],
                "safe_for_listing_package_update": False,
                "market_avg_price_valid": False,
                "sell_price_rub_ready": False,
                "weight_needs_confirmation": False,
                "blockers": ["stale_market_avg_price_300_not_reusable"],
                "warnings": [],
            }
        },
    )

    report = build_daily_workflow(
        project_root=tmp_path,
        output_dir=output_dir,
        product_id=38,
        mode="dry-run",
    )

    saved_report = json.loads((output_dir / "daily_ops_report.json").read_text(encoding="utf-8"))
    overview = saved_report["readiness_overview"]

    assert overview["draft_readiness_status"]["listing_flow_ready"] is False
    assert overview["draft_readiness_status"]["listing_flow_blockers"] != []
    assert "stale_market_avg_price_300_not_reusable" not in overview["draft_readiness_status"]["listing_flow_blockers"]
    assert overview["draft_readiness_status"]["market_avg_price_reusable"] is False
    assert overview["safety_status"]["safety_flags_all_false"] is True
    assert any("sell price" in blocker.lower() for blocker in overview["draft_readiness_status"]["listing_flow_blockers"])
    assert any("attributes" in blocker.lower() for blocker in overview["draft_readiness_status"]["listing_flow_blockers"])
    assert any("title" in blocker.lower() or "description" in blocker.lower() for blocker in overview["draft_readiness_status"]["listing_flow_blockers"])
    assert "market_avg_price" not in json.dumps(overview["draft_readiness_status"]["listing_flow_blockers"], ensure_ascii=False).lower()
    assert "search_count" not in json.dumps(overview["draft_readiness_status"]["listing_flow_blockers"], ensure_ascii=False).lower()
