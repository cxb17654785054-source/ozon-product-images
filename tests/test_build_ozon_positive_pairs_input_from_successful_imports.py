import json

from tools.build_ozon_positive_pairs_input_from_successful_imports import (
    build_positive_pairs_input_from_successful_imports,
    main,
)


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_build_positive_pairs_input_from_successful_imports_merges_only_error_free_imports(tmp_path):
    preflight_dir = tmp_path / "listing_preflight"
    cache_dir = tmp_path / "ozon_metadata"
    output_path = cache_dir / "positive_category_type_pairs_input.json"
    _write_json(
        output_path,
        {
            "source": "successful_import",
            "pairs": [
                {
                    "description_category_id": 17028674,
                    "type_id": 95203,
                    "evidence_source": "successful_import",
                    "checked_at": "2026-06-04T13:30:00Z",
                    "run_id": "LP-EXISTING",
                    "offer_id": "OFFER-EXISTING",
                    "item_status": "imported",
                    "import_status_path": "data/listing_preflight/LP-EXISTING/guarded_submit_import_status.json",
                    "payload_path": "data/listing_preflight/LP-EXISTING/payload.json",
                }
            ],
        },
    )
    _write_json(cache_dir / "rejected_category_type_pairs.json", {"pairs": []})
    success_dir = preflight_dir / "LP-SUCCESS"
    _write_json(
        success_dir / "payload.json",
        {
            "offer_id": "OFFER-SUCCESS",
            "description_category_id": 18000002,
            "type_id": 180001,
        },
    )
    _write_json(
        success_dir / "guarded_submit_import_status.json",
        {
            "result": {
                "items": [
                    {
                        "offer_id": "OFFER-SUCCESS",
                        "product_id": 4800000001,
                        "status": "imported",
                        "errors": [],
                    }
                ],
                "total": 1,
            }
        },
    )
    error_dir = preflight_dir / "LP-ERROR"
    _write_json(
        error_dir / "payload.json",
        {
            "offer_id": "OFFER-ERROR",
            "description_category_id": 17028968,
            "type_id": 95238,
        },
    )
    _write_json(
        error_dir / "guarded_submit_import_status.json",
        {
            "result": {
                "items": [
                    {
                        "offer_id": "OFFER-ERROR",
                        "status": "imported",
                        "errors": [{"code": "description_category_has_no_description_type"}],
                    }
                ],
                "total": 1,
            }
        },
    )

    report = build_positive_pairs_input_from_successful_imports(
        preflight_dir=preflight_dir,
        cache_dir=cache_dir,
        output_path=output_path,
        checked_at="2026-06-04T15:00:00Z",
        write=True,
    )

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["success"] is True
    assert report["existing_pair_count"] == 1
    assert report["new_pair_count"] == 1
    assert report["skipped_import_with_errors_count"] == 1
    assert report["local_metadata_input_write_performed"] is True
    assert len(saved["pairs"]) == 2
    assert saved["pairs"][1]["description_category_id"] == 18000002
    assert saved["pairs"][1]["type_id"] == 180001
    assert saved["pairs"][1]["evidence_source"] == "successful_import"
    assert saved["pairs"][1]["run_id"] == "LP-SUCCESS"
    assert saved["safety_flags"]["ozon_write_performed"] is False


def test_build_positive_pairs_input_from_successful_imports_skips_rejected_pair_without_write(tmp_path):
    preflight_dir = tmp_path / "listing_preflight"
    cache_dir = tmp_path / "ozon_metadata"
    output_path = cache_dir / "positive_category_type_pairs_input.json"
    _write_json(
        cache_dir / "rejected_category_type_pairs.json",
        {"pairs": [{"description_category_id": 17028968, "type_id": 95238}]},
    )
    run_dir = preflight_dir / "LP-REJECTED"
    _write_json(
        run_dir / "payload.json",
        {
            "offer_id": "OFFER-REJECTED",
            "description_category_id": 17028968,
            "type_id": 95238,
        },
    )
    _write_json(
        run_dir / "guarded_submit_import_status.json",
        {
            "result": {
                "items": [
                    {
                        "offer_id": "OFFER-REJECTED",
                        "status": "imported",
                        "errors": [],
                    }
                ],
                "total": 1,
            }
        },
    )

    report = build_positive_pairs_input_from_successful_imports(
        preflight_dir=preflight_dir,
        cache_dir=cache_dir,
        output_path=output_path,
        checked_at="2026-06-04T15:00:00Z",
        write=True,
    )

    assert report["success"] is False
    assert report["new_pair_count"] == 0
    assert report["skipped_rejected_pair_count"] == 1
    assert report["local_metadata_input_write_performed"] is False
    assert not output_path.exists()


def test_build_positive_pairs_input_from_successful_imports_cli_writes_summary(tmp_path, capsys):
    preflight_dir = tmp_path / "listing_preflight"
    cache_dir = tmp_path / "ozon_metadata"
    output_path = cache_dir / "positive_category_type_pairs_input.json"
    _write_json(cache_dir / "rejected_category_type_pairs.json", {"pairs": []})
    run_dir = preflight_dir / "LP-SUCCESS"
    _write_json(
        run_dir / "payload.json",
        {
            "offer_id": "OFFER-SUCCESS",
            "description_category_id": 18000002,
            "type_id": 180001,
        },
    )
    _write_json(
        run_dir / "guarded_submit_import_status.json",
        {
            "result": {
                "items": [
                    {
                        "offer_id": "OFFER-SUCCESS",
                        "status": "imported",
                        "errors": [],
                    }
                ],
                "total": 1,
            }
        },
    )

    exit_code = main(
        [
            "--preflight-dir",
            str(preflight_dir),
            "--cache-dir",
            str(cache_dir),
            "--output",
            str(output_path),
            "--checked-at",
            "2026-06-04T15:00:00Z",
            "--write",
        ]
    )

    out = capsys.readouterr().out
    assert exit_code == 0
    assert '"new_pair_count": 1' in out
    assert output_path.exists()
