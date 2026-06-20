import json

from tools.probe_ozon_category_type_read_only import build_report


def test_probe_reports_metadata_valid_import_rejected_conflict_without_positive_draft(tmp_path):
    run_id = "LP-7-test"
    preflight_dir = tmp_path / "listing_preflight"
    package_dir = preflight_dir / run_id
    cache_dir = tmp_path / "ozon_metadata"
    package_dir.mkdir(parents=True)
    cache_dir.mkdir(parents=True)

    (package_dir / "payload.json").write_text(
        json.dumps(
            {
                "offer_id": "PLATFORM-7",
                "product_id": 7,
                "name": "dog toy",
                "description_category_id": 17028968,
                "type_id": 95238,
            }
        ),
        encoding="utf-8",
    )
    (cache_dir / "category_tree.json").write_text(
        json.dumps({"source": "ozon_seller_api", "categories": []}),
        encoding="utf-8",
    )
    (cache_dir / "category_17028968_type_95238.json").write_text(
        json.dumps(
            {
                "description_category_id": 17028968,
                "type_id": 95238,
                "required_attribute_ids": [9048, 8229],
                "attributes": [{"id": 8229, "is_required": True}],
                "source": "ozon_seller_api_live_read_only_attribute",
            }
        ),
        encoding="utf-8",
    )
    (cache_dir / "rejected_category_type_pairs.json").write_text(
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
            }
        ),
        encoding="utf-8",
    )

    report = build_report(
        run_id=run_id,
        preflight_dir=preflight_dir,
        cache_dir=cache_dir,
        output_path=package_dir / "category_type_probe_evidence_read_only.json",
        write_positive_draft=False,
        live_read_only=False,
    )

    conflict = report["conflict_pair_statuses"][0]
    assert conflict["pair"] == "17028968/95238"
    assert conflict["status"] == "metadata_live_valid_but_import_rejected"
    assert conflict["conflict_status"] == "metadata_live_valid_but_import_rejected"
    assert conflict["positive_pair_allowed"] is False
    assert conflict["formal_mapping_allowed"] is False
    assert conflict["formal_mapping_recommendation"] == "manual_review_required_import_rejected"
    assert report["usable_candidate_pairs"] == []
    assert report["positive_draft_written"] is False
    assert not (cache_dir / "positive_category_type_pairs_input.json").exists()
    assert report["safety_flags"]["live_api_called"] is False
