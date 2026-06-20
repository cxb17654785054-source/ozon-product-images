import json

from tools.build_ozon_category_family_mapping_approval_template import main


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_build_family_mapping_approval_template_from_grouped_review_queue(tmp_path, capsys):
    batch_report_path = tmp_path / "category_type_resolution_batch_report_read_only.json"
    output_path = tmp_path / "approvals" / "cat_tunnel.approval.json"
    _write_json(
        batch_report_path,
        {
            "success": True,
            "read_only": True,
            "family_review_queue": [
                {
                    "family_key": "cat_tunnel",
                    "source_family": "cat_tunnel",
                    "reason": "category_family_mapping_missing",
                    "run_ids": ["LP-CAT-1", "LP-CAT-2"],
                    "sample_payload_paths": [
                        "data/listing_preflight/LP-CAT-1/payload.json",
                        "data/listing_preflight/LP-CAT-2/payload.json",
                    ],
                    "required_evidence": [
                        "exact_seller_ui_category_path",
                        "exact_description_category_id",
                        "exact_type_id",
                        "positive_import_or_read_only_attribute_metadata",
                    ],
                }
            ],
        },
    )

    exit_code = main(
        [
            "--batch-report",
            str(batch_report_path),
            "--family-key",
            "cat_tunnel",
            "--output",
            str(output_path),
        ]
    )

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    out = capsys.readouterr().out
    assert exit_code == 0
    assert '"status": "template_created"' in out
    assert saved["family_key"] == "cat_tunnel"
    assert saved["source_family"] == "cat_tunnel"
    assert saved["description_category_id"] is None
    assert saved["type_id"] is None
    assert saved["seller_ui_category_path"] == []
    assert saved["evidence_source"] == ""
    assert saved["checked_at"] == ""
    assert saved["sample_run_ids"] == ["LP-CAT-1", "LP-CAT-2"]
    assert saved["sample_payload_paths"] == [
        "data/listing_preflight/LP-CAT-1/payload.json",
        "data/listing_preflight/LP-CAT-2/payload.json",
    ]
    assert saved["required_evidence"] == [
        "exact_seller_ui_category_path",
        "exact_description_category_id",
        "exact_type_id",
        "positive_import_or_read_only_attribute_metadata",
    ]
    assert saved["safety_flags"] == {
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "batch_write_performed": False,
    }


def test_build_family_mapping_approval_template_rejects_unknown_family_without_write(tmp_path, capsys):
    batch_report_path = tmp_path / "category_type_resolution_batch_report_read_only.json"
    output_path = tmp_path / "approvals" / "missing.approval.json"
    _write_json(
        batch_report_path,
        {
            "success": True,
            "read_only": True,
            "family_review_queue": [{"family_key": "cat_tunnel", "source_family": "cat_tunnel"}],
        },
    )

    exit_code = main(
        [
            "--batch-report",
            str(batch_report_path),
            "--family-key",
            "dog_toy",
            "--output",
            str(output_path),
        ]
    )

    out = capsys.readouterr().out
    assert exit_code == 1
    assert '"error_code": "category_family_review_item_not_found"' in out
    assert not output_path.exists()


def test_build_family_mapping_approval_template_can_select_by_run_id(tmp_path):
    batch_report_path = tmp_path / "category_type_resolution_batch_report_read_only.json"
    output_path = tmp_path / "approvals" / "lp7.approval.json"
    _write_json(
        batch_report_path,
        {
            "success": True,
            "read_only": True,
            "family_review_queue": [
                {
                    "family_key": "我忍把批扮抗忘_扼抉忌忘抗",
                    "source_family": "我忍把批扮抗忘_扼抉忌忘抗",
                    "reason": "category_family_mapping_missing",
                    "run_ids": ["LP-7-20260603121221"],
                    "sample_payload_paths": ["data/listing_preflight/LP-7-20260603121221/payload.json"],
                    "required_evidence": ["exact_description_category_id", "exact_type_id"],
                }
            ],
        },
    )

    exit_code = main(
        [
            "--batch-report",
            str(batch_report_path),
            "--run-id",
            "LP-7-20260603121221",
            "--output",
            str(output_path),
        ]
    )

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert exit_code == 0
    assert saved["family_key"] == "我忍把批扮抗忘_扼抉忌忘抗"
    assert saved["sample_run_ids"] == ["LP-7-20260603121221"]
