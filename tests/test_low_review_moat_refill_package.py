# -*- coding: utf-8 -*-
"""Tests for executable low-review-moat refill packages."""
from __future__ import annotations

import json

from app.services.low_review_moat_refill_package import (
    build_low_review_moat_refill_package,
    write_low_review_moat_refill_package,
)
from app.services.low_review_moat_refill_validation import validate_low_review_moat_refill_package
from tools.fill_low_review_moat_refill_samples import main as fill_refill_samples_main
from tools.build_low_review_moat_refill_package import main
from tools.build_low_review_collection_brief import main as build_collection_brief_main
from tools.build_low_review_landing_gap_report import main as build_landing_gap_report_main
from tools.import_low_review_moat_refill_samples import main as import_refill_samples_main


def _replacement_plan() -> dict:
    return {
        "source_run": "LOW_REVIEW_MOAT_REPLACEMENT_20260601",
        "read_only": True,
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "replacement_items": [
            {
                "product_id": 6,
                "name": "high moat",
                "action": "replace_candidate",
                "replacement_reason": "high_review_moat",
                "blocker_codes": ["ozon_review_count_above_configured_maximum"],
                "status": "rejected_from_listing_queue",
            },
        ],
        "refill_collection_plan": {
            "source_product_ids": [5, 6, 7],
            "target_review_count_max": 1000,
            "target_rating_min": 4.0,
            "required_public_review_sample_size": 3,
            "keyword_requirements": [
                {
                    "product_id": 5,
                    "keyword": "игрушка для кошек",
                    "target_review_count_max": 1000,
                    "target_rating_min": 4.0,
                    "required_public_review_sample_size": 3,
                },
                {
                    "product_id": 6,
                    "keyword": "интерактивная игрушка для кошек",
                    "target_review_count_max": 1000,
                    "target_rating_min": 4.0,
                    "required_public_review_sample_size": 3,
                },
                {
                    "product_id": 7,
                    "keyword": "мячик для кошек",
                    "target_review_count_max": 1000,
                    "target_rating_min": 4.0,
                    "required_public_review_sample_size": 3,
                },
            ],
        },
    }


def test_refill_package_outputs_executable_collection_list_and_blocks_high_moat_reentry():
    package = build_low_review_moat_refill_package(
        _replacement_plan(),
        package_dir="data\\operator_acceptance\\LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602",
    )

    assert package["success"] is True
    assert package["read_only"] is True
    assert package["ozon_write_performed"] is False
    assert package["price_write_performed"] is False
    assert package["stock_write_performed"] is False
    assert package["warehouse_write_performed"] is False
    assert package["excluded_high_moat_product_ids"] == [6]
    assert [item["product_id"] for item in package["collection_list"]] == [5, 7]
    assert all(item["status"] == "requires_real_public_ozon_product_samples" for item in package["collection_list"])
    assert package["collection_list"][0]["keyword"] == "игрушка для кошек"
    assert package["collection_list"][0]["target_review_count_max"] == 1000
    assert package["collection_list"][0]["target_rating_min"] == 4.0
    assert package["collection_list"][0]["required_public_review_sample_size"] == 3
    assert package["sample_json_templates"][0]["template"]["samples"][0]["url"].startswith("https://www.ozon.ru/product/")
    assert "persist_public_ozon_review_evidence.py --product-id 5" in package["import_commands"][0]
    assert "run_operator_acceptance.py --output-dir" in package["db_only_acceptance_recheck_command"]


def test_refill_package_does_not_emit_invalid_keyword_collection_items():
    plan = _replacement_plan()
    plan["refill_collection_plan"]["source_product_ids"] = [5, 7]
    plan["refill_collection_plan"]["keyword_requirements"][0]["keyword"] = "抗抉忍找快找抉折抗忘"
    plan["refill_collection_plan"]["keyword_requirements"][2]["keyword"] = "низкоконкурентный товар Ozon"

    package = build_low_review_moat_refill_package(plan, package_dir="data\\operator_acceptance\\PACKAGE")

    assert package["collection_item_count"] == 0
    assert package["collection_list"] == []
    assert [item["product_id"] for item in package["blocked_keyword_requirements"]] == [5, 7]
    assert all(
        item["blocker_code"] == "keyword_missing_or_invalid"
        for item in package["blocked_keyword_requirements"]
    )


