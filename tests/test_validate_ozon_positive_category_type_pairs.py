import json

from app.services.ozon_category_type_positive_evidence import validate_positive_category_type_pairs


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _write_tree(cache_dir):
    _write_json(
        cache_dir / "category_tree.json",
        {
            "source": "ozon_seller_api",
            "cached_at": "2026-06-04T09:30:00Z",
            "categories": [
                {
                    "description_category_id": 18000002,
                    "category_name": "Хранение вещей",
                    "children": [
                        {
                            "type_name": "Контейнер для хранения",
                            "type_id": 180001,
                        }
                    ],
                },
                {
                    "description_category_id": 17028968,
                    "category_name": "Товар для ухода за животными",
                    "children": [
                        {
                            "type_name": "Игрушка для животных",
                            "type_id": 95238,
                        }
                    ],
                },
            ],
        },
    )


def test_positive_category_type_evidence_validates_and_writes_normalized_file(tmp_path):
    cache_dir = tmp_path / "ozon_metadata"
    _write_tree(cache_dir)
    input_path = tmp_path / "manual_positive_pairs.json"
    output_path = cache_dir / "positive_category_type_pairs.json"
    _write_json(
        input_path,
        {
            "source": "seller_ui_manual_evidence",
            "pairs": [
                {
                    "description_category_id": 18000002,
                    "type_id": 180001,
                    "seller_ui_category_path": ["Дом и сад", "Хранение вещей"],
                    "evidence_source": "seller_ui_exact_category_selection",
                    "checked_at": "2026-06-04T12:30:00Z",
                }
            ],
        },
    )

    report = validate_positive_category_type_pairs(
        input_path=input_path,
        cache_dir=cache_dir,
        output_path=output_path,
        write=True,
    )

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["success"] is True
    assert report["accepted_count"] == 1
    assert report["rejected_count"] == 0
    assert report["local_metadata_write_performed"] is True
    assert report["safety_flags"]["ozon_write_performed"] is False
    assert saved["pairs"][0]["description_category_id"] == 18000002
    assert saved["pairs"][0]["type_id"] == 180001
    assert saved["pairs"][0]["seller_ui_category_path"] == ["Дом и сад", "Хранение вещей"]


def test_positive_category_type_evidence_rejects_known_bad_import_pair_without_write(tmp_path):
    cache_dir = tmp_path / "ozon_metadata"
    _write_tree(cache_dir)
    _write_json(
        cache_dir / "rejected_category_type_pairs.json",
        {
            "source": "ozon_import_status",
            "pairs": [
                {
                    "description_category_id": 17028968,
                    "type_id": 95238,
                    "error_code": "description_category_has_no_description_type",
                }
            ],
        },
    )
    input_path = tmp_path / "manual_positive_pairs.json"
    output_path = cache_dir / "positive_category_type_pairs.json"
    _write_json(
        input_path,
        {
            "source": "seller_ui_manual_evidence",
            "pairs": [
                {
                    "description_category_id": 17028968,
                    "type_id": 95238,
                    "seller_ui_category_path": ["Товары для животных", "Товар для ухода за животными"],
                    "evidence_source": "seller_ui_exact_category_selection",
                    "checked_at": "2026-06-04T12:30:00Z",
                }
            ],
        },
    )

    report = validate_positive_category_type_pairs(
        input_path=input_path,
        cache_dir=cache_dir,
        output_path=output_path,
        write=True,
    )

    assert report["success"] is False
    assert report["accepted_count"] == 0
    assert report["rejected_count"] == 1
    assert report["rejected_pairs"][0]["error_code"] == "category_type_pair_rejected_by_ozon_import"
    assert report["local_metadata_write_performed"] is False
    assert not output_path.exists()


