import json

import pytest

from app.services.ozon_category_matcher import OzonCategoryMatcher


def _write_category_tree_with_pet_toy_pair(cache_dir):
    (cache_dir / "category_tree.json").write_text(
        json.dumps(
            {
                "source": "ozon_seller_api",
                "cached_at": "2026-06-03T10:01:30Z",
                "categories": [
                    {
                        "description_category_id": 17028968,
                        "category_name": "Товар для ухода за животными",
                        "children": [
                            {
                                "type_id": 95238,
                                "type_name": "Игрушка для животных",
                            },
                            {
                                "type_id": 97667,
                                "type_name": "Игровой комплекс для животных",
                            }
                        ],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def _write_rejected_pet_toy_pair(cache_dir):
    (cache_dir / "rejected_category_type_pairs.json").write_text(
        json.dumps(
            {
                "source": "ozon_import_status",
                "pairs": [
                    {
                        "description_category_id": 17028968,
                        "type_id": 95238,
                        "error_code": "description_category_has_no_description_type",
                        "field": "description_category_id",
                        "task_id": 4679345089,
                        "offer_id": "PLATFORM-7",
                        "product_id": 4831438063,
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


@pytest.mark.asyncio
async def test_matcher_uses_read_only_verified_replacement_when_old_pet_toy_pair_is_rejected(tmp_path):
    _write_category_tree_with_pet_toy_pair(tmp_path)
    _write_rejected_pet_toy_pair(tmp_path)
    matcher = OzonCategoryMatcher(metadata_cache_dir=tmp_path)

    result = await matcher.match(
        name_cn="宠物狗玩具",
        name_ru="игрушка для собак",
        description="игрушка для собак 14 x 5 x 5 см",
        validate=False,
    )

    assert result.success is True
    assert result.best_match is not None
    assert result.best_match.category_id == 17028968
    assert result.best_match.type_id == 97667
    assert result.best_match.type_name == "Игровой комплекс для животных"
    assert result.best_match.category_type_validation["valid"] is True


@pytest.mark.asyncio
async def test_matcher_accepts_pet_toy_pair_only_when_metadata_validates(tmp_path):
    _write_category_tree_with_pet_toy_pair(tmp_path)
    matcher = OzonCategoryMatcher(metadata_cache_dir=tmp_path)

    result = await matcher.match(
        name_cn="宠物狗玩具",
        name_ru="игрушка для собак",
        description="игрушка для собак 14 x 5 x 5 см",
        validate=False,
    )

    assert result.success is True
    assert result.best_match is not None
    assert result.best_match.category_id == 17028968
    assert result.best_match.type_id == 97667
    assert result.best_match.category_type_validation["valid"] is True
