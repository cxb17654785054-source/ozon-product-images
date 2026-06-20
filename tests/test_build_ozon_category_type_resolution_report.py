import json

from tools.build_ozon_category_type_resolution_report import build_report


def test_category_type_resolution_report_tool_writes_read_only_full_tree_report(tmp_path):
    preflight_dir = tmp_path / "listing_preflight"
    package_dir = preflight_dir / "LP-HOME-1"
    package_dir.mkdir(parents=True)
    (package_dir / "payload.json").write_text(
        json.dumps({"name": "контейнер для хранения, 20 x 10 x 8 см"}, ensure_ascii=False),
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
                        "types": [{"type_name": "Игрушка для животных", "type_id": 95238}],
                    },
                    {
                        "description_category_id": 18000002,
                        "category_name": "Хранение вещей",
                        "types": [{"type_name": "Контейнер для хранения", "type_id": 180001}],
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    report = build_report(
        run_id="LP-HOME-1",
        preflight_dir=preflight_dir,
        cache_dir=cache_dir,
    )

    output_path = package_dir / "category_type_resolution_report_read_only.json"
    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["selection_status"] == "recommended"
    assert saved["read_only"] is True
    assert saved["recommended_candidate"]["description_category_id"] == 18000002
    assert saved["recommended_candidate"]["type_id"] == 180001
    assert saved["safety_flags"]["ozon_write_performed"] is False