def test_refill_package_writer_persists_package_and_per_product_templates(tmp_path):
    output_dir = tmp_path / "LOW_REVIEW_MOAT_REFILL_PACKAGE_TEST"

    package = write_low_review_moat_refill_package(_replacement_plan(), output_dir)

    package_path = output_dir / "low_review_moat_refill_package.json"
    template_path = output_dir / "product_5_public_review_samples.json"
    assert package_path.exists()
    assert template_path.exists()
    assert json.loads(package_path.read_text(encoding="utf-8"))["collection_item_count"] == 2
    template = json.loads(template_path.read_text(encoding="utf-8"))
    assert template["samples"][0]["rating"] == 4.0
    assert package["package_path"].endswith("low_review_moat_refill_package.json")


def test_refill_package_cli_writes_from_latest_acceptance_artifact(tmp_path):
    run_dir = tmp_path / "LATEST"
    run_dir.mkdir()
    report = {
        "generated_at": "2026-06-02T08:00:00Z",
        "candidate_queue": {
            "next_batch_product_ids": [5],
            "top_repair_tasks": [
                {"action": "collect_review_rating_evidence", "count": 1, "product_ids": [5]},
            ],
            "queues": {
                "recommend": [],
                "needs_repair": [
                    {
                        "product_id": 5,
                        "name": "candidate",
                        "keyword": "игрушка для кошек",
                        "failed_gates": ["ozon_review_risk"],
                        "blocker_codes": ["ozon_review_count_missing", "ozon_rating_missing"],
                    },
                ],
                "reject": [
                    {
                        "product_id": 6,
                        "name": "high moat",
                        "failed_gates": ["ozon_review_risk"],
                        "blocker_codes": ["ozon_review_count_above_configured_maximum"],
                    },
                ],
            },
        },
    }
    (run_dir / "operator_acceptance_report.json").write_text(
        json.dumps(report, ensure_ascii=False),
        encoding="utf-8",
    )
    output_dir = tmp_path / "PACKAGE"

    exit_code = main(["--acceptance-dir", str(tmp_path), "--output-dir", str(output_dir)])

    assert exit_code == 0
    package = json.loads((output_dir / "low_review_moat_refill_package.json").read_text(encoding="utf-8"))
    assert package["collection_item_count"] == 1
    assert package["excluded_high_moat_product_ids"] == [6]


