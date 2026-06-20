import csv
import json

from tools.build_ozon_category_type_positive_evidence_workbook import build_positive_evidence_workbook, main


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_positive_evidence_workbook_writes_json_and_csv_without_ozon_writes(tmp_path):
    preflight_dir = tmp_path / "listing_preflight"
    cache_dir = tmp_path / "ozon_metadata"
    brief_path = preflight_dir / "category_type_positive_evidence_brief_read_only.json"
    output_path = preflight_dir / "category_type_positive_evidence_workbook_read_only.json"
    csv_path = preflight_dir / "category_type_positive_evidence_workbook_read_only.csv"
    _write_json(
        cache_dir / "rejected_category_type_pairs.json",
        {"pairs": [{"description_category_id": 17028968, "type_id": 95238}]},
    )
    _write_json(
        cache_dir / "positive_category_type_pairs.json",
        {"pairs": [{"description_category_id": 17028674, "type_id": 95203}]},
    )
    _write_json(
        brief_path,
        {
            "success": True,
            "read_only": True,
            "target_positive_evidence_input_path": "data/ozon_metadata/positive_category_type_pairs_input.json",
            "manual_collection_queue": [
                {
                    "related_run_ids": ["LP-7"],
                    "product_names": ["игрушка для собак, 14 x 5 x 5 см"],
                    "current_pair": {"description_category_id": 17028968, "type_id": 95238},
                    "required_evidence": ["exact_seller_ui_category_path", "exact_type_id"],
                    "top_blocked_candidates": [
                        {
                            "description_category_id": 17028968,
                            "type_id": 95238,
                            "type_name": "Игрушка для животных",
                            "block_reasons": ["category_type_pair_rejected_by_ozon_import"],
                        }
                    ],
                    "must_not_record_as_positive_evidence": True,
                },
                {
                    "related_run_ids": ["LP-5"],
                    "product_names": ["для животных"],
                    "current_pair": {"description_category_id": None, "type_id": None},
                    "required_evidence": ["exact_seller_ui_category_path"],
                    "top_blocked_candidates": [],
                    "must_not_record_as_positive_evidence": False,
                },
            ],
        },
    )

    report = build_positive_evidence_workbook(
        preflight_dir=preflight_dir,
        cache_dir=cache_dir,
        brief_path=brief_path,
        output_path=output_path,
        csv_output_path=csv_path,
    )

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        csv_rows = list(csv.DictReader(handle))
    assert report["read_only"] is True
    assert saved["summary"] == {
        "workbook_row_count": 2,
        "rejected_current_pair_row_count": 1,
        "missing_current_pair_row_count": 1,
        "already_positive_row_count": 0,
        "manual_collection_required": True,
    }
    assert saved["rows"][0]["row_id"] == "PE-001"
    assert saved["rows"][0]["current_pair_status"] == "rejected_by_ozon_import"
    assert saved["rows"][0]["must_not_record_current_pair"] is True
    assert "игрушка для собак" in saved["rows"][0]["suggested_seller_ui_search_terms"]
    assert saved["rows"][1]["current_pair_status"] == "missing_current_pair"
    assert csv_rows[0]["current_pair_status"] == "rejected_by_ozon_import"
    assert csv_rows[0]["collected_description_category_id"] == ""
    assert saved["safety_flags"] == {
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "batch_write_performed": False,
    }


def test_positive_evidence_workbook_cli_uses_default_paths(tmp_path):
    preflight_dir = tmp_path / "listing_preflight"
    cache_dir = tmp_path / "ozon_metadata"
    _write_json(
        preflight_dir / "category_type_positive_evidence_brief_read_only.json",
        {"success": True, "read_only": True, "manual_collection_queue": []},
    )

    exit_code = main(["--preflight-dir", str(preflight_dir), "--cache-dir", str(cache_dir)])

    saved = json.loads(
        (preflight_dir / "category_type_positive_evidence_workbook_read_only.json").read_text(encoding="utf-8")
    )
    assert exit_code == 0
    assert saved["summary"]["workbook_row_count"] == 0
    assert (preflight_dir / "category_type_positive_evidence_workbook_read_only.csv").exists()
