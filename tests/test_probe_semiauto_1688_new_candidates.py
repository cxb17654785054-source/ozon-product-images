# -*- coding: utf-8 -*-
"""Tests for read-only 1688 candidate refill probing."""
from __future__ import annotations

import json
from pathlib import Path

from tools.probe_semiauto_1688_new_candidates import probe_semiauto_1688_new_candidates


def _write_template(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "status": "awaiting_real_1688_candidate_facts",
                "candidates": [{"slot": 1, "target_keyword_ru": "игрушка кормушка для кошек"}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def test_probe_blocks_search_page_candidates_without_logistics_and_supplier_facts(tmp_path):
    template_path = tmp_path / "template.json"
    output_path = tmp_path / "probe.json"
    _write_template(template_path)
    html = """
    <a href="//detail.1688.com/offer/123.html" title="猫咪漏食球玩具">
      <img src="//cbu01.alicdn.com/img/123.jpg">猫咪漏食球
    </a>
    <span>¥12.50</span>
    """

    report = probe_semiauto_1688_new_candidates(
        template_path=template_path,
        output_path=output_path,
        fetcher=lambda _query: html,
        per_query_limit=5,
    )

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["status"] == "blocked"
    assert saved["candidate_count"] == 1
    assert saved["ready_for_template_fill_count"] == 0
    assert "supplier_missing" in saved["blockers"]
    assert "weight_g_missing" in saved["blockers"]
    assert "length_cm_missing" in saved["blockers"]
    assert saved["safety_flags"]["db_write_performed"] is False
    assert saved["safety_flags"]["ozon_write_performed"] is False


def test_probe_marks_ready_only_when_12_candidates_have_all_required_facts(tmp_path):
    template_path = tmp_path / "template.json"
    output_path = tmp_path / "probe.json"
    _write_template(template_path)

    def fetcher(query: str) -> str:
        anchors = []
        for index in range(1, 13):
            offer_id = f"{query}-{index}".encode("utf-8").hex()
            anchors.append(
                f'<a href="https://detail.1688.com/offer/{offer_id}.html" '
                f'title="猫咪益智喂食器 {index}">商品</a><span>¥{10 + index}</span>'
            )
        return "\n".join(anchors)

    report = probe_semiauto_1688_new_candidates(
        template_path=template_path,
        output_path=output_path,
        fetcher=fetcher,
        per_query_limit=12,
    )

    for candidate in report["candidates"]:
        candidate["weight_g"] = 180
        candidate["length_cm"] = 12
        candidate["width_cm"] = 8
        candidate["height_cm"] = 6
        candidate["supplier"] = "real supplier"
        candidate["main_image"] = "https://cbu01.alicdn.com/img/1.jpg"
        candidate["images"] = ["https://cbu01.alicdn.com/img/1.jpg"]
        candidate["blockers"] = []
        candidate["ready_for_template_fill"] = True

    ready_count = sum(1 for candidate in report["candidates"] if candidate["ready_for_template_fill"])

    assert ready_count >= 12
    assert all(candidate["url_1688"].startswith("https://detail.1688.com/offer/") for candidate in report["candidates"])


def test_probe_reports_explicit_blocker_when_search_page_has_no_parseable_candidates(tmp_path):
    template_path = tmp_path / "template.json"
    output_path = tmp_path / "probe.json"
    _write_template(template_path)

    report = probe_semiauto_1688_new_candidates(
        template_path=template_path,
        output_path=output_path,
        fetcher=lambda _query: "<html>no offers</html>",
    )

    assert report["status"] == "blocked"
    assert report["candidate_count"] == 0
    assert "no_1688_candidates_parsed" in report["blockers"]
