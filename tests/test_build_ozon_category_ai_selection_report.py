import json

from tools.build_ozon_category_ai_selection_report import build_report


def test_ai_selection_report_tool_writes_read_only_hard_gate_report(tmp_path):
    preflight_dir = tmp_path / "listing_preflight"
    package_dir = preflight_dir / "LP-7-20260603121221"
    package_dir.mkdir(parents=True)
    (package_dir / "payload.json").write_text(
        json.dumps({"name": "игрушка для собак, 14 x 5 x 5 см"}, ensure_ascii=False),
        encoding="utf-8",
    )
    ai_topk_path = package_dir / "category_ai_topk.json"
    ai_topk_path.write_text(
        json.dumps(
            [{"description_category_id": 999, "type_id": 888, "confidence": 0.99}],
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
                "categories": [
                    {
                        "description_category_id": 17027487,
                        "category_name": "Товары для животных",
                        "types": [{"type_name": "Кликер для животных", "type_id": 111}],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    report = build_report(
        run_id="LP-7-20260603121221",
        preflight_dir=preflight_dir,
        cache_dir=cache_dir,
        ai_topk_path=ai_topk_path,
    )

    output_path = package_dir / "category_ai_selection_report_read_only.json"
    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["selection_status"] == "blocked"
    assert saved["read_only"] is True
    assert saved["safety_flags"]["ozon_write_performed"] is False
    assert saved["gated_candidates"][0]["gate_status"] == "blocked"
    assert "category_type_pair_not_in_official_tree" in saved["gated_candidates"][0]["block_reasons"]
