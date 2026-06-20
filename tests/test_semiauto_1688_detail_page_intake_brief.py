# -*- coding: utf-8 -*-
"""Tests for the 1688 detail-page intake brief."""
from __future__ import annotations

import json
from pathlib import Path

from tools.build_semiauto_1688_detail_page_intake_brief import (
    build_semiauto_1688_detail_page_intake_brief,
)


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_detail_page_intake_brief_keeps_empty_slots_blocked_and_points_to_detail_pages(tmp_path):
    manual_intake = tmp_path / "manual_intake.json"
    probe_report = tmp_path / "probe.json"
    json_output = tmp_path / "brief.json"
    markdown_output = tmp_path / "brief.md"
    _write_json(
        manual_intake,
        {
            "candidates": [
                {
                    "slot": 1,
                    "target_keyword_ru": "игрушка кормушка для кошек",
                    "name": "",
                    "category": "",
                    "price_cny": None,
                    "weight_g": None,
                    "length_cm": None,
                    "width_cm": None,
                    "height_cm": None,
                    "supplier": "",
                    "url_1688": "",
                    "main_image": "",
                }
            ]
        },
    )
    _write_json(
        probe_report,
        {
            "status": "blocked",
            "candidate_count": 0,
            "blockers": ["no_1688_candidates_parsed"],
        },
    )

    brief = build_semiauto_1688_detail_page_intake_brief(
        manual_intake_path=manual_intake,
        probe_report_path=probe_report,
        json_output_path=json_output,
        markdown_output_path=markdown_output,
    )

    saved = json.loads(json_output.read_text(encoding="utf-8"))
    markdown = markdown_output.read_text(encoding="utf-8")
    assert brief["status"] == "awaiting_1688_detail_page_facts"
    assert saved["slot_count"] == 1
    assert saved["ready_slot_count"] == 0
    assert saved["slot_checklist"][0]["missing_fields"] == [
        "name",
        "category",
        "price_cny",
        "weight_g",
        "length_cm",
        "width_cm",
        "height_cm",
        "supplier",
        "url_1688",
        "main_image",
    ]
    assert "search probe status=blocked" in saved["search_page_probe_summary"]
    assert "Open real 1688 detail pages" in markdown
    assert all(value is False for value in saved["safety_flags"].values())
