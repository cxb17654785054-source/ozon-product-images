# -*- coding: utf-8 -*-
"""Tests for merging manual/browser-collected 1688 facts into the refill template."""
from __future__ import annotations

import json
from pathlib import Path

from tools.merge_semiauto_new_candidate_intake import (
    build_empty_manual_intake,
    merge_semiauto_new_candidate_intake,
)


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _template() -> dict:
    return {
        "status": "awaiting_real_1688_candidate_facts",
        "candidate_count": 2,
        "candidates": [
            {
                "slot": 1,
                "target_keyword_ru": "игрушка кормушка для кошек",
                "name": "",
                "price_cny": None,
                "weight_g": None,
                "length_cm": None,
                "width_cm": None,
                "height_cm": None,
                "supplier": "",
                "url_1688": "",
                "main_image": "",
                "images": [],
            },
            {
                "slot": 2,
                "target_keyword_ru": "игрушка кормушка для кошек",
                "name": "",
                "price_cny": None,
                "weight_g": None,
                "length_cm": None,
                "width_cm": None,
                "height_cm": None,
                "supplier": "",
                "url_1688": "",
                "main_image": "",
                "images": [],
            },
        ],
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


def test_build_empty_manual_intake_from_template_slots(tmp_path):
    template_path = tmp_path / "template.json"
    intake_path = tmp_path / "manual_intake.json"
    _write_json(template_path, _template())

    intake = build_empty_manual_intake(template_path=template_path, output_path=intake_path)

    saved = json.loads(intake_path.read_text(encoding="utf-8"))
    assert intake["status"] == "awaiting_manual_or_browser_1688_facts"
    assert saved["candidate_count"] == 2
    assert saved["candidates"][0]["slot"] == 1
    assert saved["candidates"][0]["target_keyword_ru"] == "игрушка кормушка для кошек"
    assert saved["safety_flags"]["db_write_performed"] is False


def test_merge_manual_intake_preserves_template_shape_and_requires_later_validation(tmp_path):
    template_path = tmp_path / "template.json"
    intake_path = tmp_path / "manual_intake.json"
    output_path = tmp_path / "merged_template.json"
    report_path = tmp_path / "merge_report.json"
    _write_json(template_path, _template())
    _write_json(
        intake_path,
        {
            "candidates": [
                {
                    "slot": 1,
                    "name": "猫咪漏食球",
                    "category": "宠物漏食玩具",
                    "price_cny": 13.8,
                    "weight_g": 180,
                    "length_cm": 8,
                    "width_cm": 8,
                    "height_cm": 8,
                    "supplier": "1688 real supplier",
                    "url_1688": "https://detail.1688.com/offer/123.html",
                    "main_image": "https://cbu01.alicdn.com/img/123.jpg",
                    "images": ["https://cbu01.alicdn.com/img/123.jpg"],
                    "source_notes": "browser detail page facts",
                }
            ]
        },
    )

    report = merge_semiauto_new_candidate_intake(
        template_path=template_path,
        intake_path=intake_path,
        output_path=output_path,
        report_path=report_path,
    )

    merged = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["status"] == "merged_pending_validation"
    assert report["merged_slots"] == [1]
    assert merged["status"] == "manual_intake_merged_pending_validation"
    assert merged["candidates"][0]["name"] == "猫咪漏食球"
    assert merged["candidates"][0]["target_keyword_ru"] == "игрушка кормушка для кошек"
    assert merged["candidates"][1]["name"] == ""
    assert merged["next_validation_step"] == "run tools/validate_semiauto_new_candidate_input.py before any local SQLite import"
    assert merged["safety_flags"]["db_write_performed"] is False
    assert report["safety_flags"]["ozon_write_performed"] is False
