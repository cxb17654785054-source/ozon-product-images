import json

from app.services.ozon_category_ai_selector import select_category_type_from_ai_topk


def _write_tree(cache_dir):
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / "category_tree.json").write_text(
        json.dumps(
            {
                "source": "ozon_seller_api",
                "cached_at": "2026-06-04T08:25:58Z",
                "categories": [
                    {
                        "description_category_id": 17027487,
                        "category_name": "Товары для животных",
                        "children": [
                            {
                                "description_category_id": 17028968,
                                "category_name": "Товар для ухода за животными",
                                "children": [
                                    {"type_name": "Игрушка для животных", "type_id": 95238},
                                    {
                                        "description_category_id": 17028968,
                                        "type_name": "Игровой комплекс для животных",
                                        "type_id": 97667,
                                    },
                                    {"type_name": "Тоннель для животных", "type_id": 222},
                                ],
                            },
                            {
                                "description_category_id": 17028668,
                                "category_name": "Дрессировка животных",
                                "types": [{"type_name": "Кликер для животных", "type_id": 111}],
                            },
                        ],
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
                        "task_id": 4679345089,
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def test_ai_selector_rejects_ids_outside_official_tree(tmp_path):
    _write_tree(tmp_path)

    result = select_category_type_from_ai_topk(
        product_payload={"name": "игрушка для собак, 14 x 5 x 5 см"},
        ai_topk=[
            {
                "description_category_id": 999,
                "type_id": 888,
                "confidence": 0.98,
                "reason": "AI invented pair",
            }
        ],
        cache_dir=tmp_path,
    )

    assert result["selection_status"] == "blocked"
    assert result["recommended_candidate"] is None
    assert result["full_tree_flattened_count"] == 4
    assert result["gated_candidates"][0]["gate_status"] == "blocked"
    assert "category_type_pair_not_in_official_tree" in result["gated_candidates"][0]["block_reasons"]


def test_ai_selector_rejects_pair_with_real_ozon_import_error(tmp_path):
    _write_tree(tmp_path)

    result = select_category_type_from_ai_topk(
        product_payload={"name": "игрушка для собак, 14 x 5 x 5 см"},
        ai_topk=[
            {
                "description_category_id": 17028968,
                "type_id": 95238,
                "confidence": 0.96,
                "reason": "semantic dog toy match",
            }
        ],
        cache_dir=tmp_path,
    )

    candidate = result["gated_candidates"][0]
    assert result["selection_status"] == "blocked"
    assert "category_type_pair_rejected_by_ozon_import" in candidate["block_reasons"]
    assert candidate["category_type_validation"]["task_id"] == 4679345089


def test_ai_selector_blocks_inherited_parent_category_even_when_attribute_probe_succeeded(tmp_path):
    _write_tree(tmp_path)

    result = select_category_type_from_ai_topk(
        product_payload={"name": "игровой комплекс для собак, 80 x 50 x 50 см"},
        ai_topk=[
            {
                "description_category_id": 17028968,
                "type_id": 222,
                "confidence": 0.92,
                "attribute_probe_success": True,
                "reason": "attributes endpoint returned attributes",
            }
        ],
        cache_dir=tmp_path,
    )

    candidate = result["gated_candidates"][0]
    assert result["selection_status"] == "blocked"
    assert "category_id_inherited_from_parent_node" in candidate["block_reasons"]
    assert "attribute_probe_success_is_not_import_safety_evidence" in candidate["block_reasons"]
    assert candidate["category_type_validation"]["pair_safe_for_import"] is False


def test_ai_selector_recommends_only_unambiguous_safe_official_pair(tmp_path):
    _write_tree(tmp_path)

    result = select_category_type_from_ai_topk(
        product_payload={"name": "кликер для дрессировки собак"},
        ai_topk=[
            {
                "description_category_id": 17028668,
                "type_id": 111,
                "confidence": 0.93,
                "reason": "training clicker",
            },
            {
                "description_category_id": 17028968,
                "type_id": 95238,
                "confidence": 0.91,
                "reason": "generic pet toy",
            },
        ],
        cache_dir=tmp_path,
    )

    assert result["selection_status"] == "recommended"
    assert result["recommended_candidate"]["description_category_id"] == 17028668
    assert result["recommended_candidate"]["type_id"] == 111
    assert result["recommended_candidate"]["gate_status"] == "passed"


def test_ai_selector_blocks_when_multiple_safe_candidates_are_too_close(tmp_path):
    _write_tree(tmp_path)

    result = select_category_type_from_ai_topk(
        product_payload={"name": "аксессуар для животных"},
        ai_topk=[
            {"description_category_id": 17028668, "type_id": 111, "confidence": 0.83},
            {"description_category_id": 17028668, "type_id": 111, "confidence": 0.80},
        ],
        cache_dir=tmp_path,
        ambiguity_confidence_delta=0.05,
    )

    assert result["selection_status"] == "blocked"
    assert result["recommended_candidate"] is None
    assert "ambiguous_ai_topk_candidates" in result["blocking_reasons"]


def test_ai_selector_validates_only_ai_topk_pairs_not_every_official_leaf(tmp_path, monkeypatch):
    categories = []
    for index in range(50):
        categories.append(
            {
                "description_category_id": 200000 + index,
                "category_name": f"Category {index}",
                "types": [{"type_name": f"Type {index}", "type_id": 300000 + index}],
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

    result = select_category_type_from_ai_topk(
        product_payload={"name": "test"},
        ai_topk=[{"description_category_id": 200001, "type_id": 300001, "confidence": 0.9}],
        cache_dir=tmp_path,
    )

    assert result["selection_status"] == "recommended"
    assert result["full_tree_flattened_count"] == 50
    assert calls == [(200001, 300001)]
