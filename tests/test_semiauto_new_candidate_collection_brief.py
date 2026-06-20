# -*- coding: utf-8 -*-
"""Tests for semi-auto new candidate collection brief."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from tools.build_semiauto_new_candidate_collection_brief import (
    build_semiauto_new_candidate_collection_brief,
)


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _write_db(path: Path, product_count: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as con:
        con.execute("create table collected_products (id integer primary key)")
        con.executemany("insert into collected_products (id) values (?)", [(idx,) for idx in range(1, product_count + 1)])


def test_new_candidate_collection_brief_requires_external_collection_when_old_pool_is_exhausted(tmp_path):
    refill_plan_path = tmp_path / "semiauto_candidate_refill_plan.json"
    db_path = tmp_path / "ozon.db"
    json_output = tmp_path / "brief.json"
    markdown_output = tmp_path / "brief.md"
    _write_db(db_path, product_count=12)
    _write_json(
        refill_plan_path,
        {
            "target_ready_for_guarded_dry_run_count": 1,
            "current_ready_for_guarded_dry_run_count": 0,
            "keep_in_family_evidence_review": [7, 8],
            "keyword_or_family_recheck_product_ids": [10],
            "do_not_locally_repair_product_ids": [3, 4, 5, 6, 9, 11, 12, 13, 14],
            "recommended_keyword_targets": [
                {
                    "keyword": "игрушка кормушка для кошек",
                    "source_product_ids": [10],
                }
            ],
            "new_candidate_requirements": {
                "minimum_new_products": 12,
            },
            "validation_command": "py tools\\run_operator_acceptance.py --output-dir data\\operator_acceptance\\NEW",
        },
    )

    brief = build_semiauto_new_candidate_collection_brief(
        refill_plan_path=refill_plan_path,
        db_path=db_path,
        json_output_path=json_output,
        markdown_output_path=markdown_output,
    )

    saved = json.loads(json_output.read_text(encoding="utf-8"))
    markdown = markdown_output.read_text(encoding="utf-8")
    assert brief["status"] == "needs_external_collection"
    assert saved["existing_collected_product_count"] == 12
    assert saved["excluded_old_product_ids"] == [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14]
    assert saved["minimum_new_products"] == 12
    assert saved["keyword_targets"] == [
        {
            "keyword": "игрушка кормушка для кошек",
            "source_product_ids": [10],
            "target_new_products": 12,
            "collection_source": "1688_local_collection",
        }
    ]
    assert saved["required_product_facts"] == [
        "price_fact",
        "weight_fact",
        "dimension_facts",
        "supplier_identity",
        "url_1688",
        "main_image_or_images",
    ]
    assert saved["must_not_use_forbidden_pair"] == {
        "description_category_id": "17028968",
        "type_id": "95238",
    }
    assert all(value is False for value in saved["safety_flags"].values())
    assert "игрушка кормушка для кошек" in markdown
    assert "Minimum new products: 12" in markdown
