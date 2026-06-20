import json

import pytest

from app.services.ozon_category_metadata import OzonCategoryMetadataCache, validate_category_type_pair


class FakeOzonMetadataClient:
    def __init__(self):
        self.attribute_calls = 0
        self.value_calls = []
        self.tree_calls = 0

    async def get_category_tree(self):
        self.tree_calls += 1
        return {
            "result": [
                {
                    "description_category_id": 123456,
                    "category_name": "Товары для животных",
                    "children": [],
                }
            ]
        }

    async def get_category_attributes(self, description_category_id: int, type_id: int, language: str = "RU"):
        self.attribute_calls += 1
        return {
            "result": [
                {"id": 85, "name": "Бренд", "is_required": True, "dictionary_id": 9710},
                {"id": 8229, "name": "Материал", "is_required": True, "dictionary_id": 0},
                {"id": 9048, "name": "Размер", "is_required": False, "dictionary_id": 0},
            ]
        }

    async def get_category_attribute_values(
        self,
        description_category_id: int,
        type_id: int,
        attribute_id: int,
        language: str = "RU",
        last_value_id: int = 0,
        limit: int = 5000,
    ):
        self.value_calls.append((description_category_id, type_id, attribute_id, last_value_id, limit))
        if last_value_id == 0:
            return {
                "result": [
                    {"id": 971082156, "value": "Нет бренда"},
                ],
                "has_next": True,
                "last_value_id": 971082156,
            }
        return {
            "result": [
                {"id": 971082157, "value": "Другое"},
            ],
            "has_next": False,
            "last_value_id": 971082157,
        }


@pytest.mark.asyncio
async def test_category_tree_refresh_persists_raw_tree_with_source_metadata(tmp_path):
    client = FakeOzonMetadataClient()
    cache = OzonCategoryMetadataCache(cache_dir=tmp_path, client=client)

    tree = await cache.refresh_category_tree()

    assert tree["source"] == "ozon_seller_api"
    assert tree["categories"][0]["description_category_id"] == 123456
    assert tree["cached_at"]
    assert client.tree_calls == 1
    assert (tmp_path / "category_tree.json").exists()


