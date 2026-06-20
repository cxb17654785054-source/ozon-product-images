import json

from tools.build_ozon_category_type_resolution_batch_report import build_batch_report


def _write_payload(package_dir, payload):
    package_dir.mkdir(parents=True, exist_ok=True)
    (package_dir / "payload.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_batch_report_audits_all_lp_packages_without_writes(tmp_path):
    preflight_dir = tmp_path / "listing_preflight"
    _write_payload(preflight_dir / "LP-HOME-1", {"name": "контейнер для хранения, 20 x 10 x 8 см"})
    _write_payload(preflight_dir / "LP-PET-1", {"name": "игрушка для животных"})
    (preflight_dir / "LP-MISSING-1").mkdir(parents=True)
    skipped_dir = preflight_dir / "LP-SKIPPED-1"
    skipped_dir.mkdir(parents=True)
    (skipped_dir / "payload_skipped.json").write_text(
        json.dumps(
            {
                "payload_generated": False,
                "reason": "operational_package_not_ready",
                "blockers": ["Ozon attributes are incomplete: category, type_id, and required attributes must be filled."],
                "ozon_write_performed": False,
                "price_write_performed": False,
                "stock_write_performed": False,
                "warehouse_write_performed": False,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (preflight_dir / "NOT-A-PACKAGE").mkdir(parents=True)

    cache_dir = tmp_path / "ozon_metadata"
    cache_dir.mkdir()
    (cache_dir / "category_tree.json").write_text(
        json.dumps(
            {
                "source": "ozon_seller_api",
                "categories": [
                    {
                        "description_category_id": 18000002,
                        "category_name": "Хранение вещей",
                        "types": [{"type_name": "Контейнер для хранения", "type_id": 180001}],
                    },
                    {
                        "description_category_id": 17028968,
                        "category_name": "Игрушки для животных",
                        "types": [{"type_name": "Игрушка для животных", "type_id": 95238}],
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (cache_dir / "rejected_category_type_pairs.json").write_text(
        json.dumps(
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
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    report = build_batch_report(preflight_dir=preflight_dir, cache_dir=cache_dir)

    output_path = preflight_dir / "category_type_resolution_batch_report_read_only.json"
    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert saved["read_only"] is True
    assert saved["summary"] == {
        "run_count": 4,
        "processed_count": 2,
        "recommended_count": 1,
        "blocked_count": 1,
        "auto_mapped_count": 0,
        "needs_review_count": 2,
        "mapping_blocked_count": 0,
        "missing_payload_count": 1,
        "payload_skipped_count": 1,
        "error_count": 0,
    }
    assert report["safety_flags"] == {
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "batch_write_performed": False,
    }
    by_run = {item["run_id"]: item for item in report["runs"]}
    assert by_run["LP-HOME-1"]["selection_status"] == "recommended"
    assert by_run["LP-HOME-1"]["recommended_candidate"]["type_id"] == 180001
    assert by_run["LP-PET-1"]["selection_status"] == "blocked"
    assert "no_category_type_candidate_passed_hard_gates" in by_run["LP-PET-1"]["blocking_reasons"]
    assert by_run["LP-MISSING-1"]["selection_status"] == "missing_payload"
    assert by_run["LP-MISSING-1"]["report_path"] is None
    assert by_run["LP-SKIPPED-1"]["selection_status"] == "payload_skipped_by_preflight"
    assert by_run["LP-SKIPPED-1"]["payload_skipped_path"].endswith("payload_skipped.json")
    assert by_run["LP-SKIPPED-1"]["payload_skipped_reason"] == "operational_package_not_ready"
    assert by_run["LP-SKIPPED-1"]["preflight_blockers"] == [
        "Ozon attributes are incomplete: category, type_id, and required attributes must be filled."
    ]


def test_batch_report_reuses_category_type_validation_across_packages(tmp_path, monkeypatch):
    preflight_dir = tmp_path / "listing_preflight"
    _write_payload(preflight_dir / "LP-HOME-1", {"name": "контейнер для хранения"})
    _write_payload(preflight_dir / "LP-HOME-2", {"name": "контейнер для хранения"})

    cache_dir = tmp_path / "ozon_metadata"
    cache_dir.mkdir()
    (cache_dir / "category_tree.json").write_text(
        json.dumps(
            {
                "source": "ozon_seller_api",
                "categories": [
                    {
                        "description_category_id": 18000002,
                        "category_name": "Хранение вещей",
                        "types": [{"type_name": "Контейнер для хранения", "type_id": 180001}],
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    from app.services.ozon_category_metadata import OzonCategoryMetadataCache

    calls = []
    original_validate = OzonCategoryMetadataCache.validate_category_type_pair

    def counting_validate(self, description_category_id, type_id):
        calls.append((description_category_id, type_id))
        return original_validate(self, description_category_id, type_id)

    monkeypatch.setattr(OzonCategoryMetadataCache, "validate_category_type_pair", counting_validate)

    report = build_batch_report(preflight_dir=preflight_dir, cache_dir=cache_dir)

    assert report["summary"]["recommended_count"] == 2
    assert calls == [(18000002, 180001)]


def test_batch_report_adds_reusable_family_mapping_summary_and_grouped_review_queue(tmp_path):
    preflight_dir = tmp_path / "listing_preflight"
    _write_payload(
        preflight_dir / "LP-HOME-1",
        {"source_family": "storage_box", "name": "контейнер для хранения"},
    )
    _write_payload(
        preflight_dir / "LP-CAT-1",
        {"source_family": "cat_tunnel", "name": "тоннель для кошек"},
    )
    _write_payload(
        preflight_dir / "LP-CAT-2",
        {"source_family": "cat_tunnel", "name": "мягкий тоннель для кошек"},
    )
    _write_payload(
        preflight_dir / "LP-DOG-1",
        {"source_family": "dog_toy", "name": "игрушка для собак"},
    )

    cache_dir = tmp_path / "ozon_metadata"
    cache_dir.mkdir()
    (cache_dir / "category_tree.json").write_text(
        json.dumps(
            {
                "source": "ozon_seller_api",
                "categories": [
                    {
                        "description_category_id": 18000002,
                        "category_name": "Хранение вещей",
                        "types": [{"type_name": "Контейнер для хранения", "type_id": 180001}],
                    },
                    {
                        "description_category_id": 17028968,
                        "category_name": "Игрушки для животных",
                        "types": [{"type_name": "Игрушка для животных", "type_id": 95238}],
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (cache_dir / "positive_category_type_pairs.json").write_text(
        json.dumps(
            {
                "source": "manual_positive_import_safety_evidence",
                "pairs": [
                    {
                        "description_category_id": 18000002,
                        "type_id": 180001,
                        "evidence_source": "manual_seller_calibration",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (cache_dir / "rejected_category_type_pairs.json").write_text(
        json.dumps(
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
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (cache_dir / "category_family_mappings.json").write_text(
        json.dumps(
            {
                "version": 1,
                "mappings": [
                    {
                        "source_family": "storage_box",
                        "normalized_keywords": ["контейнер", "хранения"],
                        "description_category_id": 18000002,
                        "type_id": 180001,
                        "confidence": 0.95,
                        "evidence_source": "manual_seller_calibration",
                        "status": "approved",
                    },
                    {
                        "source_family": "dog_toy",
                        "normalized_keywords": ["игрушка", "собак"],
                        "description_category_id": 17028968,
                        "type_id": 95238,
                        "confidence": 0.98,
                        "evidence_source": "manual_seller_calibration",
                        "status": "approved",
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    report = build_batch_report(preflight_dir=preflight_dir, cache_dir=cache_dir)

    assert report["summary"]["auto_mapped_count"] == 1
    assert report["summary"]["needs_review_count"] == 2
    assert report["summary"]["mapping_blocked_count"] == 1
    assert report["family_review_queue"] == [
        {
            "family_key": "cat_tunnel",
            "source_family": "cat_tunnel",
            "reason": "category_family_mapping_missing",
            "run_ids": ["LP-CAT-1", "LP-CAT-2"],
            "sample_payload_paths": [
                str(preflight_dir / "LP-CAT-1" / "payload.json"),
                str(preflight_dir / "LP-CAT-2" / "payload.json"),
            ],
            "required_evidence": [
                "exact_seller_ui_category_path",
                "exact_description_category_id",
                "exact_type_id",
                "positive_import_or_read_only_attribute_metadata",
            ],
        }
    ]
    by_run = {item["run_id"]: item for item in report["runs"]}
    assert by_run["LP-HOME-1"]["family_mapping_status"] == "auto_mapped"
    assert by_run["LP-HOME-1"]["family_recommended_mapping"]["type_id"] == 180001
    assert by_run["LP-DOG-1"]["family_mapping_status"] == "blocked"
    assert "category_type_pair_rejected_by_ozon_import" in by_run["LP-DOG-1"]["family_mapping_blocking_reasons"]
