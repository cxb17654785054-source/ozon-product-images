import json

import pytest

from tools.build_pet_category_type_candidate_report import build_report


@pytest.mark.asyncio
async def test_pet_candidate_report_walks_children_leaves_and_excludes_rejected_pair(tmp_path, monkeypatch):
    preflight_dir = tmp_path / "listing_preflight"
    package_dir = preflight_dir / "LP-7-20260603121221"
    package_dir.mkdir(parents=True)
    (package_dir / "payload.json").write_text(
        json.dumps(
            {
                "offer_id": "PLATFORM-7",
                "name": "игровой комплекс для собак, 80 x 50 x 50 см",
                "description_category_id": 17028968,
                "type_id": 95238,
                "depth": 80,
                "width": 50,
                "height": 50,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    cache_dir = tmp_path / "ozon_metadata"
    cache_dir.mkdir()
    (cache_dir / "category_tree.json").write_text(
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
                                    {
                                        "description_category_id": 17028968,
                                        "type_name": "Игровой комплекс для животных",
                                        "type_id": 97667,
                                    },
                                ],
                            }
                        ],
                    },
                    {
                        "description_category_id": 17028973,
                        "category_name": "Игрушки",
                        "children": [{"type_name": "Мягкая игрушка", "type_id": 92851}],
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

    async def fake_probe(_cache, candidates, _limit):
        for candidate in candidates:
            candidate["attribute_probe"] = {
                "success": candidate["type_id"] != 95238,
                "endpoint": "v1/description-category/attribute",
                "attribute_count": 3 if candidate["type_id"] != 95238 else 0,
            }

    monkeypatch.setattr("tools.build_pet_category_type_candidate_report._probe_attributes", fake_probe)

    report = await build_report(
        run_id="LP-7-20260603121221",
        preflight_dir=preflight_dir,
        cache_dir=cache_dir,
    )

    assert report["read_only"] is True
    assert report["candidate_count"] == 2
    assert report["safe_candidate_count"] == 1
    assert report["recommended_candidate"]["type_id"] == 97667
    assert report["recommended_candidate"]["description_category_id"] == 17028968
    assert report["safety_flags"]["ozon_write_performed"] is False
    assert report["safety_flags"]["children_toys_replacement_allowed"] is False
    rejected = [item for item in report["candidates"] if item["type_id"] == 95238][0]
    assert "blocked:ozon_import_rejected_pair" in rejected["semantic_flags"]

    saved = json.loads((package_dir / "pet_category_type_candidates_read_only.json").read_text(encoding="utf-8"))
    assert saved["recommended_candidate"]["type_id"] == 97667
    assert report["candidate_block_summary"]["safe_candidate_count"] == 1
    assert report["candidate_block_summary"]["category_id_source_counts"]["explicit_type_node"] == 1
    assert report["candidate_block_summary"]["validation_error_counts"]["category_type_pair_rejected_by_ozon_import"] == 1


@pytest.mark.asyncio
async def test_pet_candidate_report_blocks_play_complex_for_small_dog_toy_without_product_facts(tmp_path, monkeypatch):
    preflight_dir = tmp_path / "listing_preflight"
    package_dir = preflight_dir / "LP-7-20260603121221"
    package_dir.mkdir(parents=True)
    (package_dir / "payload.json").write_text(
        json.dumps(
            {
                "offer_id": "PLATFORM-7",
                "name": "игрушка для собак, 14 x 5 x 5 см",
                "description_category_id": 17028968,
                "type_id": 95238,
                "depth": 14,
                "width": 5,
                "height": 5,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    cache_dir = tmp_path / "ozon_metadata"
    cache_dir.mkdir()
    (cache_dir / "category_tree.json").write_text(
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
                                    {"type_name": "Тоннель для животных", "type_id": 970944599},
                                ],
                            },
                            {
                                "description_category_id": 17028668,
                                "category_name": "Дрессировка животных",
                                "children": [{"type_name": "Аксессуары для дрессировки", "type_id": 95231}],
                            },
                        ],
                    },
                    {
                        "description_category_id": 17028973,
                        "category_name": "Игрушки",
                        "children": [{"type_name": "Мягкая игрушка", "type_id": 92851}],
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

    async def fake_probe(_cache, candidates, _limit):
        for candidate in candidates:
            candidate["attribute_probe"] = {
                "success": candidate["type_id"] != 95238,
                "endpoint": "v1/description-category/attribute",
                "attribute_count": 3 if candidate["type_id"] != 95238 else 0,
            }

    monkeypatch.setattr("tools.build_pet_category_type_candidate_report._probe_attributes", fake_probe)

    report = await build_report(
        run_id="LP-7-20260603121221",
        preflight_dir=preflight_dir,
        cache_dir=cache_dir,
    )

    assert report["selection_status"] == "blocked"
    assert report["recommended_candidate"] is None
    assert report["safe_candidate_count"] == 0
    assert "no_candidate_passed_strict_product_fact_alignment" in report["blocking_reasons"]
    play_complex = [item for item in report["candidates"] if item["type_id"] == 97667][0]
    assert "blocked:play_complex_without_product_fact" in play_complex["selection_flags"]
    assert "blocked:play_complex_too_large_for_small_item_facts" in play_complex["selection_flags"]
    tunnel = [item for item in report["candidates"] if item["type_id"] == 970944599][0]
    assert "blocked:tunnel_without_product_fact" in tunnel["selection_flags"]

    saved = json.loads((package_dir / "pet_category_type_candidates_read_only.json").read_text(encoding="utf-8"))
    assert saved["selection_status"] == "blocked"
    assert saved["recommended_candidate"] is None
    summary = saved["candidate_block_summary"]
    assert summary["safe_candidate_count"] == 0
    assert summary["selection_flag_counts"]["blocked:play_complex_without_product_fact"] == 1
    assert summary["selection_flag_counts"]["blocked:tunnel_without_product_fact"] == 1
    assert summary["semantic_flag_counts"]["blocked:ozon_import_rejected_pair"] == 1
    brief = saved["manual_category_selection_brief"]
    assert brief["action_required"] == "manual_seller_category_selection"
    assert brief["offer_id"] == "PLATFORM-7"
    assert brief["current_bad_pair"] == {"description_category_id": 17028968, "type_id": 95238}
    assert brief["product_facts"]["name"] == "игрушка для собак, 14 x 5 x 5 см"
    assert brief["product_facts"]["dimensions_cm"] == {"depth": 14, "width": 5, "height": 5}
    assert brief["automation_blocked_reason"] == "no_safe_importable_category_type_pair"
    assert brief["required_manual_evidence"] == [
        "Exact Seller UI category path for this dog toy product.",
        "Exact Seller UI type name or official metadata endpoint response for the selected pair.",
        "Read-only attribute metadata probe proving the pair accepts required attributes.",
    ]
    assert brief["safety_flags"]["ozon_write_performed"] is False
    assert brief["top_blocked_candidates"][0]["type_id"] == 95238
    assert "category_type_pair_rejected_by_ozon_import" in brief["top_blocked_candidates"][0]["block_reasons"]


@pytest.mark.asyncio
async def test_pet_candidate_report_does_not_recommend_inherited_category_id_pair(tmp_path, monkeypatch):
    preflight_dir = tmp_path / "listing_preflight"
    package_dir = preflight_dir / "LP-7-20260603121221"
    package_dir.mkdir(parents=True)
    (package_dir / "payload.json").write_text(
        json.dumps(
            {
                "offer_id": "PLATFORM-7",
                "name": "игровой комплекс для собак, 80 x 50 x 50 см",
                "description_category_id": 17028968,
                "type_id": 95238,
                "depth": 80,
                "width": 50,
                "height": 50,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    cache_dir = tmp_path / "ozon_metadata"
    cache_dir.mkdir()
    (cache_dir / "category_tree.json").write_text(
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

    async def fake_probe(_cache, candidates, _limit):
        for candidate in candidates:
            candidate["attribute_probe"] = {
                "success": True,
                "endpoint": "v1/description-category/attribute",
                "attribute_count": 3,
            }

    monkeypatch.setattr("tools.build_pet_category_type_candidate_report._probe_attributes", fake_probe)

    report = await build_report(
        run_id="LP-7-20260603121221",
        preflight_dir=preflight_dir,
        cache_dir=cache_dir,
    )

    assert report["selection_status"] == "blocked"
    assert report["safe_candidate_count"] == 0
    assert report["recommended_candidate"] is None
    candidate = report["candidates"][0]
    assert candidate["category_id_source"] == "inherited_parent"
    assert candidate["pair_safe_for_import"] is False
    assert "blocked:category_id_inherited_from_parent_node" in candidate["semantic_flags"]
    assert report["candidate_block_summary"]["category_id_source_counts"]["inherited_parent"] == 1
    assert report["candidate_block_summary"]["semantic_flag_counts"]["blocked:category_id_inherited_from_parent_node"] == 1
    assert report["candidate_block_summary"]["import_safety_counts"]["unsafe_for_import"] == 1
