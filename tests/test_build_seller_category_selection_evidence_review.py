import json

from tools.build_seller_category_selection_evidence_review import (
    build_seller_category_selection_evidence_review,
    main,
)
from tools.build_seller_category_tree_path_snapshot_read_only import (
    build_seller_category_tree_path_snapshot,
)
from tools.capture_seller_category_selection_read_only import (
    _network_record_is_interesting,
    _network_summary,
    _trim_records,
)
from tools.probe_seller_tree_search_read_only import summarize_search_payload
from tools.probe_seller_tree_search_read_only import validate_seller_tree_search_candidate_pairs


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_seller_category_selection_review_blocks_empty_read_only_ui_artifacts(tmp_path):
    run_dir = tmp_path / "listing_preflight" / "LP-7"
    _write_json(
        run_dir / "seller_category_selection_evidence_read_only.json",
        {
            "network_record_count": 0,
            "network_records": [],
            "safety_flags": {"clicked_finish_create": False},
            "state": {
                "categoryValue": "",
                "inputs": [
                    {"name": "descriptionCategoryId", "value": ""},
                    {"name": "offerId", "value": "PLATFORM-7"},
                ],
            },
        },
    )
    _write_json(
        run_dir / "seller_category_selection_query_sweep_utf8_read_only.json",
        {
            "queries": [
                {
                    "query": "狗",
                    "filled": True,
                    "modal_lines": ["宠物用品", "狗窝", "确认"],
                }
            ],
            "safety_flags": {"clicked_finish_create": False},
        },
    )

    report = build_seller_category_selection_evidence_review(
        run_id="LP-7",
        preflight_dir=tmp_path / "listing_preflight",
    )

    saved = json.loads((run_dir / "seller_category_selection_evidence_review_read_only.json").read_text("utf-8"))
    assert report["read_only"] is True
    assert saved["artifact_count"] == 2
    assert saved["summary"]["total_network_record_count"] == 0
    assert saved["summary"]["has_positive_description_category_id"] is False
    assert saved["summary"]["has_positive_type_id"] is False
    assert saved["summary"]["has_exact_seller_ui_category_path"] is False
    assert saved["summary"]["usable_positive_evidence_count"] == 0
    assert saved["summary"]["evidence_status"] == "insufficient_seller_ui_evidence"
    assert saved["next_action"] == "collect_manual_seller_ui_exact_path"
    assert saved["required_evidence_still_missing"] == [
        "exact_seller_ui_category_path",
        "exact_description_category_id",
        "exact_type_id",
        "official_metadata_or_successful_import_proof",
    ]
    assert saved["safety_flags"] == {
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "batch_write_performed": False,
    }


def test_seller_category_selection_review_cli_writes_read_only_summary(tmp_path, capsys):
    run_dir = tmp_path / "listing_preflight" / "LP-OK"
    _write_json(
        run_dir / "seller_category_selection_evidence_read_only.json",
        {
            "network_records": [{"url": "/api/category"}],
            "seller_ui_category_path": ["宠物用品", "携带和睡眠配件", "狗屋"],
            "description_category_id": 17031139,
            "type_id": 90406,
        },
    )

    exit_code = main(["LP-OK", "--preflight-dir", str(tmp_path / "listing_preflight")])

    out = capsys.readouterr().out
    saved = json.loads((run_dir / "seller_category_selection_evidence_review_read_only.json").read_text("utf-8"))
    assert exit_code == 0
    assert '"usable_positive_evidence_found"' in out
    assert saved["summary"]["usable_positive_evidence_count"] == 1
    assert saved["next_action"] == "validate_positive_category_type_pair_input"


def test_capture_helpers_keep_broad_network_records_before_filtering():
    records = [
        {
            "method": "POST",
            "url": "https://seller-cdn.ozonusercontent.com/graphql",
            "status": 200,
            "post_data": '{"operationName":"getDescriptionCategoryAndTypeList"}',
            "body_snippet": '{"descriptionCategoryId":17031139,"typeId":90406}',
        },
        {
            "method": "GET",
            "url": "https://static.ozone.ru/app.js",
            "status": 200,
            "body_snippet": "webpack bootstrap",
        },
    ]

    assert _network_record_is_interesting(records[0]) is True
    assert _network_record_is_interesting(records[1]) is False
    assert _trim_records(records, 1) == [records[1]]

    summary = _network_summary(records)
    assert summary["total_record_count"] == 2
    assert summary["interesting_record_count"] == 1
    assert summary["status_counts"] == {"200": 2}
    assert summary["interesting_urls"] == ["https://seller-cdn.ozonusercontent.com/graphql"]


def test_seller_tree_probe_summary_extracts_nested_category_type_ids():
    summary = summarize_search_payload(
        "игрушка для собак",
        {
            "items": [
                {
                    "title": "Игрушки для собак",
                    "metadata": {
                        "descriptionCategoryId": 17031139,
                        "typeId": 90406,
                        "description_type_id": 90406,
                    },
                }
            ]
        },
    )

    assert summary["query"] == "игрушка для собак"
    assert summary["item_count"] == 1
    assert {"path": "[0].metadata.descriptionCategoryId", "key": "descriptionCategoryId", "value": 17031139} in summary[
        "id_hits"
    ]
    assert {"path": "[0].metadata.typeId", "key": "typeId", "value": 90406} in summary["id_hits"]
    assert {"path": "[0].metadata.description_type_id", "key": "description_type_id", "value": 90406} in summary[
        "id_hits"
    ]


