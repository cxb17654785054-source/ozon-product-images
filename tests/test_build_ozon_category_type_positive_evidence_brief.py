import json

from tools.build_ozon_category_type_positive_evidence_brief import build_positive_evidence_brief, main


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_positive_evidence_brief_splits_collection_queue_by_product_fact_without_writes(tmp_path):
    preflight_dir = tmp_path / "listing_preflight"
    gap_report_path = preflight_dir / "category_type_resolution_gap_report_read_only.json"
    output_path = preflight_dir / "category_type_positive_evidence_brief_read_only.json"
    input_template_path = tmp_path / "ozon_metadata" / "positive_category_type_pairs_input.json"
    _write_json(
        gap_report_path,
        {
            "success": True,
            "read_only": True,
            "batch_summary": {
                "run_count": 4,
                "processed_count": 2,
                "recommended_count": 0,
                "blocked_count": 2,
                "missing_payload_count": 1,
                "payload_skipped_count": 1,
                "error_count": 0,
            },
            "candidate_block_reason_counts": {
                "missing_positive_import_safety_evidence": 2,
                "category_type_pair_rejected_by_ozon_import": 1,
            },
            "runs": [
                {
                    "run_id": "LP-7-1",
                    "selection_status": "blocked",
                    "next_action": "collect_official_positive_import_safe_category_type_evidence",
                    "evidence_gaps": ["positive_import_safety_evidence"],
                    "manual_category_selection_brief": {
                        "action_required": "manual_seller_category_selection",
                        "product_name": "игрушка для собак",
                        "current_pair": {"description_category_id": 17028968, "type_id": 95238},
                        "required_evidence": [
                            "exact_seller_ui_category_path",
                            "exact_description_category_id",
                            "exact_type_id",
                            "read_only_attribute_metadata_probe",
                        ],
                        "top_blocked_candidates": [
                            {
                                "description_category_id": 17028968,
                                "type_id": 95238,
                                "category_name": "Товар для ухода за животными",
                                "type_name": "Игрушка для животных",
                                "score": 4.0,
                                "block_reasons": [
                                    "category_type_pair_rejected_by_ozon_import",
                                    "missing_positive_import_safety_evidence",
                                ],
                            }
                        ],
                    },
                },
                {
                    "run_id": "LP-7-2",
                    "selection_status": "blocked",
                    "next_action": "collect_official_positive_import_safe_category_type_evidence",
                    "evidence_gaps": ["positive_import_safety_evidence"],
                    "manual_category_selection_brief": {
                        "action_required": "manual_seller_category_selection",
                        "product_name": "игрушка для кошек",
                        "current_pair": {"description_category_id": 17028968, "type_id": 95238},
                        "required_evidence": ["exact_seller_ui_category_path"],
                        "top_blocked_candidates": [
                            {
                                "description_category_id": 17028968,
                                "type_id": 95238,
                                "category_name": "Товар для ухода за животными",
                                "type_name": "Игрушка для животных",
                                "score": 9.0,
                                "block_reasons": ["missing_positive_import_safety_evidence"],
                            }
                        ],
                    },
                },
                {
                    "run_id": "LP-3-1",
                    "selection_status": "payload_skipped_by_preflight",
                    "next_action": "repair_preflight_blockers_before_payload_generation",
                    "preflight_blockers": ["Profit model rejected local cost stack."],
                },
                {
                    "run_id": "LP-MISSING-1",
                    "selection_status": "missing_payload",
                    "next_action": "regenerate_local_preflight_package",
                },
            ],
            "safety_flags": {
                "ozon_write_performed": False,
                "price_write_performed": False,
                "stock_write_performed": False,
                "warehouse_write_performed": False,
                "batch_write_performed": False,
            },
        },
    )

    report = build_positive_evidence_brief(
        preflight_dir=preflight_dir,
        gap_report_path=gap_report_path,
        output_path=output_path,
        input_template_path=input_template_path,
    )

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["read_only"] is True
    assert saved["summary"]["blocked_runs_requiring_positive_evidence"] == 2
    assert saved["summary"]["unique_current_pair_count"] == 1
    assert saved["summary"]["collection_target_count"] == 2
    assert saved["summary"]["skipped_payload_count"] == 1
    assert saved["summary"]["missing_payload_count"] == 1
    assert saved["target_positive_evidence_input_path"] == str(input_template_path)
    assert saved["required_pair_schema"] == {
        "description_category_id": "positive integer",
        "type_id": "positive integer",
        "seller_ui_category_path": "non-empty string list from Seller UI unless evidence_source is successful_import",
        "evidence_source": "non-empty string",
        "checked_at": "ISO datetime",
        "successful_import_fields": "run_id, offer_id, item_status, import_status_path, payload_path",
    }
    assert saved["manual_collection_queue"][0]["related_run_ids"] == ["LP-7-1"]
    assert saved["manual_collection_queue"][0]["current_pair"] == {
        "description_category_id": 17028968,
        "type_id": 95238,
    }
    assert saved["manual_collection_queue"][0]["must_not_record_as_positive_evidence"] is True
    assert saved["manual_collection_queue"][0]["top_blocked_candidates"][0]["type_name"] == "Игрушка для животных"
    assert saved["manual_collection_queue"][1]["related_run_ids"] == ["LP-7-2"]
    assert saved["manual_collection_queue"][1]["product_names"] == ["игрушка для кошек"]
    assert saved["skipped_payload_routing"] == {
        "LP-3": "fix_profit_or_price_or_reject_before_category_type_work",
        "LP-4": "fix_profit_or_price_or_reject_before_category_type_work",
        "LP-5": "fix_keyword_product_mismatch_or_reject_before_category_type_work",
        "LP-6": "reject_high_review_moat_do_not_relax_threshold",
    }
    assert saved["safety_flags"] == {
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "batch_write_performed": False,
    }


def test_positive_evidence_brief_cli_accepts_cache_dir_for_input_template_path(tmp_path):
    preflight_dir = tmp_path / "listing_preflight"
    cache_dir = tmp_path / "ozon_metadata"
    gap_report_path = preflight_dir / "category_type_resolution_gap_report_read_only.json"
    output_path = preflight_dir / "category_type_positive_evidence_brief_read_only.json"
    _write_json(
        gap_report_path,
        {
            "success": True,
            "read_only": True,
            "batch_summary": {},
            "runs": [],
            "safety_flags": {
                "ozon_write_performed": False,
                "price_write_performed": False,
                "stock_write_performed": False,
                "warehouse_write_performed": False,
                "batch_write_performed": False,
            },
        },
    )

    exit_code = main(
        [
            "--preflight-dir",
            str(preflight_dir),
            "--cache-dir",
            str(cache_dir),
            "--output-path",
            str(output_path),
        ]
    )

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert exit_code == 0
    assert saved["target_positive_evidence_input_path"] == str(cache_dir / "positive_category_type_pairs_input.json")
