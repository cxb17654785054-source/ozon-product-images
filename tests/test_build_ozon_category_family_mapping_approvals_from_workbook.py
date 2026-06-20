import json

from tools.build_ozon_category_family_mapping_approvals_from_workbook import build_approvals_from_workbook, main


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _write_metadata(cache_dir):
    _write_json(
        cache_dir / "category_tree.json",
        {
            "source": "ozon_seller_api",
            "categories": [
                {
                    "description_category_id": 18000002,
                    "category_name": "Товары для животных",
                    "types": [{"type_name": "Игрушка для собак", "type_id": 180001}],
                }
            ],
        },
    )
    _write_json(
        cache_dir / "positive_category_type_pairs.json",
        {
            "source": "manual_positive_import_safety_evidence",
            "pairs": [
                {
                    "description_category_id": 18000002,
                    "type_id": 180001,
                    "evidence_source": "seller_ui_exact_category_selection",
                    "checked_at": "2026-06-05T08:00:00Z",
                }
            ],
        },
    )


def test_build_approvals_from_workbook_writes_only_complete_verified_rows(tmp_path):
    cache_dir = tmp_path / "ozon_metadata"
    workbook_path = cache_dir / "workbook.json"
    output_dir = cache_dir / "approvals"
    _write_metadata(cache_dir)
    _write_json(
        workbook_path,
        {
            "success": True,
            "read_only": True,
            "rows": [
                {
                    "family_key": "игрушка_собак",
                    "source_family": "игрушка_собак",
                    "review_reason": "category_family_mapping_missing",
                    "sample_run_ids": "LP-7-20260603121221",
                    "sample_payload_paths": "data/listing_preflight/LP-7-20260603121221/payload.json",
                    "required_evidence": "exact_seller_ui_category_path | exact_description_category_id | exact_type_id",
                    "collected_description_category_id": "18000002",
                    "collected_type_id": "180001",
                    "collected_type_name": "Игрушка для собак",
                    "collected_seller_ui_category_path": "Товары для животных > Игрушки",
                    "evidence_source": "seller_ui_exact_category_selection",
                    "checked_at": "2026-06-05T08:00:00Z",
                },
                {
                    "family_key": "пеленки_животных",
                    "source_family": "пеленки_животных",
                    "sample_run_ids": "LP-8",
                    "collected_description_category_id": "",
                    "collected_type_id": "",
                    "collected_seller_ui_category_path": "",
                    "evidence_source": "",
                    "checked_at": "",
                },
            ],
        },
    )

    report = build_approvals_from_workbook(workbook_path, output_dir, cache_dir=cache_dir, write=True)

    output_path = output_dir / "игрушка_собак.approval.json"
    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["success"] is True
    assert report["summary"] == {
        "source_row_count": 2,
        "complete_row_count": 1,
        "skipped_blank_row_count": 1,
        "invalid_row_count": 0,
        "approval_file_count": 1,
    }
    assert report["local_template_write_performed"] is True
    assert saved["family_key"] == "игрушка_собак"
    assert saved["description_category_id"] == 18000002
    assert saved["type_id"] == 180001
    assert saved["seller_ui_category_path"] == ["Товары для животных", "Игрушки"]
    assert saved["sample_run_ids"] == ["LP-7-20260603121221"]
    assert report["safety_flags"] == {
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "batch_write_performed": False,
    }


def test_build_approvals_from_workbook_rejects_partial_rows_without_writes(tmp_path):
    cache_dir = tmp_path / "ozon_metadata"
    workbook_path = cache_dir / "workbook.json"
    output_dir = cache_dir / "approvals"
    _write_json(
        workbook_path,
        {
            "success": True,
            "rows": [
                {
                    "family_key": "игрушка_собак",
                    "source_family": "игрушка_собак",
                    "collected_description_category_id": "18000002",
                    "collected_type_id": "",
                    "collected_seller_ui_category_path": "Товары для животных > Игрушки",
                    "evidence_source": "seller_ui_exact_category_selection",
                    "checked_at": "2026-06-05T08:00:00Z",
                }
            ],
        },
    )

    report = build_approvals_from_workbook(workbook_path, output_dir, cache_dir=cache_dir, write=True)

    assert report["success"] is False
    assert report["summary"]["invalid_row_count"] == 1
    assert report["invalid_rows"][0]["error_code"] == "category_family_workbook_row_incomplete"
    assert report["local_template_write_performed"] is False
    assert not output_dir.exists()


def test_build_approvals_from_workbook_cli_dry_run_does_not_write_files(tmp_path, capsys):
    cache_dir = tmp_path / "ozon_metadata"
    workbook_path = cache_dir / "workbook.json"
    output_dir = cache_dir / "approvals"
    _write_metadata(cache_dir)
    _write_json(
        workbook_path,
        {
            "success": True,
            "rows": [
                {
                    "family_key": "игрушка_собак",
                    "source_family": "игрушка_собак",
                    "collected_description_category_id": "18000002",
                    "collected_type_id": "180001",
                    "collected_seller_ui_category_path": "Товары для животных > Игрушки",
                    "evidence_source": "seller_ui_exact_category_selection",
                    "checked_at": "2026-06-05T08:00:00Z",
                }
            ],
        },
    )

    exit_code = main(
        [
            "--workbook-path",
            str(workbook_path),
            "--output-dir",
            str(output_dir),
            "--cache-dir",
            str(cache_dir),
        ]
    )

    out = capsys.readouterr().out
    assert exit_code == 0
    assert '"local_template_write_performed": false' in out
    assert not output_dir.exists()
