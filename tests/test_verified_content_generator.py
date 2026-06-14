import json

from app.models.collected_product import CollectedProduct
from app.services.verified_content_generator import generate_verified_content


def make_product(**overrides):
    data = {
        "id": 77,
        "name": "宠物玩具",
        "category": "pet",
        "keyword_ru": "",
        "weight_g": 42,
        "length_cm": 14.5,
        "width_cm": 5.5,
        "height_cm": 5.5,
        "ozon_attributes": json.dumps(
            {
                "_type_id": 98765,
                "_required_attribute_ids": [85, 8229],
                "8229": "пластик",
                "1001": "для кошек",
            },
            ensure_ascii=False,
        ),
        "pipeline_result": json.dumps(
            {
                "steps": [
                    {
                        "step": 1,
                        "data": {
                            "keyword_candidates": [
                                {
                                    "keyword": "игрушка без спроса",
                                    "source": "generated",
                                    "topvisor_search_volume": 0,
                                }
                            ]
                        },
                    }
                ]
            },
            ensure_ascii=False,
        ),
    }
    data.update(overrides)
    return CollectedProduct(**data)


def test_verified_content_uses_search_volume_backed_keyword_plan_primary():
    product = make_product(
        pipeline_result=json.dumps(
            {
                "steps": [
                    {
                        "step": 1,
                        "data": {
                            "keyword": "пеленки для животных",
                            "search_count": 1369,
                            "conversion_rate": 1.0,
                            "data_source": "ozon_seller_cdp",
                        },
                    }
                ]
            },
            ensure_ascii=False,
        )
    )
    keyword_plan = {
        "primary_keyword": "когтеточка для кошек",
        "primary_keyword_source": "topvisor_related",
        "topvisor_search_volume": 578370,
        "search_volume_backed": True,
    }

    content, report = generate_verified_content(product, keyword_plan=keyword_plan)

    assert not report["blockers"]
    assert report["verified_keywords_used"][0] == "когтеточка для кошек"
    assert report["keyword_search_counts"]["когтеточка для кошек"] == 578370
    assert "когтеточка для кошек" in content["title"].lower()
    assert "когтеточка для кошек" in content["description"].lower()
    assert "пеленки для животных" not in content["title"].lower()
    assert "пеленки для животных" not in content["description"].lower()


def test_verified_content_rejects_unverified_keyword_plan_primary():
    product = make_product()
    keyword_plan = {
        "primary_keyword": "ai keyword",
        "primary_keyword_source": "unverified_fallback",
        "topvisor_search_volume": 0,
        "search_volume_backed": False,
    }

    content, report = generate_verified_content(product, keyword_plan=keyword_plan)

    assert content == {}
    assert report["blockers"]
    assert report["verified_keywords_used"] == []


def test_verified_content_uses_ozon_attribute_value_dicts_for_short_primary_keyword():
    product = make_product(
        ozon_attributes=json.dumps(
            {
                "_type_id": 90406,
                "_required_attribute_ids": [85, 470, 472],
                "470": [{"value": "Для кошек"}],
                "472": [{"value": "Игрушка"}],
                "2000": [{"value": "42 г"}],
            },
            ensure_ascii=False,
        )
    )
    keyword_plan = {
        "primary_keyword": "для кошек",
        "primary_keyword_source": "topvisor_related",
        "topvisor_search_volume": 578370,
        "search_volume_backed": True,
    }

    content, report = generate_verified_content(product, keyword_plan=keyword_plan)

    assert not report["blockers"]
    assert "title" in content
    assert len(content["title"]) >= 20
    assert "для кошек" in content["title"].lower()
    assert "игрушка" in content["title"].lower()
    assert "не содержит" not in content["title"].lower()


def test_verified_content_filters_stale_audience_attributes_against_verified_primary_keyword():
    product = make_product(
        ozon_attributes=json.dumps(
            {
                "_type_id": 90406,
                "_required_attribute_ids": [85, 470, 472],
                "470": [{"value": "для кошек"}],
                "472": [{"value": "Игрушка"}],
                "8229": [{"value": "пластик"}],
            },
            ensure_ascii=False,
        ),
        title_ru_seo="для кошек, Игрушка, 42 г",
        rich_description="Старое описание для кошек.",
    )
    keyword_plan = {
        "primary_keyword": "игрушка для собак",
        "primary_keyword_source": "ozon_seller_evidence",
        "topvisor_search_volume": 0,
        "search_volume_backed": True,
        "core_terms": [
            {
                "term": "игрушка для собак",
                "source": "ozon_seller_evidence",
                "search_volume": 8712,
            }
        ],
    }

    content, report = generate_verified_content(product, keyword_plan=keyword_plan)

    combined = " ".join(
        [
            content.get("title", ""),
            content.get("description", ""),
            " ".join(content.get("selling_points", [])),
        ]
    ).lower()
    assert not report["blockers"]
    assert content["title"].lower().startswith("игрушка для собак")
    assert "игрушка для собак" in content["description"].lower()
    assert "для кошек" not in combined
    assert not any("\u4e00" <= char <= "\u9fff" for char in combined)
