import json
from pathlib import Path

from tools.build_listing_preflight_skipped_payload_gap_report import build_skipped_payload_gap_report


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_skipped_payload_gap_report_classifies_hard_and_repairable_blockers_without_writes(tmp_path):
    preflight_dir = tmp_path / "listing_preflight"
    batch_report_path = preflight_dir / "category_type_resolution_batch_report_read_only.json"
    _write_json(
        batch_report_path,
        {
            "summary": {
                "run_count": 3,
                "payload_skipped_count": 2,
                "blocked_count": 1,
            },
            "runs": [
                {
                    "run_id": "LP-3",
                    "selection_status": "payload_skipped_by_preflight",
                    "payload_skipped_reason": "operational_package_not_ready",
                    "payload_skipped_path": str(preflight_dir / "LP-3" / "payload_skipped.json"),
                    "preflight_blockers": [
                        "Profit model rejected local cost stack: profit_model_profit_below_configured_minimum.",
                        "Ozon sell price 684 RUB is above configured market band 1.40x of average 291 RUB.",
                        "Logistics risk is too high for listing: missing_logistics_facts.",
                        "Ozon attributes are incomplete: category, type_id, and required attributes must be filled.",
                        "Russian title and description must contain the verified market keyword.",
                        "Image plan is incomplete or not compliant.",
                        "CJK characters detected: ['猫']",
                    ],
                },
                {
                    "run_id": "LP-6",
                    "selection_status": "payload_skipped_by_preflight",
                    "payload_skipped_reason": "operational_package_not_ready",
                    "payload_skipped_path": str(preflight_dir / "LP-6" / "payload_skipped.json"),
                    "preflight_blockers": [
                        "Ozon average review count 51151 is above configured maximum 1000.",
                        "Blue ocean score rejected this candidate: blue_ocean_ozon_review_risk_failed.",
                    ],
                },
                {
                    "run_id": "LP-7",
                    "selection_status": "blocked",
                    "preflight_blockers": [],
                },
            ],
        },
    )

    report = build_skipped_payload_gap_report(preflight_dir=preflight_dir)

    saved = json.loads((preflight_dir / "skipped_payload_gap_report_read_only.json").read_text(encoding="utf-8"))
    assert saved["read_only"] is True
    assert saved["summary"] == {
        "skipped_run_count": 2,
        "hard_reject_count": 2,
        "repairable_after_business_fix_count": 1,
        "local_repair_only_count": 0,
    }
    assert saved["blocker_class_counts"] == {
        "profit_model": 1,
        "price_band": 1,
        "logistics_facts": 1,
        "category_type_or_attributes": 1,
        "content_keyword_alignment": 1,
        "image_plan": 1,
        "cjk_content": 1,
        "review_moat": 2,
        "blue_ocean": 1,
    }
    by_run = {item["run_id"]: item for item in report["runs"]}
    assert by_run["LP-3"]["repairability"] == "hard_reject_until_business_facts_change"
    assert by_run["LP-3"]["next_action"] == "fix_profit_price_or_reject_before_content_category_repair"
    assert by_run["LP-3"]["local_repair_classes"] == [
        "logistics_facts",
        "category_type_or_attributes",
        "content_keyword_alignment",
        "image_plan",
        "cjk_content",
    ]
    assert by_run["LP-6"]["repairability"] == "hard_reject"
    assert by_run["LP-6"]["next_action"] == "reject_candidate_do_not_relax_review_threshold"
    assert report["safety_flags"] == {
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "batch_write_performed": False,
    }


def test_skipped_payload_gap_report_loads_payload_skipped_file_when_batch_has_no_blockers(tmp_path):
    preflight_dir = tmp_path / "listing_preflight"
    skipped_path = preflight_dir / "LP-5" / "payload_skipped.json"
    _write_json(
        preflight_dir / "category_type_resolution_batch_report_read_only.json",
        {
            "runs": [
                {
                    "run_id": "LP-5",
                    "selection_status": "payload_skipped_by_preflight",
                    "payload_skipped_path": str(skipped_path),
                    "preflight_blockers": [],
                }
            ]
        },
    )
    _write_json(
        skipped_path,
        {
            "reason": "operational_package_not_ready",
            "blockers": [
                "Ozon market keyword does not match collected product facts: 'когтеточка' is outside locally mapped candidates.",
            ],
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
        },
    )

    report = build_skipped_payload_gap_report(preflight_dir=preflight_dir)

    assert report["summary"]["skipped_run_count"] == 1
    assert report["blocker_class_counts"] == {"keyword_product_mismatch": 1}
    assert report["runs"][0]["repairability"] == "hard_reject"
    assert report["runs"][0]["next_action"] == "reject_or_remap_product_keyword_before_payload_generation"
