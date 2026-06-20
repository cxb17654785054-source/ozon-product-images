import json

from app.services.ozon_category_family_mapping import approve_family_mapping, resolve_family_mapping


def _write_metadata(cache_dir):
    cache_dir.mkdir(parents=True, exist_ok=True)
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
                        "checked_at": "2026-06-05T00:00:00Z",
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


def _write_mappings(path):
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "mappings": [
                    {
                        "source_family": "storage_box",
                        "source_category": "home_storage",
                        "normalized_keywords": ["контейнер", "хранения"],
                        "description_category_id": 18000002,
                        "type_id": 180001,
                        "confidence": 0.95,
                        "evidence_source": "manual_seller_calibration",
                        "status": "approved",
                    },
                    {
                        "source_family": "dog_toy",
                        "source_category": "pet_supplies",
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


def test_approved_family_mapping_auto_maps_reusable_category_type(tmp_path):
    cache_dir = tmp_path / "ozon_metadata"
    mapping_path = cache_dir / "category_family_mappings.json"
    _write_metadata(cache_dir)
    _write_mappings(mapping_path)

    result = resolve_family_mapping(
        {"source_family": "storage_box", "name": "контейнер для хранения, 20 x 10 x 8 см"},
        cache_dir=cache_dir,
        mapping_path=mapping_path,
    )

    assert result["mapping_status"] == "auto_mapped"
    assert result["source_family"] == "storage_box"
    assert result["recommended_mapping"]["description_category_id"] == 18000002
    assert result["recommended_mapping"]["type_id"] == 180001
    assert result["review_item"] is None
    assert result["safety_flags"] == {
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "batch_write_performed": False,
    }


def test_unknown_family_needs_one_grouped_review_item_not_sku_seller_tasks(tmp_path):
    cache_dir = tmp_path / "ozon_metadata"
    mapping_path = cache_dir / "category_family_mappings.json"
    _write_metadata(cache_dir)
    _write_mappings(mapping_path)

    first = resolve_family_mapping(
        {"source_family": "cat_tunnel", "name": "тоннель для кошек"},
        cache_dir=cache_dir,
        mapping_path=mapping_path,
    )
    second = resolve_family_mapping(
        {"source_family": "cat_tunnel", "name": "мягкий тоннель для кошек"},
        cache_dir=cache_dir,
        mapping_path=mapping_path,
    )

    assert first["mapping_status"] == "needs_review"
    assert second["mapping_status"] == "needs_review"
    assert first["family_key"] == second["family_key"] == "cat_tunnel"
    assert first["review_item"] == {
        "family_key": "cat_tunnel",
        "source_family": "cat_tunnel",
        "reason": "category_family_mapping_missing",
        "required_evidence": [
            "exact_seller_ui_category_path",
            "exact_description_category_id",
            "exact_type_id",
            "positive_import_or_read_only_attribute_metadata",
        ],
    }


def test_rejected_category_type_pair_blocks_even_when_family_mapping_is_approved(tmp_path):
    cache_dir = tmp_path / "ozon_metadata"
    mapping_path = cache_dir / "category_family_mappings.json"
    _write_metadata(cache_dir)
    _write_mappings(mapping_path)

    result = resolve_family_mapping(
        {"source_family": "dog_toy", "name": "игрушка для собак"},
        cache_dir=cache_dir,
        mapping_path=mapping_path,
    )

    assert result["mapping_status"] == "blocked"
    assert result["recommended_mapping"] is None
    assert "category_type_pair_rejected_by_ozon_import" in result["blocking_reasons"]
    assert result["unsafe_mapping"]["description_category_id"] == 17028968
    assert result["unsafe_mapping"]["type_id"] == 95238


def test_family_key_normalization_does_not_split_same_family_by_dimensions(tmp_path):
    cache_dir = tmp_path / "ozon_metadata"
    _write_metadata(cache_dir)

    first = resolve_family_mapping(
        {"name": "игрушка для собак, 14 x 5 x 5 см"},
        cache_dir=cache_dir,
    )
    second = resolve_family_mapping(
        {"name": "игрушка для собак, 42 см"},
        cache_dir=cache_dir,
    )

    assert first["mapping_status"] == "needs_review"
    assert second["mapping_status"] == "needs_review"
    assert first["family_key"] == second["family_key"] == "игрушка_собак"


def test_approve_family_mapping_writes_local_mapping_that_auto_maps(tmp_path):
    cache_dir = tmp_path / "ozon_metadata"
    mapping_path = cache_dir / "category_family_mappings.json"
    _write_metadata(cache_dir)

    approval = {
        "family_key": "storage_box",
        "source_family": "storage_box",
        "source_category": "home_storage",
        "normalized_keywords": ["контейнер", "хранения"],
        "description_category_id": 18000002,
        "type_id": 180001,
        "seller_ui_category_path": ["Дом и сад", "Хранение вещей"],
        "evidence_source": "seller_ui_exact_category_selection",
        "checked_at": "2026-06-05T08:00:00Z",
        "confidence": 0.96,
    }

    report = approve_family_mapping(
        approval,
        cache_dir=cache_dir,
        mapping_path=mapping_path,
        write=True,
    )

    saved = json.loads(mapping_path.read_text(encoding="utf-8"))
    resolved = resolve_family_mapping(
        {"source_family": "storage_box", "name": "контейнер для хранения"},
        cache_dir=cache_dir,
        mapping_path=mapping_path,
    )

    assert report["success"] is True
    assert report["status"] == "created"
    assert report["local_metadata_write_performed"] is True
    assert report["safety_flags"]["ozon_write_performed"] is False
    assert len(saved["mappings"]) == 1
    assert saved["mappings"][0]["family_key"] == "storage_box"
    assert saved["mappings"][0]["description_category_id"] == 18000002
    assert saved["mappings"][0]["type_id"] == 180001
    assert saved["mappings"][0]["seller_ui_category_path"] == ["Дом и сад", "Хранение вещей"]
    assert resolved["mapping_status"] == "auto_mapped"


def test_approve_family_mapping_rejects_known_bad_import_pair_without_write(tmp_path):
    cache_dir = tmp_path / "ozon_metadata"
    mapping_path = cache_dir / "category_family_mappings.json"
    _write_metadata(cache_dir)

    report = approve_family_mapping(
        {
            "family_key": "dog_toy",
            "source_family": "dog_toy",
            "description_category_id": 17028968,
            "type_id": 95238,
            "seller_ui_category_path": ["Товары для животных", "Игрушки"],
            "evidence_source": "seller_ui_exact_category_selection",
            "checked_at": "2026-06-05T08:00:00Z",
        },
        cache_dir=cache_dir,
        mapping_path=mapping_path,
        write=True,
    )

    assert report["success"] is False
    assert report["error_code"] == "category_type_pair_rejected_by_ozon_import"
    assert report["local_metadata_write_performed"] is False
    assert not mapping_path.exists()


def test_approve_family_mapping_is_idempotent_for_same_mapping(tmp_path):
    cache_dir = tmp_path / "ozon_metadata"
    mapping_path = cache_dir / "category_family_mappings.json"
    _write_metadata(cache_dir)
    approval = {
        "family_key": "storage_box",
        "source_family": "storage_box",
        "description_category_id": 18000002,
        "type_id": 180001,
        "seller_ui_category_path": ["Дом и сад", "Хранение вещей"],
        "evidence_source": "seller_ui_exact_category_selection",
        "checked_at": "2026-06-05T08:00:00Z",
    }

    first = approve_family_mapping(approval, cache_dir=cache_dir, mapping_path=mapping_path, write=True)
    second = approve_family_mapping(approval, cache_dir=cache_dir, mapping_path=mapping_path, write=True)

    saved = json.loads(mapping_path.read_text(encoding="utf-8"))
    assert first["status"] == "created"
    assert second["success"] is True
    assert second["status"] == "unchanged"
    assert second["local_metadata_write_performed"] is False
    assert len(saved["mappings"]) == 1
