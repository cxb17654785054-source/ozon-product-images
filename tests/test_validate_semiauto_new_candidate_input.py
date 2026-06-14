# -*- coding: utf-8 -*-
"""Tests for validating filled semi-auto 1688 candidate input."""
from __future__ import annotations

import json
from pathlib import Path

from tools.validate_semiauto_new_candidate_input import validate_semiauto_new_candidate_input


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _candidate(slot: int) -> dict:
    return {
        "slot": slot,
        "target_keyword_ru": "игрушка кормушка для кошек",
        "name": f"1688 candidate {slot}",
        "category": "pet feeder toy",
        "price_cny": 12.5,
        "weight_g": 180,
        "length_cm": 12,
        "width_cm": 8,
        "height_cm": 6,
        "supplier": "real 1688 supplier",
        "url_1688": f"https://detail.1688.com/offer/{1000 + slot}.html",
        "main_image": f"https://cbu01.alicdn.com/img/{slot}.jpg",
        "images": [],
        "description": "source-backed candidate facts",
    }


def _input(candidates: list[dict]) -> dict:
    return {
        "status": "awaiting_real_1688_candidate_facts",
        "read_only": True,
        "excluded_old_product_ids": [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14],
        "must_not_use_forbidden_pair": {"description_category_id": "17028968", "type_id": "95238"},
        "candidates": candidates,
        "safety_flags": {
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
            "account_write_performed": False,
            "final_upload_performed": False,
            "db_write_performed": False,
            "api_key_or_cookie_read": False,
        },
    }


def test_blocks_empty_or_unfilled_candidate_template(tmp_path):
    input_path = tmp_path / "input.json"
    output_path = tmp_path / "report.json"
    candidates = [_candidate(slot) for slot in range(1, 13)]
    candidates[0]["price_cny"] = None
    candidates[1]["weight_g"] = 0
    candidates[2]["length_cm"] = None
    candidates[3]["supplier"] = ""
    candidates[4]["url_1688"] = "https://example.com/not-1688"
    candidates[5]["main_image"] = ""
    candidates[5]["images"] = []
    candidates[6]["product_id"] = 7
    candidates[7]["description_category_id"] = 17028968
    candidates[7]["type_id"] = 95238
    _write_json(input_path, _input(candidates))

    report = validate_semiauto_new_candidate_input(input_path=input_path, output_path=output_path)

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["status"] == "blocked"
    assert saved["candidate_count"] == 12
    assert saved["ready_for_local_import_count"] == 4
    assert "slot_1:price_fact_missing" in saved["blockers"]
    assert "slot_2:weight_fact_missing" in saved["blockers"]
    assert "slot_3:dimension_length_missing" in saved["blockers"]
    assert "slot_4:supplier_identity_missing" in saved["blockers"]
    assert "slot_5:url_1688_invalid" in saved["blockers"]
    assert "slot_6:main_image_or_images_missing" in saved["blockers"]
    assert "slot_7:old_product_id_reused" in saved["blockers"]
    assert "slot_8:forbidden_pair_17028968_95238" in saved["blockers"]
    assert saved["safety_flags"]["db_write_performed"] is False


def test_marks_ready_only_when_12_new_candidates_have_required_facts(tmp_path):
    input_path = tmp_path / "input.json"
    output_path = tmp_path / "report.json"
    _write_json(input_path, _input([_candidate(slot) for slot in range(1, 13)]))

    report = validate_semiauto_new_candidate_input(input_path=input_path, output_path=output_path)

    assert report["status"] == "ready_for_local_import"
    assert report["candidate_count"] == 12
    assert report["ready_for_local_import_count"] == 12
    assert report["blocked_count"] == 0
    assert report["blockers"] == []
    assert all(value is False for value in report["safety_flags"].values())


def test_blocks_safety_flag_drift_before_import(tmp_path):
    input_path = tmp_path / "input.json"
    output_path = tmp_path / "report.json"
    source = _input([_candidate(slot) for slot in range(1, 13)])
    source["safety_flags"]["db_write_performed"] = True
    _write_json(input_path, source)

    report = validate_semiauto_new_candidate_input(input_path=input_path, output_path=output_path)

    assert report["status"] == "blocked"
    assert "safety_flag_must_remain_false:db_write_performed" in report["blockers"]
