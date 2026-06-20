import json

from app.services.ozon_category_type_resolver import resolve_category_type


def _write_full_tree(cache_dir):
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / "category_tree.json").write_text(
        json.dumps(
            {
                "source": "ozon_seller_api",
                "cached_at": "2026-06-04T09:30:00Z",
                "categories": [
                    {
                        "description_category_id": 17027487,
                        "category_name": "Товары для животных",
                        "children": [
                            {
                                "description_category_id": 17028968,
                                "category_name": "Игрушки для животных",
                                "types": [
                                    {
                                        "type_name": "Игрушка для животных",
                                        "type_id": 95238,
                                    }
                                ],
                            }
                        ],
                    },
                    {
                        "description_category_id": 18000001,
                        "category_name": "Дом и сад",
                        "children": [
                            {
                                "description_category_id": 18000002,
                                "category_name": "Хранение вещей",
                                "types": [
                                    {
                                        "type_name": "Контейнер для хранения",
                                        "type_id": 180001,
                                    },
                                    {
                                        "type_name": "Коробка для хранения",
                                        "type_id": 180002,
                                    },
                                ],
                            }
                        ],
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def test_resolver_scans_full_tree_and_recommends_non_pet_exact_match(tmp_path):
    _write_full_tree(tmp_path)

    result = resolve_category_type(
        product_payload={"name": "контейнер для хранения, 20 x 10 x 8 см"},
        cache_dir=tmp_path,
    )

    assert result["read_only"] is True
    assert result["selection_status"] == "recommended"
    assert result["full_tree_candidate_count"] == 3
    assert result["recommended_candidate"]["description_category_id"] == 18000002
    assert result["recommended_candidate"]["type_id"] == 180001
    assert result["recommended_candidate"]["category_name"] == "Хранение вещей"
    assert result["recommended_candidate"]["type_name"] == "Контейнер для хранения"
    assert result["recommended_candidate"]["description_category_id"] != 17028968
    assert result["safety_flags"]["ozon_write_performed"] is False


def test_resolver_recommends_non_pet_inherited_leaf_with_positive_import_safety_evidence(tmp_path):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "category_tree.json").write_text(
        json.dumps(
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
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (tmp_path / "positive_category_type_pairs.json").write_text(
        json.dumps(
            {
                "source": "seller_ui_manual_evidence",
                "pairs": [
                    {
                        "description_category_id": 18000002,
                        "type_id": 180001,
                        "evidence_source": "seller_ui_exact_category_selection",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = resolve_category_type(
        product_payload={"name": "контейнер для хранения, 20 x 10 x 8 см"},
        cache_dir=tmp_path,
    )

    assert result["selection_status"] == "recommended"
    assert result["recommended_candidate"]["description_category_id"] == 18000002
    assert result["recommended_candidate"]["type_id"] == 180001
    assert result["recommended_candidate"]["pair_safe_for_import"] is True
    assert result["recommended_candidate"]["category_type_validation"]["import_safety_source"] == (
        "seller_ui_exact_category_selection"
    )


def test_resolver_blocks_rejected_pair_even_when_text_matches(tmp_path):
    _write_full_tree(tmp_path)
    (tmp_path / "rejected_category_type_pairs.json").write_text(
        json.dumps(
            {
                "source": "ozon_import_status",
                "pairs": [
                    {
                        "description_category_id": 17028968,
                        "type_id": 95238,
                        "error_code": "description_category_has_no_description_type",
                        "task_id": 4679345089,
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = resolve_category_type(
        product_payload={"name": "игрушка для животных"},
        cache_dir=tmp_path,
    )

    assert result["selection_status"] == "blocked"
    assert result["recommended_candidate"] is None
    assert "no_category_type_candidate_passed_hard_gates" in result["blocking_reasons"]
    assert result["top_candidates"][0]["gate_status"] == "blocked"
    assert "category_type_pair_rejected_by_ozon_import" in result["top_candidates"][0]["block_reasons"]
    assert result["manual_category_selection_brief"]["action_required"] == "manual_seller_category_selection"


def test_resolver_blocks_ambiguous_close_candidates(tmp_path):
    _write_full_tree(tmp_path)

    result = resolve_category_type(
        product_payload={"name": "коробка контейнер для хранения"},
        cache_dir=tmp_path,
        ambiguity_score_delta=2.0,
    )

    assert result["selection_status"] == "blocked"
    assert result["recommended_candidate"] is None
    assert "ambiguous_full_tree_category_type_candidates" in result["blocking_reasons"]
    assert result["manual_category_selection_brief"]["required_evidence"] == [
        "exact_seller_ui_category_path",
        "exact_description_category_id",
        "exact_type_id",
        "read_only_attribute_metadata_probe",
    ]


def test_resolver_validates_only_scored_full_tree_candidates(tmp_path, monkeypatch):
    categories = []
    for index in range(50):
        categories.append(
            {
                "description_category_id": 200000 + index,
                "category_name": f"Category {index}",
                "types": [{"type_name": f"Type {index}", "type_id": 300000 + index}],
            }
        )
    categories.append(
        {
            "description_category_id": 18000002,
            "category_name": "Хранение вещей",
            "types": [{"type_name": "Контейнер для хранения", "type_id": 180001}],
        }
    )
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "category_tree.json").write_text(
        json.dumps({"source": "ozon_seller_api", "categories": categories}, ensure_ascii=False),
        encoding="utf-8",
    )

    from app.services.ozon_category_metadata import OzonCategoryMetadataCache

    calls = []
    original_validate = OzonCategoryMetadataCache.validate_category_type_pair

    def counting_validate(self, description_category_id, type_id):
        calls.append((description_category_id, type_id))
        return original_validate(self, description_category_id, type_id)

    monkeypatch.setattr(OzonCategoryMetadataCache, "validate_category_type_pair", counting_validate)

    result = resolve_category_type(
        product_payload={"name": "контейнер для хранения"},
        cache_dir=tmp_path,
    )

    assert result["selection_status"] == "recommended"
    assert result["full_tree_candidate_count"] == 51
    assert calls == [(18000002, 180001)]
