import json

from tools.build_ozon_category_family_operator_fill_brief import build_operator_fill_brief, main


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_operator_fill_brief_prioritizes_focus_family_and_warns_rejected_pair(tmp_path):
    cache_dir = tmp_path / "ozon_metadata"
    workbook_path = cache_dir / "category_family_approval_workbook_read_only.json"
    output_path = cache_dir / "category_family_operator_fill_brief_read_only.json"
    markdown_output_path = cache_dir / "category_family_operator_fill_brief_read_only.md"
    _write_json(
        workbook_path,
        {
            "success": True,
            "read_only": True,
            "summary": {"workbook_row_count": 2, "source_needs_review_count": 3},
            "rows": [
                {
                    "row_id": "FM-001",
                    "priority": 1,
                    "family_key": "пеленки_животных",
                    "source_family": "пеленки_животных",
                    "sample_run_ids": "LP-6-A | LP-6-B",
                    "sample_payload_paths": "data/listing_preflight/LP-6-A/payload.json",
                    "required_evidence": "exact_seller_ui_category_path | exact_description_category_id | exact_type_id",
                    "collected_description_category_id": "",
                    "collected_type_id": "",
                    "collected_seller_ui_category_path": "",
                    "evidence_source": "",
                    "checked_at": "",
                },
                {
                    "row_id": "FM-004",
                    "priority": 4,
                    "family_key": "игрушка_собак",
                    "source_family": "игрушка_собак",
                    "sample_run_ids": "LP-7-20260603121221",
                    "sample_payload_paths": "data/listing_preflight/LP-7-20260603121221/payload.json",
                    "required_evidence": "exact_seller_ui_category_path | exact_description_category_id | exact_type_id",
                    "collected_description_category_id": "",
                    "collected_type_id": "",
                    "collected_seller_ui_category_path": "",
                    "evidence_source": "",
                    "checked_at": "",
                },
            ],
        },
    )
    _write_json(
        cache_dir / "rejected_category_type_pairs.json",
        {
            "pairs": [
                {
                    "description_category_id": 17028968,
                    "type_id": 95238,
                    "error_code": "description_category_has_no_description_type",
                    "offer_id": "PLATFORM-7",
                }
            ]
        },
    )

    report = build_operator_fill_brief(
        workbook_path=workbook_path,
        output_path=output_path,
        markdown_output_path=markdown_output_path,
        cache_dir=cache_dir,
        focus_run_id="LP-7-20260603121221",
    )

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    markdown = markdown_output_path.read_text(encoding="utf-8")
    assert report["read_only"] is True
    assert saved["summary"] == {
        "source_row_count": 2,
        "pending_row_count": 2,
        "complete_row_count": 0,
        "focus_row_count": 1,
        "rejected_pair_count": 1,
    }
    assert saved["focus_rows"][0]["row_id"] == "FM-004"
    assert saved["focus_rows"][0]["family_key"] == "игрушка_собак"
    assert saved["focus_rows"][0]["fields_to_fill"] == [
        "collected_description_category_id",
        "collected_type_id",
        "collected_seller_ui_category_path",
        "evidence_source",
        "checked_at",
    ]
    assert saved["rejected_pairs"][0]["description_category_id"] == 17028968
    assert saved["rejected_pairs"][0]["type_id"] == 95238
    assert saved["next_local_commands"][0].startswith(
        "python tools\\build_ozon_category_family_mapping_approvals_from_workbook.py"
    )
    assert saved["safety_flags"] == {
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "batch_write_performed": False,
    }
    assert "FM-004" in markdown
    assert "17028968/95238" in markdown


def test_operator_fill_brief_cli_uses_default_paths(tmp_path, capsys):
    cache_dir = tmp_path / "ozon_metadata"
    workbook_path = cache_dir / "category_family_approval_workbook_read_only.json"
    _write_json(workbook_path, {"success": True, "read_only": True, "rows": []})

    exit_code = main(["--cache-dir", str(cache_dir)])

    out = capsys.readouterr().out
    assert exit_code == 0
    assert '"pending_row_count": 0' in out
    assert (cache_dir / "category_family_operator_fill_brief_read_only.json").exists()
    assert (cache_dir / "category_family_operator_fill_brief_read_only.md").exists()
