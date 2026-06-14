import json

from tools.build_lp7_category_type_evidence_readiness_report import build_readiness_report, main


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_lp7_readiness_report_merges_hard_blockers_without_promoting_weak_evidence(tmp_path):
    preflight_dir = tmp_path / "listing_preflight"
    cache_dir = tmp_path / "ozon_metadata"
    run_dir = preflight_dir / "LP-7-TEST"
    output_path = run_dir / "lp7_category_type_evidence_readiness_report_read_only.json"

    _write_json(
        run_dir / "payload.json",
        {
            "offer_id": "PLATFORM-7",
            "name": "игрушка для собак, 14 x 5 x 5 см",
            "description_category_id": 17028968,
            "type_id": 95238,
            "attributes": [{"id": 85, "values": [{"value": "Нет бренда"}]}],
        },
    )
    _write_json(
        run_dir / "guarded_submit_import_status.json",
        {
            "success": True,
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
                    ],
                    "total": 1,
                }
            },
        },
    )
    _write_json(
        run_dir / "guarded_submit_product_list_check.json",
        {
            "success": True,
            "product_list_result": {
                "result": {
                    "items": [
                        {"product_id": 4831438063, "offer_id": "PLATFORM-7", "archived": True}
                    ],
                    "total": 1,
                }
            },
        },
    )
    _write_json(
        run_dir / "pet_category_type_candidates_read_only.json",
        {
            "success": True,
            "read_only": True,
            "candidate_count": 168,
            "safe_candidate_count": 0,
            "recommended_candidate": None,
            "selection_status": "blocked",
            "blocking_reasons": ["no_candidate_passed_strict_product_fact_alignment"],
            "candidate_block_summary": {
                "validation_error_counts": {"category_type_pair_rejected_by_ozon_import": 1}
            },
        },
    )
    _write_json(
        run_dir / "seller_category_tree_path_snapshot_read_only.json",
        {
            "success": True,
            "read_only": True,
            "summary": {
                "visible_path_candidate_count": 13,
                "focus_path_candidate_count": 13,
                "has_positive_description_category_id": False,
                "has_positive_type_id": False,
                "usable_positive_evidence_count": 0,
                "evidence_status": "tree_path_snapshot_only",
            },
            "required_evidence_still_missing": [
                "exact_description_category_id",
                "exact_type_id",
                "official_metadata_or_successful_import_proof",
            ],
        },
    )
    _write_json(
        cache_dir / "positive_category_type_pairs.json",
        {
            "source": "manual",
            "pairs": [
                {
                    "description_category_id": 17028674,
                    "type_id": 95203,
                    "evidence_source": "successful_import",
                    "run_id": "LP-5-SUCCESS",
                }
            ],
        },
    )
    _write_json(
        cache_dir / "rejected_category_type_pairs.json",
        {
            "source": "ozon_import_feedback",
            "pairs": [
                {
                    "description_category_id": 17028968,
                    "type_id": 95238,
                    "error_code": "description_category_has_no_description_type",
                    "offer_id": "PLATFORM-7",
                }
            ],
        },
    )
    _write_json(
        cache_dir / "category_family_approval_workbook_read_only.json",
        {
            "success": True,
            "read_only": True,
            "rows": [
                {
                    "row_id": "FM-004",
                    "family_key": "игрушка_собак",
                    "sample_run_ids": "LP-7-TEST",
                    "required_evidence": (
                        "exact_seller_ui_category_path | exact_description_category_id | "
                        "exact_type_id | positive_import_or_read_only_attribute_metadata"
                    ),
                    "collected_description_category_id": "",
                    "collected_type_id": "",
                    "collected_seller_ui_category_path": "",
                    "evidence_source": "",
                    "checked_at": "",
                }
            ],
        },
    )

    report = build_readiness_report(
        run_id="LP-7-TEST",
        family_key="игрушка_собак",
        preflight_dir=preflight_dir,
        cache_dir=cache_dir,
        output_path=output_path,
    )

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["read_only"] is True
    assert saved["summary"]["readiness_status"] == "blocked"
    assert saved["summary"]["can_promote_mapping"] is False
    assert saved["current_payload"]["offer_id"] == "PLATFORM-7"
    assert saved["current_payload"]["current_pair_status"] == "rejected_by_ozon_import"
    assert saved["current_payload"]["brand_policy"] == "no_brand"
    assert saved["import_feedback"]["error_codes"] == ["description_category_has_no_description_type"]
    assert saved["product_list_feedback"]["archived"] is True
    assert saved["candidate_report"]["safe_candidate_count"] == 0
    assert saved["seller_tree_snapshot"]["evidence_status"] == "tree_path_snapshot_only"
    assert saved["seller_tree_snapshot"]["usable_positive_evidence_count"] == 0
    assert saved["positive_evidence_library"]["matching_current_pair_count"] == 0
    assert saved["positive_evidence_library"]["matching_family_pair_count"] == 0
    assert saved["family_workbook"]["row_id"] == "FM-004"
    assert saved["family_workbook"]["is_complete"] is False
    assert saved["family_workbook"]["fields_to_fill"] == [
        "collected_description_category_id",
        "collected_type_id",
        "collected_seller_ui_category_path",
        "evidence_source",
        "checked_at",
    ]
    assert saved["required_next_evidence"] == [
        "one_import_safe_description_category_id",
        "one_import_safe_type_id",
        "exact_seller_ui_category_path_or_successful_import_proof",
        "read_only_attribute_metadata_probe_for_the_exact_pair",
    ]
    assert saved["next_action"] == "fill_family_workbook_with_one_verified_dog_toy_pair_then_dry_run_converter"
    assert saved["safety_flags"] == {
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "batch_write_performed": False,
        "mapping_write_performed": False,
    }


def test_lp7_readiness_report_cli_writes_default_output(tmp_path):
    preflight_dir = tmp_path / "listing_preflight"
    cache_dir = tmp_path / "ozon_metadata"
    run_dir = preflight_dir / "LP-7-TEST"
    _write_json(run_dir / "payload.json", {"offer_id": "PLATFORM-7", "description_category_id": 1, "type_id": 2})
    _write_json(cache_dir / "positive_category_type_pairs.json", {"pairs": []})
    _write_json(cache_dir / "rejected_category_type_pairs.json", {"pairs": []})
    _write_json(cache_dir / "category_family_approval_workbook_read_only.json", {"rows": []})

    exit_code = main(
        [
            "LP-7-TEST",
            "--family-key",
            "игрушка_собак",
            "--preflight-dir",
            str(preflight_dir),
            "--cache-dir",
            str(cache_dir),
        ]
    )

    saved = json.loads(
        (run_dir / "lp7_category_type_evidence_readiness_report_read_only.json").read_text(encoding="utf-8")
    )
    assert exit_code == 0
    assert saved["run_id"] == "LP-7-TEST"
