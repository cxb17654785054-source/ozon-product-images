# -*- coding: utf-8 -*-
"""Tests for the 1688 collection blocker report."""
from __future__ import annotations

import json
from pathlib import Path

from tools.build_semiauto_1688_collection_blocker_report import (
    build_semiauto_1688_collection_blocker_report,
)


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_collection_blocker_report_stops_search_page_loop_and_preserves_safe_next_route(tmp_path):
    probe_report = tmp_path / "probe.json"
    detail_brief = tmp_path / "detail_brief.json"
    validation_report = tmp_path / "validation.json"
    json_output = tmp_path / "blocker.json"
    markdown_output = tmp_path / "blocker.md"
    _write_json(
        probe_report,
        {
            "status": "blocked",
            "candidate_count": 0,
            "blockers": ["no_1688_candidates_parsed"],
        },
    )
    _write_json(
        detail_brief,
        {
            "status": "awaiting_1688_detail_page_facts",
            "slot_count": 12,
            "ready_slot_count": 0,
        },
    )
    _write_json(
        validation_report,
        {
            "status": "blocked",
            "candidate_count": 12,
            "ready_for_local_import_count": 0,
            "blocked_count": 12,
        },
    )

    report = build_semiauto_1688_collection_blocker_report(
        probe_report_path=probe_report,
        detail_brief_path=detail_brief,
        validation_report_path=validation_report,
        json_output_path=json_output,
        markdown_output_path=markdown_output,
    )

    saved = json.loads(json_output.read_text(encoding="utf-8"))
    markdown = markdown_output.read_text(encoding="utf-8")
    assert report["status"] == "blocked"
    assert saved["decision"] == "stop_search_page_scraping_and_collect_real_1688_detail_page_facts"
    assert saved["validation_snapshot"] == {
        "status": "blocked",
        "candidate_count": 12,
        "ready_for_local_import_count": 0,
        "blocked_count": 12,
    }
    assert "do not scrape 1688 search result shell pages as product facts" in saved["do_not_repeat"]
    assert saved["alternatives_after_two_failed_routes"][0]["route"] == "manual_detail_page_paste"
    assert saved["alternatives_after_two_failed_routes"][0]["recommendation"] == "recommended_now"
    assert all(value is False for value in saved["safety_flags"].values())
    assert "Stop" not in markdown
    assert "stop_search_page_scraping" in markdown