def test_positive_category_type_evidence_requires_auditable_seller_ui_fields(tmp_path):
    cache_dir = tmp_path / "ozon_metadata"
    _write_tree(cache_dir)
    input_path = tmp_path / "manual_positive_pairs.json"
    _write_json(
        input_path,
        {
            "source": "seller_ui_manual_evidence",
            "pairs": [
                {
                    "description_category_id": 18000002,
                    "type_id": 180001,
                    "seller_ui_category_path": [],
                    "evidence_source": "seller_ui_exact_category_selection",
                    "checked_at": "not-a-date",
                }
            ],
        },
    )

    report = validate_positive_category_type_pairs(input_path=input_path, cache_dir=cache_dir)

    assert report["success"] is False
    assert report["accepted_count"] == 0
    assert report["rejected_pairs"][0]["error_code"] == "positive_evidence_missing_seller_ui_category_path"


def test_positive_category_type_evidence_accepts_successful_import_without_seller_ui_path(tmp_path):
    cache_dir = tmp_path / "ozon_metadata"
    _write_tree(cache_dir)
    run_dir = tmp_path / "listing_preflight" / "LP-SUCCESS"
    payload_path = run_dir / "payload.json"
    import_status_path = run_dir / "guarded_submit_import_status.json"
    _write_json(
        payload_path,
        {
            "offer_id": "OFFER-SUCCESS",
            "description_category_id": 18000002,
            "type_id": 180001,
        },
    )
    _write_json(
        import_status_path,
        {
            "result": {
                "items": [
                    {
                        "offer_id": "OFFER-SUCCESS",
                        "product_id": 4800000001,
                        "status": "imported",
                        "errors": [],
                    }
                ],
                "total": 1,
            }
        },
    )
    input_path = tmp_path / "positive_pairs.json"
    output_path = cache_dir / "positive_category_type_pairs.json"
    _write_json(
        input_path,
        {
            "source": "successful_import",
            "pairs": [
                {
                    "description_category_id": 18000002,
                    "type_id": 180001,
                    "evidence_source": "successful_import",
                    "checked_at": "2026-06-04T13:30:00Z",
                    "run_id": "LP-SUCCESS",
                    "offer_id": "OFFER-SUCCESS",
                    "item_status": "imported",
                    "import_status_path": str(import_status_path),
                    "payload_path": str(payload_path),
                }
            ],
        },
    )

    report = validate_positive_category_type_pairs(
        input_path=input_path,
        cache_dir=cache_dir,
        output_path=output_path,
        write=True,
    )

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["success"] is True
    assert report["accepted_count"] == 1
    assert report["rejected_count"] == 0
    assert saved["pairs"][0]["evidence_source"] == "successful_import"
    assert saved["pairs"][0]["run_id"] == "LP-SUCCESS"
    assert "seller_ui_category_path" not in saved["pairs"][0]


def test_positive_category_type_evidence_rejects_successful_import_with_import_errors(tmp_path):
    cache_dir = tmp_path / "ozon_metadata"
    _write_tree(cache_dir)
    run_dir = tmp_path / "listing_preflight" / "LP-ERROR"
    payload_path = run_dir / "payload.json"
    import_status_path = run_dir / "guarded_submit_import_status.json"
    _write_json(
        payload_path,
        {
            "offer_id": "OFFER-ERROR",
            "description_category_id": 18000002,
            "type_id": 180001,
        },
    )
    _write_json(
        import_status_path,
        {
            "result": {
                "items": [
                    {
                        "offer_id": "OFFER-ERROR",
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
    )
    input_path = tmp_path / "positive_pairs.json"
    output_path = cache_dir / "positive_category_type_pairs.json"
    _write_json(
        input_path,
        {
            "source": "successful_import",
            "pairs": [
                {
                    "description_category_id": 18000002,
                    "type_id": 180001,
                    "evidence_source": "successful_import",
                    "checked_at": "2026-06-04T13:30:00Z",
                    "run_id": "LP-ERROR",
                    "offer_id": "OFFER-ERROR",
                    "item_status": "imported",
                    "import_status_path": str(import_status_path),
                    "payload_path": str(payload_path),
                }
            ],
        },
    )

    report = validate_positive_category_type_pairs(
        input_path=input_path,
        cache_dir=cache_dir,
        output_path=output_path,
        write=True,
    )

    assert report["success"] is False
    assert report["accepted_count"] == 0
    assert report["rejected_pairs"][0]["error_code"] == "positive_evidence_import_status_has_errors"
    assert report["local_metadata_write_performed"] is False
    assert not output_path.exists()
