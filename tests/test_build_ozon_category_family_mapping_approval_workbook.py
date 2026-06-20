import csv
import json

from tools.build_ozon_category_family_mapping_approval_workbook import build_approval_workbook, main


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_family_mapping_approval_workbook_writes_one_row_per_family_without_ozon_writes(tmp_path):
    batch_report_path = tmp_path / "listing_preflight" / "category_type_resolution_batch_report_read_only.json"
    output_path = tmp_path / "ozon_metadata" / "category_family_approval_workbook_read_only.json"
    csv_path = tmp_path / "ozon_metadata" / "category_family_approval_workbook_read_only.csv"
    _write_json(
        batch_report_path,
        {
            "success": True,
            "read_only": True,
            "summary": {
                "processed_count": 3,
                "needs_review_count": 3,
                "auto_mapped_count": 0,
            },
            "family_review_queue": [
                {
                    "family_key": "игрушка_собак",
                    "source_family": "игрушка_собак",
                    "reason": "category_family_mapping_missing",
                    "run_ids": ["LP-7-20260603121221"],
                    "sample_payload_paths": ["data/listing_preflight/LP-7-20260603121221/payload.json"],
                    "required_evidence": [
                        "exact_seller_ui_category_path",
                        "exact_description_category_id",
                        "exact_type_id",
                    ],
                },
                {
                    "family_key": "пеленки_животных",
                    "source_family": "пеленки_животных",
                    "reason": "category_family_mapping_missing",
                    "run_ids": ["LP-6-A", "LP-6-B"],
                    "sample_payload_paths": [
                        "data/listing_preflight/LP-6-A/payload.json",
                        "data/listing_preflight/LP-6-B/payload.json",
                    ],
                    "required_evidence": ["exact_seller_ui_category_path"],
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

    report = build_approval_workbook(
        batch_report_path=batch_report_path,
        output_path=output_path,
        csv_output_path=csv_path,
    )

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        csv_rows = list(csv.DictReader(handle))
    assert report["read_only"] is True
    assert saved["summary"] == {
        "workbook_row_count": 2,
        "source_processed_count": 3,
        "source_needs_review_count": 3,
        "manual_collection_required": True,
    }
    assert saved["rows"][0]["row_id"] == "FM-001"
    assert saved["rows"][0]["priority"] == 1
    assert saved["rows"][0]["family_key"] == "игрушка_собак"
    assert saved["rows"][0]["sample_run_ids"] == "LP-7-20260603121221"
    assert saved["rows"][0]["sample_payload_paths"] == "data/listing_preflight/LP-7-20260603121221/payload.json"
    assert saved["rows"][0]["collected_description_category_id"] == ""
    assert saved["rows"][0]["collected_type_id"] == ""
    assert saved["rows"][0]["collected_type_name"] == ""
    assert saved["rows"][0]["collected_seller_ui_category_path"] == ""
    assert saved["rows"][0]["evidence_source"] == ""
    assert saved["rows"][0]["checked_at"] == ""
    assert csv_rows[1]["family_key"] == "пеленки_животных"
    assert csv_rows[1]["sample_run_ids"] == "LP-6-A | LP-6-B"
    assert saved["safety_flags"] == {
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "batch_write_performed": False,
    }


def test_family_mapping_approval_workbook_cli_uses_default_output_paths(tmp_path):
    preflight_dir = tmp_path / "listing_preflight"
    cache_dir = tmp_path / "ozon_metadata"
    _write_json(
        preflight_dir / "category_type_resolution_batch_report_read_only.json",
        {"success": True, "read_only": True, "summary": {}, "family_review_queue": []},
    )

    exit_code = main(["--preflight-dir", str(preflight_dir), "--cache-dir", str(cache_dir)])

    saved = json.loads((cache_dir / "category_family_approval_workbook_read_only.json").read_text(encoding="utf-8"))
    assert exit_code == 0
    assert saved["summary"]["workbook_row_count"] == 0
    assert (cache_dir / "category_family_approval_workbook_read_only.csv").exists()