def test_seller_tree_probe_validates_candidate_pairs_against_official_tree(tmp_path):
    (tmp_path / "category_tree.json").write_text(
        json.dumps(
            {
                "source": "ozon_seller_api",
                "cached_at": "2026-06-05T00:00:00Z",
                "categories": [
                    {
                        "description_category_id": 17031139,
                        "category_name": "Товары для животных",
                        "types": [{"type_id": 90406, "type_name": "Игрушки для собак"}],
                    },
                    {
                        "description_category_id": 17028968,
                        "category_name": "Товар для ухода за животными",
                        "children": [{"type_id": 95238, "type_name": "Игрушка для животных"}],
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (tmp_path / "rejected_category_type_pairs.json").write_text(
        json.dumps(
            {
                "source": "ozon_import_status",
                "pairs": [
                    {
                        "description_category_id": 17028968,
                        "type_id": 95238,
                        "error_code": "description_category_has_no_description_type",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    report = validate_seller_tree_search_candidate_pairs(
        {
            "run_id": "LP-7",
            "offer_id": "PLATFORM-7",
            "source": "ozon_seller_tree_search_cdp_read_only",
            "results": [
                summarize_search_payload(
                    "игрушка для собак",
                    {
                        "items": [
                            {"description_category_id": "17031139", "description_type_id": "90406"},
                            {"description_category_id": "17028968", "description_type_id": "95238"},
                            {"description_category_id": "17031139"},
                        ]
                    },
                )
            ],
        },
        cache_dir=tmp_path,
    )

    assert report["read_only"] is True
    assert report["summary"]["candidate_pair_count"] == 2
    assert report["summary"]["safe_pair_count"] == 1
    assert report["summary"]["blocked_pair_count"] == 1
    assert report["summary"]["missing_type_item_count"] == 1
    assert report["summary"]["validation_status"] == "safe_candidate_pair_found"
    assert report["safe_pairs"] == [
        {
            "description_category_id": 17031139,
            "type_id": 90406,
            "queries": ["игрушка для собак"],
            "validation": {
                "valid": True,
                "verified": True,
                "source": "ozon_seller_api",
                "cached_at": "2026-06-05T00:00:00Z",
                "category_id_source": "explicit_category_types_list",
                "pair_safe_for_import": True,
            },
        }
    ]
    assert report["blocked_pairs"][0]["block_reason"] == "category_type_pair_rejected_by_ozon_import"
    assert report["safety_flags"]["ozon_write_performed"] is False


def test_seller_category_tree_path_snapshot_extracts_visible_pet_paths_without_promoting_pair(tmp_path):
    run_dir = tmp_path / "listing_preflight" / "LP-7"
    _write_json(
        run_dir / "seller_category_selection_pet_tree_layer_read_only.json",
        {
            "success": True,
            "source": "pet_tree_layer_read_only",
            "items_before": [
                {"tag": "LI", "text": "乐器", "x": 180, "y": 151, "w": 525, "h": 36},
                {
                    "tag": "LI",
                    "text": "宠物用品\n宠物小工具\n宠物护理用品\n携带和睡眠配件\n步行和训练配件",
                    "x": 180,
                    "y": 403,
                    "w": 525,
                    "h": 180,
                },
                {"tag": "LI", "text": "宠物小工具", "x": 180, "y": 511, "w": 525, "h": 36},
                {"tag": "LI", "text": "步行和训练配件", "x": 180, "y": 763, "w": 525, "h": 36},
            ],
            "items_after": [],
            "safety_flags": {"clicked_finish_create": False},
        },
    )

    report = build_seller_category_tree_path_snapshot(
        run_id="LP-7",
        preflight_dir=tmp_path / "listing_preflight",
    )

    saved = json.loads((run_dir / "seller_category_tree_path_snapshot_read_only.json").read_text("utf-8"))
    assert report["read_only"] is True
    assert saved["summary"] == {
        "source_artifact_count": 1,
        "visible_root_count": 2,
        "visible_path_candidate_count": 4,
        "focus_path_candidate_count": 4,
        "has_selected_category_value": False,
        "has_positive_description_category_id": False,
        "has_positive_type_id": False,
        "usable_positive_evidence_count": 0,
        "evidence_status": "tree_path_snapshot_only",
    }
    assert saved["focus_path_candidates"][0]["path"] == ["宠物用品", "宠物小工具"]
    assert saved["focus_path_candidates"][-1]["path"] == ["宠物用品", "步行和训练配件"]
    assert saved["required_evidence_still_missing"] == [
        "exact_description_category_id",
        "exact_type_id",
        "official_metadata_or_successful_import_proof",
    ]
    assert saved["next_action"] == "use_snapshot_for_family_level_manual_seller_ui_calibration"
    assert saved["safety_flags"] == {
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "batch_write_performed": False,
        "clicked_finish_create": False,
    }