def test_refill_package_validator_reports_placeholder_and_threshold_errors(tmp_path):
    output_dir = tmp_path / "PACKAGE"
    package = write_low_review_moat_refill_package(_replacement_plan(), output_dir)
    product_5_path = output_dir / "product_5_public_review_samples.json"
    product_5_path.write_text(
        json.dumps(
            {
                "scraped_at": "2026-06-02T08:00:00Z",
                "samples": [
                    {
                        "url": "https://www.ozon.ru/product/REPLACE_WITH_REAL_PRODUCT_URL/",
                        "rating": 4.8,
                        "review_count": 20,
                    },
                    {
                        "url": "https://www.ozon.ru/product/real-a-111/",
                        "rating": 3.9,
                        "review_count": 20,
                    },
                    {
                        "url": "https://www.ozon.ru/product/real-b-222/",
                        "rating": 4.8,
                        "review_count": 1001,
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    report = validate_low_review_moat_refill_package(package)

    item = next(item for item in report["items"] if item["product_id"] == 5)
    assert report["success"] is True
    assert report["read_only"] is True
    assert report["all_ready_for_import"] is False
    assert item["status"] == "blocked"
    assert {error["code"] for error in item["errors"]} == {
        "PUBLIC_REVIEW_URL_PLACEHOLDER",
        "PUBLIC_REVIEW_RATING_BELOW_TARGET",
        "PUBLIC_REVIEW_COUNT_ABOVE_TARGET",
    }
    assert report["ready_for_import_count"] == 0


def test_refill_package_validator_marks_real_samples_ready_for_import(tmp_path):
    output_dir = tmp_path / "PACKAGE"
    package = write_low_review_moat_refill_package(_replacement_plan(), output_dir)
    product_5_path = output_dir / "product_5_public_review_samples.json"
    product_5_path.write_text(
        json.dumps(
            {
                "scraped_at": "2026-06-02T08:00:00Z",
                "samples": [
                    {"url": "https://www.ozon.ru/product/real-a-111/", "rating": 4.8, "review_count": 20},
                    {"url": "https://www.ozon.ru/product/real-b-222/", "rating": 4.1, "review_count": 999},
                    {"url": "https://www.ozon.ru/product/real-c-333/", "rating": 4.4, "review_count": 300},
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    package["collection_list"] = [item for item in package["collection_list"] if item["product_id"] == 5]

    report = validate_low_review_moat_refill_package(package)

    assert report["all_ready_for_import"] is True
    assert report["ready_for_import_count"] == 1
    assert report["blocked_count"] == 0
    assert report["items"][0]["status"] == "import_ready"
    assert report["items"][0]["supplement"]["review_rating_sample_size"] == 3
    assert "persist_public_ozon_review_evidence.py --product-id 5" in report["items"][0]["import_command"]


def test_refill_package_import_cli_stops_before_import_when_samples_are_blocked(tmp_path):
    output_dir = tmp_path / "PACKAGE"
    write_low_review_moat_refill_package(_replacement_plan(), output_dir)
    validation_output = output_dir / "validation_report.json"

    exit_code = import_refill_samples_main(
        [
            "--package",
            str(output_dir / "low_review_moat_refill_package.json"),
            "--validation-output",
            str(validation_output),
            "--acceptance-output-dir",
            str(output_dir / "ACCEPTANCE_SHOULD_NOT_EXIST"),
        ]
    )

    report = json.loads(validation_output.read_text(encoding="utf-8"))
    assert exit_code == 2
    assert report["ready_for_import_count"] == 0
    assert report["blocked_count"] == 2
    assert not (output_dir / "ACCEPTANCE_SHOULD_NOT_EXIST").exists()


def test_refill_sample_fill_cli_dry_run_validates_without_writing(tmp_path, capsys):
    output_dir = tmp_path / "PACKAGE"
    write_low_review_moat_refill_package(_replacement_plan(), output_dir)
    product_5_path = output_dir / "product_5_public_review_samples.json"
    original_payload = json.loads(product_5_path.read_text(encoding="utf-8"))
    input_path = tmp_path / "pasted_samples.json"
    input_path.write_text(
        json.dumps(
            {
                "scraped_at": "2026-06-02T09:00:00Z",
                "samples_by_product_id": {
                    "5": [
                        {"url": "https://www.ozon.ru/product/real-a-111/", "rating": 4.8, "review_count": 20},
                        {"url": "https://www.ozon.ru/product/real-b-222/", "rating": 4.1, "review_count": 999},
                        {"url": "https://www.ozon.ru/product/real-c-333/", "rating": 4.4, "review_count": 300},
                    ]
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    exit_code = fill_refill_samples_main(
        [
            "--package",
            str(output_dir / "low_review_moat_refill_package.json"),
            "--input",
            str(input_path),
        ]
    )

    result = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert result["dry_run"] is True
    assert result["write_performed"] is False
    assert result["ready_for_import_count"] == 1
    assert result["blocked_count"] == 1
    assert result["ozon_write_performed"] is False
    assert result["price_write_performed"] is False
    assert result["stock_write_performed"] is False
    assert result["warehouse_write_performed"] is False
    assert json.loads(product_5_path.read_text(encoding="utf-8")) == original_payload


def test_refill_sample_fill_cli_write_updates_sample_file_and_reuses_validator(tmp_path, capsys):
    output_dir = tmp_path / "PACKAGE"
    package = write_low_review_moat_refill_package(_replacement_plan(), output_dir)
    package["collection_list"] = [item for item in package["collection_list"] if item["product_id"] == 5]
    package_path = output_dir / "low_review_moat_refill_package.json"
    package_path.write_text(json.dumps(package, ensure_ascii=False), encoding="utf-8")
    product_5_path = output_dir / "product_5_public_review_samples.json"
    input_path = tmp_path / "pasted_samples.json"
    input_path.write_text(
        json.dumps(
            {
                "scraped_at": "2026-06-02T09:00:00Z",
                "samples_by_product_id": {
                    "5": [
                        {"url": "https://www.ozon.ru/product/real-a-111/", "rating": 4.8, "review_count": 20},
                        {"url": "https://www.ozon.ru/product/real-b-222/", "rating": 4.1, "review_count": 999},
                        {"url": "https://www.ozon.ru/product/real-c-333/", "rating": 4.4, "review_count": 300},
                    ]
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    exit_code = fill_refill_samples_main(
        [
            "--package",
            str(package_path),
            "--input",
            str(input_path),
            "--write",
        ]
    )

    result = json.loads(capsys.readouterr().out)
    written_payload = json.loads(product_5_path.read_text(encoding="utf-8"))
    assert exit_code == 0
    assert result["write_performed"] is True
    assert result["ready_for_import_count"] == 1
    assert result["blocked_count"] == 0
    assert written_payload["scraped_at"] == "2026-06-02T09:00:00Z"
    assert written_payload["samples"][0]["url"] == "https://www.ozon.ru/product/real-a-111/"
    assert validate_low_review_moat_refill_package(package)["all_ready_for_import"] is True


def test_refill_sample_fill_cli_rejects_unknown_product_id(tmp_path, capsys):
    output_dir = tmp_path / "PACKAGE"
    write_low_review_moat_refill_package(_replacement_plan(), output_dir)
    input_path = tmp_path / "pasted_samples.json"
    input_path.write_text(
        json.dumps(
            {
                "samples_by_product_id": {
                    "999": [
                        {"url": "https://www.ozon.ru/product/real-a-111/", "rating": 4.8, "review_count": 20},
                    ]
                }
            }
        ),
        encoding="utf-8",
    )

    exit_code = fill_refill_samples_main(
        [
            "--package",
            str(output_dir / "low_review_moat_refill_package.json"),
            "--input",
            str(input_path),
            "--write",
        ]
    )

    result = json.loads(capsys.readouterr().out)
    assert exit_code == 2
    assert result["success"] is False
    assert result["errors"][0]["code"] == "REFILL_SAMPLE_PRODUCT_NOT_IN_PACKAGE"


def test_landing_gap_report_cli_writes_current_blockers_and_next_commands(tmp_path):
    output_dir = tmp_path / "PACKAGE"
    package = write_low_review_moat_refill_package(_replacement_plan(), output_dir)
    validation_report = validate_low_review_moat_refill_package(package)
    validation_path = output_dir / "validation_report.json"
    validation_path.write_text(json.dumps(validation_report, ensure_ascii=False), encoding="utf-8")
    output_path = output_dir / "landing_gap_report.json"

    exit_code = build_landing_gap_report_main(
        [
            "--package",
            str(output_dir / "low_review_moat_refill_package.json"),
            "--validation-report",
            str(validation_path),
            "--output",
            str(output_path),
        ]
    )

    report = json.loads(output_path.read_text(encoding="utf-8"))
    assert exit_code == 0
    assert report["can_proceed_to_import"] is False
    assert report["can_proceed_to_guarded_dry_run"] is False
    assert report["source_validation_report_path"].endswith("validation_report.json")
    assert report["missing_real_evidence_product_ids"] == [5, 7]
    assert report["required_samples_per_product"] == 3
    assert report["target_rating_min"] == 4.0
    assert report["target_review_count_max"] == 1000
    assert report["ozon_write_performed"] is False
    assert report["price_write_performed"] is False
    assert report["stock_write_performed"] is False
    assert report["warehouse_write_performed"] is False
    assert "fill_low_review_moat_refill_samples.py" in report["next_commands"]["dry_run_fill"]
    assert "import_low_review_moat_refill_samples.py" in report["next_commands"]["import_and_recheck"]


def test_collection_brief_cli_writes_human_sampling_markdown_and_json(tmp_path):
    output_dir = tmp_path / "PACKAGE"
    package = write_low_review_moat_refill_package(_replacement_plan(), output_dir)
    validation_report = validate_low_review_moat_refill_package(package)
    validation_path = output_dir / "validation_report.json"
    validation_path.write_text(json.dumps(validation_report, ensure_ascii=False), encoding="utf-8")
    gap_path = output_dir / "landing_gap_report.json"
    build_landing_gap_report_main(
        [
            "--package",
            str(output_dir / "low_review_moat_refill_package.json"),
            "--validation-report",
            str(validation_path),
            "--output",
            str(gap_path),
        ]
    )
    markdown_path = output_dir / "collection_brief.md"
    json_path = output_dir / "collection_brief.json"

    exit_code = build_collection_brief_main(
        [
            "--package",
            str(output_dir / "low_review_moat_refill_package.json"),
            "--gap-report",
            str(gap_path),
            "--markdown-output",
            str(markdown_path),
            "--json-output",
            str(json_path),
        ]
    )

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    markdown = markdown_path.read_text(encoding="utf-8")
    assert exit_code == 0
    assert payload["success"] is True
    assert payload["read_only"] is True
    assert payload["ozon_write_performed"] is False
    assert payload["price_write_performed"] is False
    assert payload["stock_write_performed"] is False
    assert payload["warehouse_write_performed"] is False
    assert payload["collection_item_count"] == 2
    assert payload["items"][0]["product_id"] == 5
    assert payload["items"][0]["keyword"] == "игрушка для кошек"
    assert payload["items"][0]["ozon_search_url"].startswith("https://www.ozon.ru/search/?text=")
    assert payload["items"][0]["required_samples"] == 3
    assert payload["items"][0]["target_rating_min"] == 4.0
    assert payload["items"][0]["target_review_count_max"] == 1000
    assert "product_id: 5" in markdown
    assert "https://www.ozon.ru/search/?text=" in markdown
