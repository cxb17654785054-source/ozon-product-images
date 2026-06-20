import json
from pathlib import Path

from tools.build_ozon_category_type_resolution_gap_report import build_gap_report


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_gap_report_summarizes_blocked_runs_and_missing_payloads_without_writes(tmp_path):
    preflight_dir = tmp_path / "listing_preflight"
    blocked_report_path = preflight_dir / "LP-PET-1" / "category_type_resolution_report_read_only.json"
    missing_payload_path = preflight_dir / "LP-MISSING-1" / "payload.json"
    skipped_payload_path = preflight_dir / "LP-SKIPPED-1" / "payload.json"
    batch_report_path = preflight_dir / "category_type_resolution_batch_report_read_only.json"

    _write_json(
        batch_report_path,
        {
            "success": True,
            "read_only": True,
            "summary": {
                "run_count": 3,
                "processed_count": 1,
                "recommended_count": 0,
                "blocked_count": 1,
                "missing_payload_count": 1,
                "payload_skipped_count": 1,
                "error_count": 0,
            },
            "runs": [
                {
                    "run_id": "LP-PET-1",
                    "selection_status": "blocked",
                    "blocking_reasons": ["no_category_type_candidate_passed_hard_gates"],
                    "report_path": str(blocked_report_path),
                    "payload_path": str(preflight_dir / "LP-PET-1" / "payload.json"),
                    "scored_candidate_count": 2,
                    "passed_candidate_count": 0,
                },
                {
                    "run_id": "LP-MISSING-1",
                    "selection_status": "missing_payload",
                    "blocking_reasons": ["missing_payload"],
                    "report_path": None,
                    "payload_path": str(missing_payload_path),
                },
                {
                    "run_id": "LP-SKIPPED-1",
                    "selection_status": "payload_skipped_by_preflight",
                    "blocking_reasons": ["payload_skipped_by_preflight"],
                    "report_path": None,
                    "payload_path": str(skipped_payload_path),
                    "payload_skipped_path": str(preflight_dir / "LP-SKIPPED-1" / "payload_skipped.json"),
                    "payload_skipped_reason": "operational_package_not_ready",
                    "preflight_blockers": [
                        "Ozon attributes are incomplete: category, type_id, and required attributes must be filled."
                    ],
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
    _write_json(
        blocked_report_path,
        {
            "selection_status": "blocked",
            "product_name": "игрушка для собак",
            "top_candidates": [
                {
                    "description_category_id": 17028968,
                    "type_id": 95238,
                    "category_name": "Товар для ухода за животными",
                    "type_name": "Игрушка для животных",
                    "score": 4.0,
                    "block_reasons": [
                        "category_type_score_below_threshold",
                        "category_type_pair_rejected_by_ozon_import",
                        "missing_positive_import_safety_evidence",
                    ],
                },
                {
                    "description_category_id": 17028674,
                    "type_id": 95196,
                    "category_name": "Аксессуар для перевозки и сна",
                    "type_name": "Будка для собак",
                    "score": 3.0,
                    "block_reasons": [
                        "category_type_score_below_threshold",
                        "category_id_inherited_from_parent_node",
                    ],
                },
            ],
            "manual_category_selection_brief": {
                "action_required": "manual_seller_category_selection",
                "required_evidence": [
                    "exact_seller_ui_category_path",
                    "exact_description_category_id",
                    "exact_type_id",
                    "read_only_attribute_metadata_probe",
                ],
            },
        },
    )

    report = build_gap_report(preflight_dir=preflight_dir)

    output_path = preflight_dir / "category_type_resolution_gap_report_read_only.json"
    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert saved["read_only"] is True
    assert saved["batch_summary"]["blocked_count"] == 1
    assert saved["candidate_block_reason_counts"] == {
        "category_type_score_below_threshold": 2,
        "category_type_pair_rejected_by_ozon_import": 1,
        "missing_positive_import_safety_evidence": 1,
        "category_id_inherited_from_parent_node": 1,
    }
    by_run = {item["run_id"]: item for item in report["runs"]}
    assert by_run["LP-MISSING-1"]["next_action"] == "regenerate_local_preflight_package"
    assert by_run["LP-SKIPPED-1"]["next_action"] == "repair_preflight_blockers_before_payload_generation"
    assert by_run["LP-SKIPPED-1"]["evidence_gaps"] == ["preflight_blockers"]
    assert by_run["LP-SKIPPED-1"]["preflight_blockers"] == [
        "Ozon attributes are incomplete: category, type_id, and required attributes must be filled."
    ]
    assert by_run["LP-PET-1"]["next_action"] == "collect_official_positive_import_safe_category_type_evidence"
    assert by_run["LP-PET-1"]["manual_category_selection_brief"]["action_required"] == "manual_seller_category_selection"
    assert report["safety_flags"] == {
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "batch_write_performed": False,
    }


def test_gap_report_resolves_batch_report_paths_that_already_include_preflight_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    preflight_dir = tmp_path / "data" / "listing_preflight"
    blocked_report_path = Path("data/listing_preflight/LP-HOME-1/category_type_resolution_report_read_only.json")
    batch_report_path = preflight_dir / "category_type_resolution_batch_report_read_only.json"

    _write_json(
        batch_report_path,
        {
            "summary": {"blocked_count": 1},
            "runs": [
                {
                    "run_id": "LP-HOME-1",
                    "selection_status": "blocked",
                    "blocking_reasons": ["no_category_type_candidate_passed_hard_gates"],
                    "report_path": str(blocked_report_path),
                    "payload_path": "data/listing_preflight/LP-HOME-1/payload.json",
                }
            ],
        },
    )
    _write_json(
        tmp_path / blocked_report_path,
        {
            "top_candidates": [
                {
                    "block_reasons": ["category_id_inherited_from_parent_node"],
                }
            ]
        },
    )

    report = build_gap_report(preflight_dir=Path("data/listing_preflight"))

    assert report["candidate_block_reason_counts"] == {"category_id_inherited_from_parent_node": 1}
