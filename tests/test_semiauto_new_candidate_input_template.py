# -*- coding: utf-8 -*-
"""Tests for the semi-auto new candidate input template."""
from __future__ import annotations

import json
from pathlib import Path

from tools.build_semiauto_new_candidate_input_template import build_semiauto_new_candidate_input_template


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_builds_read_only_candidate_slots_from_collection_brief(tmp_path):
    brief_path = tmp_path / "brief.json"
    output_path = tmp_path / "template.json"
    _write_json(
        brief_path,
        {
            "minimum_new_products": 12,
            "excluded_old_product_ids": [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14],
            "required_product_facts": [
                "price_fact",
                "weight_fact",
                "dimension_facts",
                "supplier_identity",
                "url_1688",
                "main_image_or_images",
            ],
            "must_not_use_forbidden_pair": {"description_category_id": "17028968", "type_id": "95238"},
            "keyword_targets": [
                {
                    "keyword": "игрушка кормушка для кошек",
                    "target_new_products": 12,
                }
            ],
        },
    )

    template = build_semiauto_new_candidate_input_template(brief_path=brief_path, output_path=output_path)

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert template["status"] == "awaiting_real_1688_candidate_facts"
    assert saved["read_only"] is True
    assert saved["candidate_count"] == 12
    assert saved["excluded_old_product_ids"] == [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14]
    assert saved["must_not_use_forbidden_pair"] == {"description_category_id": "17028968", "type_id": "95238"}
    assert all(value is False for value in saved["safety_flags"].values())
    assert saved["candidates"][0]["slot"] == 1
    assert saved["candidates"][0]["target_keyword_ru"] == "игрушка кормушка для кошек"
    assert saved["candidates"][0]["price_cny"] is None
    assert saved["candidates"][0]["images"] == []
    assert saved["candidates"][-1]["slot"] == 12
