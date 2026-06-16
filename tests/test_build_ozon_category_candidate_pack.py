import json
import sqlite3

import pytest

from tools.build_ozon_category_candidate_pack import (
    build_candidate_pack,
    load_product_facts,
    main,
)


def _write_cache(cache_dir):
    (cache_dir / "category_tree.json").write_text(
        json.dumps(
            {
                "source": "fixture",
                "cached_at": "2026-06-16T00:00:00Z",
                "categories": [
                    {
                        "description_category_id": 17028968,
                        "category_name": "Pet supplies",
                        "types": [
                            {"type_id": 95166, "type_name": "Automatic pet feeder"},
                            {"type_id": 95244, "type_name": "Pet bowl"},
                            {"type_id": 95238, "type_name": "Pet toy rejected LP7"},
                        ],
                    },
                    {
                        "description_category_id": 18000001,
                        "category_name": "Home storage",
                        "types": [
                            {"type_id": 180001, "type_name": "Storage box"},
                        ],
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
                        "offer_id": "PLATFORM-7",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (cache_dir / "positive_category_type_pairs.json").write_text(
        json.dumps(
            {
                "source": "seller_ui_manual_evidence",
                "pairs": [
                    {
                        "description_category_id": 17028968,
                        "type_id": 95166,
                        "seller_ui_category_path": ["Pet supplies", "Automatic pet feeder"],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (cache_dir / "category_17028968_type_95166.json").write_text(
        json.dumps(
            {
                "description_category_id": 17028968,
                "type_id": 95166,
                "required_attribute_ids": [85, 8229, 9048],
                "attributes": [{"id": 85, "is_required": True}],
                "cached_at": "2026-06-16T00:00:00Z",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def _product_facts():
    return {
        "id": 38,
        "name": "automatic pet feeder slow food bowl",
        "category": "pet supplies",
        "sku": ["green", "pink"],
        "main_sku_name": "slow feeder bowl",
        "keyword_ru": "автоматическая кормушка миска для животных",
        "weight_g": 660,
        "dimensions": {"length_cm": 24, "width_cm": 20, "height_cm": 15},
        "ozon_category_id": None,
        "ozon_attributes": {},
    }


def _write_product_db(db_path):
    with sqlite3.connect(db_path) as con:
        con.execute(
            """
            create table collected_products (
                id integer primary key,
                name text,
                category text,
                sku_options text,
                main_sku_name text,
                keyword_ru text,
                weight_g real,
                length_cm real,
                width_cm real,
                height_cm real,
                ozon_category_id integer,
                ozon_attributes text
            )
            """
        )
        con.execute(
            """
            insert into collected_products (
                id, name, category, sku_options, main_sku_name, keyword_ru,
                weight_g, length_cm, width_cm, height_cm, ozon_category_id, ozon_attributes
            ) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                38,
                "automatic pet feeder slow food bowl",
                "pet supplies",
                '["green", "pink"]',
                "slow feeder bowl",
                "автоматическая кормушка миска для животных",
                660,
                24,
                20,
                15,
                None,
                "{}",
            ),
        )


def test_build_candidate_pack_outputs_complete_candidate_structure(tmp_path):
    _write_cache(tmp_path)

    pack = build_candidate_pack(_product_facts(), cache_dir=tmp_path, top_k=5, offline=True)

    assert pack["safety_flags"] == {
        "offline": True,
        "external_api_called": False,
        "db_write_performed": False,
        "file_write_performed": False,
    }
    assert pack["candidate_count"] >= 1
    candidate = pack["candidates"][0]
    for field in [
        "rank",
        "description_category_id",
        "type_id",
        "category_name",
        "type_name",
        "score",
        "match_reasons",
        "risk_flags",
        "rejected_blacklist_hit",
        "category_type_validation",
        "attribute_metadata_available",
        "required_attribute_ids",
        "required_attribute_count",
    ]:
        assert field in candidate
    assert candidate["attribute_metadata_available"] is True
    assert candidate["required_attribute_ids"] == [85, 8229, 9048]


def test_rejected_lp7_pair_is_not_safe_candidate(tmp_path):
    _write_cache(tmp_path)

    pack = build_candidate_pack(_product_facts(), cache_dir=tmp_path, top_k=5, offline=True)
    rejected = [
        item
        for item in pack["candidates"]
        if item["description_category_id"] == 17028968 and item["type_id"] == 95238
    ]

    assert rejected
    assert rejected[0]["rejected_blacklist_hit"] is True
    assert rejected[0]["category_type_validation"]["valid"] is False
    assert "rejected_category_type_pair" in rejected[0]["risk_flags"]
    assert pack["candidates"][0]["rejected_blacklist_hit"] is False
    assert pack["rejected_blacklist_hits"][0]["description_category_id"] == 17028968
    assert pack["rejected_blacklist_hits"][0]["type_id"] == 95238


def test_inherited_category_type_candidate_preserves_import_safety_risk_flag(tmp_path):
    _write_cache(tmp_path)
    tree_path = tmp_path / "category_tree.json"
    tree = json.loads(tree_path.read_text(encoding="utf-8"))
    tree["categories"][0]["children"] = [
        {"type_id": 97667, "type_name": "Pet play complex inherited type"}
    ]
    tree_path.write_text(json.dumps(tree, ensure_ascii=False), encoding="utf-8")

    pack = build_candidate_pack(_product_facts(), cache_dir=tmp_path, top_k=10, offline=True)
    candidates = [
        item
        for item in pack["candidates"]
        if item["description_category_id"] == 17028968 and item["type_id"] == 97667
    ]

    assert candidates
    validation = candidates[0]["category_type_validation"]
    assert validation["pair_safe_for_import"] is False
    assert validation["category_id_source"] == "inherited_parent"
    assert "import_safety_review_required" in candidates[0]["risk_flags"]


def test_feeding_product_recalls_feeding_dishes_root_without_source_category(tmp_path):
    _write_cache(tmp_path)
    tree_path = tmp_path / "category_tree.json"
    tree = json.loads(tree_path.read_text(encoding="utf-8"))
    tree["categories"].append(
        {
            "description_category_id": 17028673,
            "category_name": "Pet feeding dishes",
            "types": [
                {"type_id": 95183, "type_name": "Autofeeder"},
                {"type_id": 95189, "type_name": "Pet bowl"},
            ],
        }
    )
    tree_path.write_text(json.dumps(tree, ensure_ascii=False), encoding="utf-8")

    product_facts = {
        **_product_facts(),
        "ozon_category_id": None,
        "keyword_ru": "pet autofeeder bowl",
    }
    pack = build_candidate_pack(product_facts, cache_dir=tmp_path, top_k=5, offline=True)
    ranked_pairs = [
        (candidate["description_category_id"], candidate["type_id"])
        for candidate in pack["candidates"]
    ]

    assert 17028673 in pack["cache_inputs"]["root_description_category_ids"]
    assert ranked_pairs[0] in {(17028673, 95183), (17028673, 95189)}


def test_product_38_feeding_candidates_rank_before_pet_pad_candidate(tmp_path):
    _write_cache(tmp_path)
    tree_path = tmp_path / "category_tree.json"
    tree = json.loads(tree_path.read_text(encoding="utf-8"))
    tree["categories"][0]["types"][0]["type_name"] = "Многоразовая пеленка для животных"
    tree["categories"].append(
        {
            "description_category_id": 17028673,
            "category_name": "Посуда для животных",
            "types": [
                {"type_id": 95183, "type_name": "Автокормушка"},
                {"type_id": 95189, "type_name": "Миска для животных"},
            ],
        }
    )
    tree_path.write_text(json.dumps(tree, ensure_ascii=False), encoding="utf-8")

    product_facts = {
        **_product_facts(),
        "ozon_category_id": 17028673,
        "keyword_ru": "автокормушка миска для животных",
    }
    pack = build_candidate_pack(product_facts, cache_dir=tmp_path, top_k=5, offline=True)
    ranked_pairs = [
        (candidate["description_category_id"], candidate["type_id"])
        for candidate in pack["candidates"]
    ]
    feeding_pairs = {(17028673, 95183), (17028673, 95189)}
    pet_pad_pair = (17028968, 95166)

    assert ranked_pairs[0] in feeding_pairs
    assert min(ranked_pairs.index(pair) for pair in feeding_pairs if pair in ranked_pairs) < ranked_pairs.index(
        pet_pad_pair
    )


def test_load_product_facts_reads_single_product_row_read_only(tmp_path):
    db_path = tmp_path / "ozon.db"
    _write_product_db(db_path)

    facts = load_product_facts(38, db_path=db_path)

    assert facts["id"] == 38
    assert facts["sku"] == ["green", "pink"]
    assert facts["dimensions"] == {"length_cm": 24.0, "width_cm": 20.0, "height_cm": 15.0}
    assert facts["ozon_attributes"] == {}


def test_cli_stdout_only_does_not_write_files(tmp_path, capsys):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    _write_cache(cache_dir)
    db_path = tmp_path / "ozon.db"
    _write_product_db(db_path)
    before = sorted(path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*"))

    exit_code = main(
        [
            "--product-id",
            "38",
            "--top-k",
            "5",
            "--offline",
            "--db-path",
            str(db_path),
            "--cache-dir",
            str(cache_dir),
        ]
    )

    after = sorted(path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*"))
    assert exit_code == 0
    assert after == before
    payload = json.loads(capsys.readouterr().out)
    assert payload["product_facts"]["id"] == 38
    assert payload["candidate_count"] >= 1


def test_online_mode_is_rejected(tmp_path):
    _write_cache(tmp_path)

    with pytest.raises(ValueError, match="offline"):
        build_candidate_pack(_product_facts(), cache_dir=tmp_path, top_k=5, offline=False)
