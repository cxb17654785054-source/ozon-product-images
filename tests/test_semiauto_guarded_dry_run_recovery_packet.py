import json

from tools.build_semiauto_guarded_dry_run_recovery_packet import build_recovery_packet


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_recovery_packet_summarizes_next_safe_step_without_writes(tmp_path):
    gap_report_path = tmp_path / "gap.json"
    readiness_report_path = tmp_path / "readiness.json"
    output_dir = tmp_path / "out"
    _write_json(
        gap_report_path,
        {
            "read_only": True,
            "summary": {
                "closest_candidate_product_id": 7,
                "ready_for_guarded_dry_run_count": 0,
                "global_blockers": ["no_guarded_dry_run_candidate"],
            },
            "candidates": [
                {
                    "product_id": 7,
                    "ready_for_preflight": True,
                    "ready_for_guarded_dry_run": False,
                    "description_category_id": "17028968",
                    "type_id": "95238",
                    "gap_classes": ["rejected_category_type_pair"],
                    "next_action": "collect_safe_category_type_pair_before_guarded_dry_run",
                },
                {
                    "product_id": 8,
                    "ready_for_preflight": True,
                    "ready_for_guarded_dry_run": False,
                    "description_category_id": "17028968",
                    "type_id": "95238",
                    "gap_classes": [
                        "rejected_category_type_pair",
                        "price_fact",
                        "weight_fact",
                        "dimension_facts",
                    ],
                    "next_action": "collect_safe_category_type_pair_then_repair_missing_commercial_or_logistics_facts",
                }
            ],
        },
    )
    _write_json(
        readiness_report_path,
        {
            "run_id": "LP-7-20260603121221",
            "family_key": "игрушка_собак",
            "summary": {
                "readiness_status": "blocked",
                "can_promote_mapping": False,
                "blockers": [
                    "current_pair_rejected_by_ozon_import",
                    "family_workbook_row_incomplete",
                ],
            },
            "rejected_pair_evidence": {
                "matching_current_pairs": [
                    {"description_category_id": 17028968, "type_id": 95238}
                ]
            },
            "family_workbook": {
                "row_id": "FM-004",
                "family_key": "игрушка_собак",
                "fields_to_fill": [
                    "collected_description_category_id",
                    "collected_type_id",
                    "collected_seller_ui_category_path",
                    "evidence_source",
                    "checked_at",
                ],
            },
            "required_next_evidence": [
                "one_import_safe_description_category_id",
                "one_import_safe_type_id",
            ],
        },
    )

    packet = build_recovery_packet(
        gap_report_path=gap_report_path,
        readiness_report_path=readiness_report_path,
        output_dir=output_dir,
    )

    saved = json.loads((output_dir / "semiauto_guarded_dry_run_recovery_packet.json").read_text(encoding="utf-8"))
    markdown = (output_dir / "semiauto_guarded_dry_run_recovery_packet.md").read_text(encoding="utf-8")
    assert packet["status"] == "blocked"
    assert saved["read_only"] is True
    assert saved["closest_candidate"]["product_id"] == 7
    assert saved["category_type_recovery"]["family_key"] == "игрушка_собак"
    assert saved["category_type_recovery"]["rejected_pair"] == "17028968/95238"
    assert saved["category_type_recovery"]["family_workbook"]["row_id"] == "FM-004"
    assert saved["family_coverage_plan"] == {
        "goal": "solve_category_mapping_once_for_the_product_family_not_one_sku",
        "family_key": "игрушка_собак",
        "calibration_product_id": 7,
        "affected_product_ids": [7, 8],
        "category_mapping_blocker_product_ids": [7, 8],
        "product_fact_blockers": {
            "8": ["price_fact", "weight_fact", "dimension_facts"],
        },
        "coverage_after_mapping": {
            "category_mapping_fixed_for_product_ids": [7, 8],
            "still_needs_product_fact_repair_product_ids": [8],
        },
    }
    assert saved["required_evidence"] == [
        "one_import_safe_description_category_id",
        "one_import_safe_type_id",
    ]
    assert saved["safety_flags"] == {
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "batch_write_performed": False,
        "seller_backend_browsed": False,
        "api_key_or_cookie_read": False,
        "mapping_write_performed": False,
    }
    assert "unconfirmed_ozon_write" in saved["forbidden_actions"]
    assert "run_workbook_converter_dry_run" in saved["allowed_actions"]
    assert "tests\\test_semiauto_guarded_dry_run_recovery_packet.py" in saved["validation_commands"][0]
    assert "FM-004" in markdown
    assert "17028968/95238" in markdown
    assert "affected_product_ids: 7, 8" in markdown
