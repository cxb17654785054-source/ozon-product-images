# -*- coding: utf-8 -*-
"""Tests for FM-004 broad pet-supplies remap report."""
from __future__ import annotations

import json
from pathlib import Path

from tools.build_fm004_pet_supplies_broad_remap_report import build_broad_remap_report


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_broad_remap_report_keeps_bad_pair_rejected_and_surfaces_validation_queue(tmp_path):
    candidate_report_path = tmp_path / "pet_category_type_candidates_read_only.json"
    routing_report_path = tmp_path / "semiauto_family_routing_report.json"
    output_path = tmp_path / "fm004_pet_supplies_broad_remap_report_read_only.json"

    _write_json(
        candidate_report_path,
        {
            "product_fact_profile": {
                "has_pet_toy_evidence": True,
                "has_training_evidence": True,
            },
            "candidates": [
                {
                    "description_category_id": 17028968,
                    "type_id": 95238,
                    "type_name": "Игрушка для животных",
                    "category_path": ["Товары для животных", "Товар для ухода за животными"],
                    "category_id_source": None,
                    "category_type_validation": {
                        "error_code": "category_type_pair_rejected_by_ozon_import",
                        "ozon_error_code": "description_category_has_no_description_type",
                    },
                    "semantic_flags": ["term:игрушка", "term:животн", "blocked:ozon_import_rejected_pair"],
                    "selection_flags": ["alignment:pet_toy_fact"],
                },
                {
                    "description_category_id": 17028668,
                    "type_id": 95231,
                    "type_name": "Аксессуары для дрессировки",
                    "category_path": ["Товары для животных", "Аксессуар для прогулки и дрессировки"],
                    "category_id_source": "inherited_parent",
                    "pair_safe_for_import": False,
                    "category_type_validation": {
                        "category_id_source": "inherited_parent",
                        "pair_safe_for_import": False,
                        "import_safety_error_code": "category_id_inherited_from_parent_node",
                    },
                    "semantic_flags": [
                        "term:дрессиров",
                        "term:животн",
                        "blocked:category_id_inherited_from_parent_node",
                    ],
                    "selection_flags": [],
                    "attribute_probe": {
                        "success": True,
                        "attribute_count": 28,
                        "required_attribute_count": 4,
                    },
                },
                {
                    "description_category_id": 17028668,
                    "type_id": 970000001,
                    "type_name": "Игровой аксессуар для собак",
                    "category_path": ["Товары для животных", "Аксессуар для прогулки и дрессировки"],
                    "category_id_source": "inherited_parent",
                    "pair_safe_for_import": False,
                    "category_type_validation": {
                        "category_id_source": "inherited_parent",
                        "pair_safe_for_import": False,
                        "import_safety_error_code": "category_id_inherited_from_parent_node",
                    },
                    "semantic_flags": [
                        "term:дрессиров",
                        "term:собак",
                        "term:животн",
                        "blocked:category_id_inherited_from_parent_node",
                    ],
                    "selection_flags": [],
                    "attribute_probe": {
                        "success": True,
                        "attribute_count": 28,
                        "required_attribute_count": 4,
                    },
                },
                {
                    "description_category_id": 17028967,
                    "type_id": 95182,
                    "type_name": "Шампунь для животных",
                    "category_path": ["Товары для животных", "Средство по уходу за животными"],
                    "category_id_source": "inherited_parent",
                    "semantic_flags": ["term:животн", "blocked:category_id_inherited_from_parent_node"],
                    "selection_flags": ["blocked:generic_animal_type_without_direct_product_fact"],
                    "attribute_probe": {"success": True, "attribute_count": 34, "required_attribute_count": 4},
                },
            ],
        },
    )
    _write_json(
        routing_report_path,
        {
            "family_review_queue": [
                {
                    "family_key": "игрушка_собак",
                    "affected_product_ids": [7, 8],
                    "rejected_pair": {"description_category_id": "17028968", "type_id": "95238"},
                }
            ],
            "product_fact_repair_queue": [
                {
                    "product_id": 8,
                    "missing_facts": ["price_fact", "weight_fact", "dimension_facts"],
                }
            ],
        },
    )

    report = build_broad_remap_report(
        candidate_report_path=candidate_report_path,
        routing_report_path=routing_report_path,
        output_path=output_path,
    )

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["status"] == "needs_template_validation"
    assert saved["family_coverage"]["affected_product_ids"] == [7, 8]
    assert saved["product_fact_gaps"] == [
        {"product_id": 8, "missing_facts": ["price_fact", "weight_fact", "dimension_facts"]}
    ]
    assert saved["bucket_counts"] == {
        "safe_remap_candidate": 0,
        "needs_template_validation": 2,
        "reject_remap_candidate": 2,
    }
    assert all(value is False for value in saved["safety_flags"].values())

    rejected_pairs = {
        (item["description_category_id"], item["type_id"])
        for item in saved["buckets"]["reject_remap_candidate"]
    }
    assert (17028968, 95238) in rejected_pairs
    assert (17028967, 95182) in rejected_pairs

    validation_pairs = {
        (item["description_category_id"], item["type_id"])
        for item in saved["buckets"]["needs_template_validation"]
    }
    assert validation_pairs == {(17028668, 95231), (17028668, 970000001)}
    for candidate in saved["buckets"]["needs_template_validation"]:
        assert candidate["auto_promote_allowed"] is False
        assert "category_id_inherited_from_parent_node" in candidate["import_risk_reasons"]
        assert candidate["required_evidence"] == [
            "official_xls_template_or_online_table_dynamic_validation",
            "attribute_fillability_check",
            "human_review_before_family_mapping_reuse",
        ]