def test_validate_category_type_pair_accepts_nested_official_tree(tmp_path):
    (tmp_path / "category_tree.json").write_text(
        json.dumps(
            {
                "source": "ozon_seller_api",
                "cached_at": "2026-06-03T00:00:00Z",
                "categories": [
                    {
                        "description_category_id": 17028968,
                        "category_name": "Товары для животных",
                        "children": [
                            {
                                "type_id": 95238,
                                "type_name": "Игрушки для кошек",
                            }
                        ],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = validate_category_type_pair(17028968, 95238, cache_dir=tmp_path)

    assert result["verified"] is True
    assert result["valid"] is True
    assert result["source"] == "ozon_seller_api"


def test_validate_category_type_pair_marks_inherited_category_id_as_not_import_safe(tmp_path):
    (tmp_path / "category_tree.json").write_text(
        json.dumps(
            {
                "source": "ozon_seller_api",
                "cached_at": "2026-06-04T00:00:00Z",
                "categories": [
                    {
                        "description_category_id": 17028968,
                        "category_name": "Товар для ухода за животными",
                        "children": [
                            {
                                "type_id": 95238,
                                "type_name": "Игрушка для животных",
                            }
                        ],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = validate_category_type_pair(17028968, 95238, cache_dir=tmp_path)

    assert result["verified"] is True
    assert result["valid"] is True
    assert result["category_id_source"] == "inherited_parent"
    assert result["pair_safe_for_import"] is False
    assert result["import_safety_error_code"] == "category_id_inherited_from_parent_node"


def test_validate_category_type_pair_accepts_positive_import_safety_evidence_for_inherited_leaf(tmp_path):
    (tmp_path / "category_tree.json").write_text(
        json.dumps(
            {
                "source": "ozon_seller_api",
                "cached_at": "2026-06-04T00:00:00Z",
                "categories": [
                    {
                        "description_category_id": 18000002,
                        "category_name": "Хранение вещей",
                        "children": [
                            {
                                "type_id": 180001,
                                "type_name": "Контейнер для хранения",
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
                        "seller_ui_category_path": ["Дом и сад", "Хранение вещей"],
                        "evidence_source": "seller_ui_exact_category_selection",
                        "checked_at": "2026-06-04T12:30:00Z",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = validate_category_type_pair(18000002, 180001, cache_dir=tmp_path)

    assert result["verified"] is True
    assert result["valid"] is True
    assert result["category_id_source"] == "inherited_parent"
    assert result["pair_safe_for_import"] is True
    assert result["import_safety_source"] == "seller_ui_exact_category_selection"
    assert result["seller_ui_category_path"] == ["Дом и сад", "Хранение вещей"]


def test_rejected_category_type_pair_wins_over_positive_import_safety_evidence(tmp_path):
    (tmp_path / "category_tree.json").write_text(
        json.dumps(
            {
                "source": "ozon_seller_api",
                "cached_at": "2026-06-04T00:00:00Z",
                "categories": [
                    {
                        "description_category_id": 17028968,
                        "category_name": "Товар для ухода за животными",
                        "children": [
                            {
                                "type_id": 95238,
                                "type_name": "Игрушка для животных",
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
                        "description_category_id": 17028968,
                        "type_id": 95238,
                        "evidence_source": "seller_ui_exact_category_selection",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (tmp_path / "rejected_category_type_pairs.json").write_text(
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

    result = validate_category_type_pair(17028968, 95238, cache_dir=tmp_path)

    assert result["valid"] is False
    assert result["error_code"] == "category_type_pair_rejected_by_ozon_import"


def test_list_category_type_leaves_walks_children_type_nodes_under_pet_root(tmp_path):
    (tmp_path / "category_tree.json").write_text(
        json.dumps(
            {
                "source": "ozon_seller_api",
                "cached_at": "2026-06-04T05:57:51Z",
                "categories": [
                    {
                        "description_category_id": 17027487,
                        "category_name": "Товары для животных",
                        "disabled": False,
                        "children": [
                            {
                                "description_category_id": 17028968,
                                "category_name": "Товар для ухода за животными",
                                "disabled": False,
                                "children": [
                                    {
                                        "type_name": "Игрушка для животных",
                                        "type_id": 95238,
                                        "disabled": False,
                                        "children": [],
                                    },
                                    {
                                        "type_name": "Тоннель для животных",
                                        "type_id": 970944599,
                                        "disabled": False,
                                        "children": [],
                                    },
                                ],
                            }
                        ],
                    },
                    {
                        "description_category_id": 17028973,
                        "category_name": "Игрушки",
                        "disabled": False,
                        "children": [
                            {
                                "type_name": "Мягкая игрушка",
                                "type_id": 92851,
                                "disabled": False,
                                "children": [],
                            }
                        ],
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    cache = OzonCategoryMetadataCache(cache_dir=tmp_path)
    leaves = cache.list_category_type_leaves(root_description_category_id=17027487)

    assert [item["type_id"] for item in leaves] == [95238, 970944599]
    assert leaves[0]["description_category_id"] == 17028968
    assert leaves[0]["category_path"] == ["Товары для животных", "Товар для ухода за животными"]
    assert leaves[0]["full_path"] == [
        "Товары для животных",
        "Товар для ухода за животными",
        "Игрушка для животных",
    ]


def test_list_category_type_leaves_can_exclude_rejected_pairs(tmp_path):
    (tmp_path / "category_tree.json").write_text(
        json.dumps(
            {
                "source": "ozon_seller_api",
                "cached_at": "2026-06-04T05:57:51Z",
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
                                    {"type_name": "Игровой комплекс для животных", "type_id": 97667},
                                ],
                            }
                        ],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    _write_rejected_pairs = {
        "source": "ozon_import_status",
        "pairs": [
            {
                "description_category_id": 17028968,
                "type_id": 95238,
                "error_code": "description_category_has_no_description_type",
            }
        ],
    }
    (tmp_path / "rejected_category_type_pairs.json").write_text(
        json.dumps(_write_rejected_pairs, ensure_ascii=False),
        encoding="utf-8",
    )

    cache = OzonCategoryMetadataCache(cache_dir=tmp_path)
    leaves = cache.list_category_type_leaves(root_description_category_id=17027487, exclude_rejected=True)

    assert [item["type_id"] for item in leaves] == [97667]
    assert leaves[0]["category_type_validation"]["valid"] is True


def test_validate_category_type_pair_rejects_pair_with_ozon_import_error_evidence(tmp_path):
    (tmp_path / "category_tree.json").write_text(
        json.dumps(
            {
                "source": "ozon_seller_api",
                "cached_at": "2026-06-03T00:00:00Z",
                "categories": [
                    {
                        "description_category_id": 17028968,
                        "category_name": "Товар для ухода за животными",
                        "children": [
                            {
                                "type_id": 95238,
                                "type_name": "Игрушка для животных",
                            }
                        ],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (tmp_path / "rejected_category_type_pairs.json").write_text(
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

    result = validate_category_type_pair(17028968, 95238, cache_dir=tmp_path)

    assert result["verified"] is True
    assert result["valid"] is False
    assert result["error_code"] == "category_type_pair_rejected_by_ozon_import"
    assert result["ozon_error_code"] == "description_category_has_no_description_type"
    assert result["task_id"] == 4679345089


def test_validate_category_type_pair_marks_rejected_pair_with_metadata_conflict_status(tmp_path):
    (tmp_path / "category_tree.json").write_text(
        json.dumps(
            {
                "source": "ozon_seller_api",
                "cached_at": "2026-06-14T00:00:00Z",
                "categories": [
                    {
                        "description_category_id": 17028968,
                        "category_name": "Pet supplies",
                        "types": [{"type_id": 95238, "type_name": "Pet toy"}],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (tmp_path / "category_17028968_type_95238.json").write_text(
        json.dumps(
            {
                "description_category_id": 17028968,
                "type_id": 95238,
                "required_attribute_ids": [9048, 8229],
                "attributes": [{"id": 8229, "is_required": True}],
                "source": "ozon_seller_api_live_read_only_attribute",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (tmp_path / "rejected_category_type_pairs.json").write_text(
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

    result = validate_category_type_pair(17028968, 95238, cache_dir=tmp_path)

    assert result["valid"] is False
    assert result["error_code"] == "category_type_pair_rejected_by_ozon_import"
    assert result["conflict_status"] == "metadata_live_valid_but_import_rejected"
    assert result["metadata_live_valid"] is True
    assert result["manual_review_required"] is True
    assert result["formal_mapping_allowed"] is False
    assert result["positive_pair_allowed"] is False


def test_validate_category_type_pair_rejects_type_from_other_category(tmp_path):
    (tmp_path / "category_tree.json").write_text(
        json.dumps(
            {
                "source": "ozon_seller_api",
                "cached_at": "2026-06-03T00:00:00Z",
                "categories": [
                    {
                        "description_category_id": 17028968,
                        "category_name": "Товары для животных",
                        "children": [{"type_id": 95238, "type_name": "Игрушки для кошек"}],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = validate_category_type_pair(17031139, 90406, cache_dir=tmp_path)

    assert result["verified"] is True
    assert result["valid"] is False
    assert result["error_code"] == "category_type_pair_not_in_official_tree"


def test_validate_category_type_pair_reports_unverified_without_tree_cache(tmp_path):
    result = validate_category_type_pair(17031139, 90406, cache_dir=tmp_path)

    assert result["verified"] is False
    assert result["valid"] is False
    assert result["error_code"] == "category_tree_cache_missing"


@pytest.mark.asyncio
async def test_metadata_cache_fetches_attributes_dictionary_values_and_persists_json(tmp_path):
    client = FakeOzonMetadataClient()
    cache = OzonCategoryMetadataCache(cache_dir=tmp_path, client=client)

    metadata = await cache.refresh(description_category_id=123456, type_id=98765)

    assert metadata["description_category_id"] == 123456
    assert metadata["type_id"] == 98765
    assert metadata["required_attribute_ids"] == [85, 8229]
    assert metadata["optional_attribute_ids"] == [9048]
    assert metadata["dictionary_attribute_ids"] == [85]
    assert metadata["dictionary_values"]["85"] == [
        {"id": 971082156, "value": "Нет бренда"},
        {"id": 971082157, "value": "Другое"},
    ]
    assert client.value_calls == [
        (123456, 98765, 85, 0, 5000),
        (123456, 98765, 85, 971082156, 5000),
    ]

    cache_file = tmp_path / "category_123456_type_98765.json"
    assert cache_file.exists()
    saved = json.loads(cache_file.read_text(encoding="utf-8"))
    assert saved["source"] == "ozon_seller_api"
    assert saved["cached_at"]


@pytest.mark.asyncio
async def test_metadata_cache_uses_persisted_file_without_api_call(tmp_path):
    cache_file = tmp_path / "category_123456_type_98765.json"
    cache_file.write_text(
        json.dumps(
            {
                "description_category_id": 123456,
                "type_id": 98765,
                "required_attribute_ids": [85],
                "optional_attribute_ids": [],
                "dictionary_attribute_ids": [],
                "dictionary_values": {},
                "attributes": [{"id": 85, "is_required": True}],
                "source": "ozon_seller_api",
                "cached_at": "2026-05-29T00:00:00Z",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    client = FakeOzonMetadataClient()
    cache = OzonCategoryMetadataCache(cache_dir=tmp_path, client=client)

    metadata = cache.load(description_category_id=123456, type_id=98765)

    assert metadata["required_attribute_ids"] == [85]
    assert client.attribute_calls == 0


@pytest.mark.asyncio
async def test_metadata_refresh_fails_loud_when_api_returns_no_attributes(tmp_path):
    class EmptyClient(FakeOzonMetadataClient):
        async def get_category_attributes(self, description_category_id: int, type_id: int, language: str = "RU"):
            return {"result": []}

    cache = OzonCategoryMetadataCache(cache_dir=tmp_path, client=EmptyClient())

    with pytest.raises(ValueError, match="Ozon category attributes are empty"):
        await cache.refresh(description_category_id=123456, type_id=98765)


@pytest.mark.asyncio
async def test_metadata_refresh_surfaces_api_error(tmp_path):
    class ErrorClient(FakeOzonMetadataClient):
        async def get_category_attributes(self, description_category_id: int, type_id: int, language: str = "RU"):
            return {"error": "Ozon API returned a non-JSON response"}

    cache = OzonCategoryMetadataCache(cache_dir=tmp_path, client=ErrorClient())

    with pytest.raises(ValueError, match="Ozon category attributes request failed"):
        await cache.refresh(description_category_id=123456, type_id=98765)
