import csv
import json

from tools.build_ozon_positive_pairs_input_from_workbook import build_positive_pairs_input_from_workbook, main


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "row_id",
        "current_description_category_id",
        "current_type_id",
        "must_not_record_current_pair",
        "collected_description_category_id",
        "collected_type_id",
        "collected_seller_ui_category_path",
        "evidence_source",
        "checked_at",
        "operator_notes",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_build_positive_pairs_input_from_filled_workbook_merges_existing_pairs(tmp_path):
    cache_dir = tmp_path / "ozon_metadata"
    workbook_path = tmp_path / "workbook.csv"
    output_path = cache_dir / "positive_category_type_pairs_input.json"
    _write_json(
        output_path,
        {
            "source": "successful_import",
            "pairs": [
                {
                    "description_category_id": 17028674,
                    "type_id": 95203,
                    "evidence_source": "successful_import",
                    "checked_at": "2026-06-04T13:30:00Z",
                    "run_id": "LP-5",
                    "offer_id": "OFFER-OK",
                    "item_status": "imported",
                    "import_status_path": "data/listing_preflight/LP-5/guarded_submit_import_status.json",
                    "payload_path": "data/listing_preflight/LP-5/payload.json",
                }
            ],
        },
    )
    _write_json(cache_dir / "rejected_category_type_pairs.json", {"pairs": []})
    _write_csv(
        workbook_path,
        [
            {
                "row_id": "PE-001",
                "current_description_category_id": "",
                "current_type_id": "",
                "must_not_record_current_pair": "false",
                "collected_description_category_id": "18000002",
                "collected_type_id": "180001",
                "collected_seller_ui_category_path": "Дом и сад | Хранение вещей",
                "evidence_source": "seller_ui_exact_category_selection",
                "checked_at": "2026-06-04T14:30:00Z",
                "operator_notes": "manual UI path",
            },
            {
                "row_id": "PE-002",
                "current_description_category_id": "",
                "current_type_id": "",
                "must_not_record_current_pair": "false",
                "collected_description_category_id": "",
                "collected_type_id": "",
                "collected_seller_ui_category_path": "",
                "evidence_source": "",
                "checked_at": "",
                "operator_notes": "",
            },
        ],
    )

    report = build_positive_pairs_input_from_workbook(
        workbook_path=workbook_path,
        cache_dir=cache_dir,
        output_path=output_path,
        write=True,
    )

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["success"] is True
    assert report["existing_pair_count"] == 1
    assert report["new_pair_count"] == 1
    assert report["skipped_empty_row_count"] == 1
    assert report["local_metadata_input_write_performed"] is True
    assert len(saved["pairs"]) == 2
    assert saved["pairs"][1]["description_category_id"] == 18000002
    assert saved["pairs"][1]["type_id"] == 180001
    assert saved["pairs"][1]["seller_ui_category_path"] == ["Дом и сад", "Хранение вещей"]
    assert saved["pairs"][1]["source"] == "seller_ui_workbook"
    assert saved["safety_flags"]["ozon_write_performed"] is False


def test_build_positive_pairs_input_from_workbook_rejects_known_bad_pair_without_write(tmp_path):
    cache_dir = tmp_path / "ozon_metadata"
    workbook_path = tmp_path / "workbook.json"
    output_path = cache_dir / "positive_category_type_pairs_input.json"
    _write_json(
        cache_dir / "rejected_category_type_pairs.json",
        {"pairs": [{"description_category_id": 17028968, "type_id": 95238}]},
    )
    _write_json(
        workbook_path,
        {
            "rows": [
                {
                    "row_id": "PE-003",
                    "must_not_record_current_pair": False,
                    "collected_description_category_id": 17028968,
                    "collected_type_id": 95238,
                    "collected_seller_ui_category_path": "Товары для животных | Игрушки",
                    "evidence_source": "seller_ui_exact_category_selection",
                    "checked_at": "2026-06-04T14:30:00Z",
                }
            ]
        },
    )

    report = build_positive_pairs_input_from_workbook(
        workbook_path=workbook_path,
        cache_dir=cache_dir,
        output_path=output_path,
        write=True,
    )

    assert report["success"] is False
    assert report["new_pair_count"] == 0
    assert report["error_count"] == 1
    assert report["errors"][0]["error_code"] == "collected_pair_rejected_by_ozon_import"
    assert report["local_metadata_input_write_performed"] is False
    assert not output_path.exists()


def test_build_positive_pairs_input_from_workbook_rejects_invalid_required_fields(tmp_path):
    cache_dir = tmp_path / "ozon_metadata"
    workbook_path = tmp_path / "workbook.json"
    output_path = cache_dir / "positive_category_type_pairs_input.json"
    _write_json(cache_dir / "rejected_category_type_pairs.json", {"pairs": []})
    _write_json(
        workbook_path,
        {
            "rows": [
                {
                    "row_id": "PE-001",
                    "must_not_record_current_pair": False,
                    "collected_description_category_id": "0",
                    "collected_type_id": "180001",
                    "collected_seller_ui_category_path": "",
                    "evidence_source": "",
                    "checked_at": "not-a-date",
                }
            ]
        },
    )

    report = build_positive_pairs_input_from_workbook(
        workbook_path=workbook_path,
        cache_dir=cache_dir,
        output_path=output_path,
        write=True,
    )

    assert report["success"] is False
    assert {error["error_code"] for error in report["errors"]} == {
        "collected_category_type_ids_must_be_positive",
        "collected_seller_ui_category_path_required",
        "collected_evidence_source_required",
        "collected_checked_at_must_be_iso_datetime",
    }
    assert not output_path.exists()


def test_build_positive_pairs_input_from_workbook_cli_writes_summary(tmp_path, capsys):
    cache_dir = tmp_path / "ozon_metadata"
    workbook_path = tmp_path / "workbook.csv"
    output_path = cache_dir / "positive_category_type_pairs_input.json"
    _write_json(cache_dir / "rejected_category_type_pairs.json", {"pairs": []})
    _write_csv(
        workbook_path,
        [
            {
                "row_id": "PE-001",
                "current_description_category_id": "",
                "current_type_id": "",
                "must_not_record_current_pair": "false",
                "collected_description_category_id": "18000002",
                "collected_type_id": "180001",
                "collected_seller_ui_category_path": "Дом и сад > Хранение вещей",
                "evidence_source": "seller_ui_exact_category_selection",
                "checked_at": "2026-06-04T14:30:00Z",
                "operator_notes": "",
            }
        ],
    )

    exit_code = main(
        [
            "--workbook",
            str(workbook_path),
            "--cache-dir",
            str(cache_dir),
            "--output",
            str(output_path),
            "--write",
        ]
    )

    out = capsys.readouterr().out
    assert exit_code == 0
    assert '"new_pair_count": 1' in out
    assert output_path.exists()
