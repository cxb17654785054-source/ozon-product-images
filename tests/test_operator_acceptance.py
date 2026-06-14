# -*- coding: utf-8 -*-
"""Tests for the professional operator acceptance matrix."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.collected_product import CollectedProduct
import app.services.operator_acceptance as operator_acceptance
from app.services.operator_acceptance import build_operator_acceptance_report


@pytest.fixture(autouse=True)
def verified_category_type_pair(monkeypatch):
    monkeypatch.setattr(
        "app.services.listing_preflight.validate_category_type_pair",
        lambda description_category_id, type_id: {
            "valid": True,
            "verified": True,
            "source": "test_official_tree",
            "cached_at": "2026-06-09T00:00:00Z",
        },
    )


RU_DESCRIPTION = (
    "Мягкая лежанка для кошек и небольших собак подходит для ежедневного отдыха дома. "
    "Бортики помогают питомцу устроиться удобнее, материал хорошо держит форму. "
    "Размер 52 x 52 x 22 см подходит для спальни, гостиной или тихого угла. "
    "Материалы: полиэстер, PP хлопок и губка. Вес с упаковкой около 650 г. "
    "Рекомендуется бережная чистка без агрессивных средств. "
) * 3


def make_product(product_id: int, **overrides) -> CollectedProduct:
    data = {
        "id": product_id,
        "name": f"真实1688宠物样本{product_id}",
        "keyword_ru": "лежанка для кошек",
        "price_cny": 25,
        "weight_g": 650,
        "length_cm": 52,
        "width_cm": 52,
        "height_cm": 22,
        "sell_price_rub": 1490,
        "supplier": "Ningbo Pet Factory",
        "url_1688": f"https://detail.1688.com/offer/{product_id}.html",
        "main_image": "https://example.com/main.jpg",
        "images": json.dumps([f"https://example.com/{idx}.jpg" for idx in range(6)], ensure_ascii=False),
        "sku_options": json.dumps(["blue", "gray"], ensure_ascii=False),
        "sku_prices": json.dumps([25, 27], ensure_ascii=False),
        "sku_selected_index": 0,
        "main_sku_name": "blue",
        "main_sku_price": 25,
        "needs_manual_selection": False,
        "sku_yinliu_flags": json.dumps([False, False], ensure_ascii=False),
        "title_ru_seo": "Лежанка для кошек мягкая с бортиками 52 см",
        "rich_description": RU_DESCRIPTION,
        "topic_tags": json.dumps(["мягкие бортики", "размер 52 см", "для дома"], ensure_ascii=False),
        "ozon_category_id": 123456,
        "ozon_attributes": json.dumps(
            {
                "_type_id": 98765,
                "_required_attribute_ids": [85, 8229, 9048],
                "85": {"dictionary_value_id": 971082156},
                "8229": "полиэстер",
                "9048": "52 x 52 x 22 см",
                "1001": "для кошек",
                "1002": "мягкая",
                "1003": "с бортиками",
                "1004": "голубой",
                "1005": "650 г",
                "1006": "OwnBrand",
                "1007": "всесезонный",
            },
            ensure_ascii=False,
        ),
        "pipeline_status": "completed",
        "verdict": "recommend",
        "pipeline_result": json.dumps(
            {
                "passed": True,
                "steps": [
                    {
                        "step": 1,
                        "pass": True,
                        "data": {
                            "keyword": "лежанка для кошек",
                            "search_count": 4200,
                            "seller_count": 22,
                            "conversion_rate": 3.6,
                            "avg_price_rub": 1490,
                            "data_source": "ozon_seller_cdp",
                            "keyword_candidates": [
                                {"keyword": "лежанка для кошек", "source": "ozon_seller"},
                                {"keyword": "мягкая лежанка для кошек", "source": "ozon_seller"},
                            ],
                        },
                    },
                    {
                        "step": 3,
                        "pass": True,
                        "data": {
                            "keyword": "лежанка для кошек",
                            "search_count": 4200,
                            "seller_count": 22,
                            "conversion_rate": 3.6,
                            "market_avg_price": 1490,
                            "avg_review_count": 120,
                            "avg_rating": 4.2,
                            "data_source": "ozon_seller_api",
                            "competitors": [
                                {"title": "лежанка для кошек с бортиками", "price_rub": 1390},
                            ],
                        },
                    },
                    {
                        "step": 4,
                        "pass": True,
                        "data": {
                            "sell_price": 1490,
                            "profit_rub": 410,
                            "margin_rate": 31.2,
                            "cost_breakdown": {"purchase_cny": 25, "logistics_cny": 8.5},
                        },
                    },
                    {
                        "step": 5,
                        "pass": True,
                        "data": {
                            "supplier": "Ningbo Pet Factory",
                            "url_1688": f"https://detail.1688.com/offer/{product_id}.html",
                            "sku_count": 2,
                            "current_price_cny": 25,
                        },
                    },
                ],
            },
            ensure_ascii=False,
        ),
    }
    data.update(overrides)
    return CollectedProduct(**data)


def product_without_review_evidence(product_id: int) -> CollectedProduct:
    product = make_product(product_id)
    pipeline = json.loads(product.pipeline_result)
    for step in pipeline["steps"]:
        if step.get("step") == 3:
            step["data"].pop("avg_review_count", None)
            step["data"].pop("avg_rating", None)
    product.pipeline_result = json.dumps(pipeline, ensure_ascii=False)
    return product


def product_with_review_moat(product_id: int) -> CollectedProduct:
    product = make_product(product_id)
    pipeline = json.loads(product.pipeline_result)
    for step in pipeline["steps"]:
        if step.get("step") == 3:
            step["data"]["avg_review_count"] = 63946
            step["data"]["avg_rating"] = 4.8
    product.pipeline_result = json.dumps(pipeline, ensure_ascii=False)
    return product


def test_operator_acceptance_report_fails_loud_when_real_sample_count_is_short():
    report = build_operator_acceptance_report([make_product(1), make_product(2)])

    assert report["pass"] is False
    assert report["sample_count"] == 2
    assert report["required_sample_count"] == 12
    assert "real_sample_count_below_12" in report["global_blockers"]


def test_operator_acceptance_report_fails_when_no_guarded_dry_run_candidate(monkeypatch):
    def fake_item_report(product):
        return {
            "product_id": product.id,
            "scenario": "good",
            "diff_classification": "ready_to_list",
            "ready_for_preflight": True,
            "ready_for_guarded_dry_run": False,
            "confidence_score": 80,
        }

    monkeypatch.setattr(operator_acceptance, "_item_report", fake_item_report)

    report = build_operator_acceptance_report([make_product(idx) for idx in range(1, 13)])

    assert report["pass"] is False
    assert report["ready_for_guarded_dry_run_count"] == 0
    assert "no_guarded_dry_run_candidate" in report["global_blockers"]


def test_operator_acceptance_report_records_diff_and_operational_assets_for_12_samples():
    products = [make_product(idx) for idx in range(1, 13)]
    products[4].verdict = "approved"
    products[4].pipeline_result = json.dumps(
        {"competitors": {"data_unavailable": True, "avg_price": 0, "search_volume": 5000}},
        ensure_ascii=False,
    )
    products[8].pipeline_result = json.dumps(
        {
            "steps": [
                {"step": 3, "data": {"search_count": 100, "seller_count": 250, "conversion_rate": 0.5, "market_avg_price": 300, "data_source": "ozon_seller_api"}},
                {"step": 4, "data": {"sell_price": 300, "profit_rub": 10, "margin_rate": 3}},
            ]
        },
        ensure_ascii=False,
    )

    report = build_operator_acceptance_report(products)

    assert report["sample_count"] == 12
    assert report["scenario_counts"]["good"] >= 3
    assert report["scenario_counts"]["needs_market_data"] >= 1
    assert report["scenario_counts"]["red_ocean"] >= 1
    assert report["diff_summary"]["false_positive_recheck"] >= 1
    assert report["ready_for_preflight_count"] == 10
    assert report["ready_for_guarded_dry_run_count"] == 10
    assert report["highest_confidence_product_id"] == 1
    first = report["items"][0]
    assert first["operational_package"]["market_evidence"]["market_avg_price"] > 0
    assert first["operational_package"]["keyword_plan"]["primary_keyword"]
    assert len(first["operational_package"]["image_plan"]["detail_images"]) >= 5
    assert first["recommendation_evidence"]["recommendation"] == "recommend"
    assert first["recommendation_evidence"]["top_recommend_reasons"]
    assert first["operator_verdict"] == "operator_accept"


def test_operator_acceptance_can_use_manual_ozon_market_evidence_override():
    product = make_product(
        77,
        pipeline_result=json.dumps({"steps": []}, ensure_ascii=False),
    )
    evidence = {
        "products": {
            "77": {
                "market_evidence": {
                    "keyword": "лежанка для кошек",
                    "search_count": 3600,
                    "seller_count": 18,
                    "conversion_rate": 3.1,
                    "market_avg_price": 1490,
                    "avg_review_count": 120,
                    "avg_rating": 4.2,
                    "data_source": "manual_ozon_seller_export",
                },
                "profit_evidence": {
                    "sell_price": 1490,
                    "profit_rub": 410,
                    "margin_rate": 31.2,
                    "cost_breakdown": {"purchase_cny": 25, "logistics_cny": 8.5},
                }
            }
        }
    }

    report = build_operator_acceptance_report([product] * 12, evidence_overrides=evidence)

    assert report["evidence_override_applied_count"] == 12
    assert report["ready_for_guarded_dry_run_count"] == 12
    item = report["items"][0]
    assert item["operational_package"]["market_evidence"]["data_sources"] == ["manual_ozon_seller_export"]
    assert item["operator_verdict"] == "operator_accept"


def test_operator_acceptance_payload_preview_never_calls_ai_enrichment(monkeypatch):
    calls = []

    async def fail_if_called(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("operator acceptance must remain local and deterministic")

    monkeypatch.setattr("app.services.content_enrichment._generate_ai_content", fail_if_called)

    report = build_operator_acceptance_report([make_product(88)])

    assert calls == []
    assert report["items"][0]["payload_preview"] is not None
    assert report["items"][0]["ready_for_guarded_dry_run"] is True


def test_operator_acceptance_report_builds_candidate_queue_for_batch_operations():
    products = [
        make_product(1),
        product_without_review_evidence(2),
        product_with_review_moat(3),
        *[make_product(idx) for idx in range(4, 13)],
    ]

    report = build_operator_acceptance_report(products)

    queue = report["candidate_queue"]
    assert queue["total_candidates"] == 12
    assert queue["group_counts_by_recommendation"] == {
        "recommend": 11,
        "needs_repair": 0,
        "reject": 1,
    }
    assert queue["group_counts_by_next_operator_action"]["run_guarded_preflight"] == 11
    assert queue["group_counts_by_next_operator_action"]["reject_candidate"] == 1
    assert queue["queues"]["recommend"][0]["next_operator_action"] == "run_guarded_preflight"
    assert queue["queues"]["needs_repair"] == []
    assert queue["queues"]["reject"][0]["product_id"] == 3
    assert queue["top_repair_tasks"] == []
    assert 2 in queue["next_batch_product_ids"]
    assert 3 not in queue["next_batch_product_ids"]


def test_candidate_queue_latest_endpoint_reads_latest_acceptance_artifact(tmp_path, monkeypatch):
    older_dir = tmp_path / "OLDER_RUN"
    latest_dir = tmp_path / "LATEST_RUN"
    older_dir.mkdir()
    latest_dir.mkdir()

    older_report = {
        "generated_at": "2026-06-01T08:00:00Z",
        "candidate_queue": {
            "total_candidates": 1,
            "group_counts_by_recommendation": {"recommend": 1, "needs_repair": 0, "reject": 0},
            "group_counts_by_next_operator_action": {"run_guarded_preflight": 1},
            "candidate_order": [1],
            "next_batch_product_ids": [1],
            "top_repair_tasks": [],
            "queues": {"recommend": [{"product_id": 1}], "needs_repair": [], "reject": []},
        },
    }
    latest_report = {
        "generated_at": "2026-06-01T09:00:00Z",
        "candidate_queue": {
            "total_candidates": 3,
            "group_counts_by_recommendation": {"recommend": 0, "needs_repair": 2, "reject": 1},
            "group_counts_by_next_operator_action": {"collect_missing_evidence": 2, "reject_candidate": 1},
            "candidate_order": [5, 7, 3],
            "next_batch_product_ids": [5, 7],
            "top_repair_tasks": [
                {"action": "collect_review_rating_evidence", "count": 2, "product_ids": [5, 7]},
            ],
            "queues": {
                "recommend": [],
                "needs_repair": [{"product_id": 5}, {"product_id": 7}],
                "reject": [{"product_id": 3}],
            },
        },
        "items": [
            {
                "product_id": 5,
                "operational_package": {
                    "keyword_plan": {"primary_keyword": "игрушка для кошек"},
                    "market_evidence": {"keyword": "игрушка для кошек"},
                },
            },
        ],
    }

    (older_dir / "operator_acceptance_report.json").write_text(
        json.dumps(older_report, ensure_ascii=False),
        encoding="utf-8",
    )
    (latest_dir / "operator_acceptance_report.json").write_text(
        json.dumps(latest_report, ensure_ascii=False),
        encoding="utf-8",
    )

    monkeypatch.setattr("app.routers.listing_preflight.OPERATOR_ACCEPTANCE_DIR", tmp_path)

    response = TestClient(app).get("/api/listing-preflight/candidate-queue/latest")

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["read_only"] is True
    assert data["ozon_write_performed"] is False
    assert data["source_run"] == "LATEST_RUN"
    assert data["candidate_queue"]["total_candidates"] == 3
    assert data["candidate_queue"]["group_counts_by_recommendation"]["needs_repair"] == 2
    assert data["candidate_queue"]["top_repair_tasks"][0]["action"] == "collect_review_rating_evidence"
    assert data["candidate_queue"]["next_batch_product_ids"] == [5, 7]
    assert data["candidate_queue"]["queues"]["needs_repair"][0]["keyword"] == "игрушка для кошек"


def test_candidate_repair_plan_latest_endpoint_is_read_only_and_exposes_required_evidence(tmp_path, monkeypatch):
    run_dir = tmp_path / "LATEST_RUN"
    run_dir.mkdir()
    report = {
        "generated_at": "2026-06-01T09:00:00Z",
        "global_blockers": ["no_operator_accepted_product"],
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
                        "name": "sample",
                        "recommendation": "needs_repair",
                        "failed_gates": ["ozon_price_band"],
                        "blocker_codes": [
                            "ozon_review_count_missing",
                            "ozon_rating_missing",
                            "ozon_price_below_configured_market_band",
                        ],
                        "repair_suggestions": [],
                    },
                ],
                "reject": [],
            },
        },
    }
    (run_dir / "operator_acceptance_report.json").write_text(
        json.dumps(report, ensure_ascii=False),
        encoding="utf-8",
    )

    monkeypatch.setattr("app.routers.listing_preflight.OPERATOR_ACCEPTANCE_DIR", tmp_path)

    response = TestClient(app).get("/api/listing-preflight/candidate-queue/repair-plan/latest")

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["read_only"] is True
    assert data["ozon_write_performed"] is False
    assert data["price_write_performed"] is False
    assert data["stock_write_performed"] is False
    assert data["repair_item_count"] == 1
    assert data["repair_items"][0]["status"] == "blocked_until_real_evidence_is_imported"
    actions = [item["action"] for item in data["repair_items"][0]["repair_actions"]]
    assert actions == ["collect_review_rating_evidence", "repair_price_band"]
    assert "至少 3 个唯一商品样本" in data["repair_items"][0]["repair_actions"][0]["required_evidence"]


def test_low_review_moat_replacement_plan_latest_endpoint_is_read_only(tmp_path, monkeypatch):
    run_dir = tmp_path / "LATEST_RUN"
    run_dir.mkdir()
    report = {
        "generated_at": "2026-06-01T09:00:00Z",
        "global_blockers": ["no_operator_accepted_product"],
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
                        "name": "sample",
                        "recommendation": "needs_repair",
                        "failed_gates": ["ozon_review_risk"],
                        "blocker_codes": ["ozon_review_count_missing", "ozon_rating_missing"],
                        "repair_suggestions": [
                            {"action": "collect_review_rating_evidence", "reason": "missing review evidence"},
                        ],
                    },
                ],
                "reject": [
                    {
                        "product_id": 6,
                        "name": "high moat",
                        "recommendation": "reject",
                        "failed_gates": ["ozon_review_risk"],
                        "blocker_codes": ["ozon_review_count_above_configured_maximum"],
                        "repair_suggestions": [],
                    },
                ],
            },
        },
        "items": [
            {
                "product_id": 5,
                "operational_package": {
                    "keyword_plan": {"primary_keyword": "игрушка для кошек"},
                    "market_evidence": {"keyword": "игрушка для кошек"},
                },
            },
        ],
    }
    (run_dir / "operator_acceptance_report.json").write_text(
        json.dumps(report, ensure_ascii=False),
        encoding="utf-8",
    )

    monkeypatch.setattr("app.routers.listing_preflight.OPERATOR_ACCEPTANCE_DIR", tmp_path)

    response = TestClient(app).get("/api/listing-preflight/candidate-queue/low-review-replacement-plan/latest")

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["read_only"] is True
    assert data["ozon_write_performed"] is False
    assert data["price_write_performed"] is False
    assert data["stock_write_performed"] is False
    assert data["replacement_item_count"] == 1
    assert data["replacement_items"][0]["product_id"] == 6
    assert data["replacement_items"][0]["action"] == "replace_candidate"
    assert data["refill_collection_plan"]["source_product_ids"] == [5]
    assert data["refill_collection_plan"]["target_review_count_max"] == 1000
    assert data["refill_collection_plan"]["required_public_review_sample_size"] == 3
    assert data["refill_collection_plan"]["keyword_requirements"][0]["keyword"] == "игрушка для кошек"


def test_low_review_moat_refill_package_latest_endpoint_is_read_only(tmp_path, monkeypatch):
    run_dir = tmp_path / "LATEST_RUN"
    run_dir.mkdir()
    report = {
        "generated_at": "2026-06-02T09:00:00Z",
        "global_blockers": ["no_operator_accepted_product"],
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
                        "name": "sample",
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

    monkeypatch.setattr("app.routers.listing_preflight.OPERATOR_ACCEPTANCE_DIR", tmp_path)

    response = TestClient(app).get("/api/listing-preflight/candidate-queue/low-review-refill-package/latest")

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["read_only"] is True
    assert data["ozon_write_performed"] is False
    assert data["price_write_performed"] is False
    assert data["stock_write_performed"] is False
    assert data["collection_item_count"] == 1
    assert data["excluded_high_moat_product_ids"] == [6]
    assert data["collection_list"][0]["keyword"] == "игрушка для кошек"
    assert data["sample_json_templates"][0]["template"]["samples"][0]["review_count"] == 1000
    assert "persist_public_ozon_review_evidence.py --product-id 5" in data["import_commands"][0]
    assert "run_operator_acceptance.py --output-dir" in data["db_only_acceptance_recheck_command"]


def test_low_review_collection_brief_latest_endpoint_reads_report_and_stays_read_only(tmp_path, monkeypatch):
    package_dir = tmp_path / "LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602"
    package_dir.mkdir()
    brief = {
        "success": True,
        "generated_at": "2026-06-02T10:00:00Z",
        "source_package_path": "data/operator_acceptance/LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602/low_review_moat_refill_package.json",
        "collection_item_count": 1,
        "required_samples_per_product": 3,
        "target_rating_min": 4.0,
        "target_review_count_max": 1000,
        "read_only": True,
        "ozon_write_performed": False,
        "price_write_performed": False,
        "stock_write_performed": False,
        "warehouse_write_performed": False,
        "items": [
            {
                "product_id": 5,
                "keyword": "когтеточка",
                "ozon_search_url": "https://www.ozon.ru/search/?text=%D0%BA%D0%BE%D0%B3%D1%82%D0%B5%D1%82%D0%BE%D1%87%D0%BA%D0%B0",
                "sample_file_path": "data/operator_acceptance/LOW_REVIEW_MOAT_REFILL_PACKAGE_20260602/product_5_public_review_samples.json",
                "required_samples": 3,
                "rating_min": 4.0,
                "review_count_max": 1000,
            },
        ],
    }
    (package_dir / "low_review_collection_brief.json").write_text(
        json.dumps(brief, ensure_ascii=False),
        encoding="utf-8",
    )

    monkeypatch.setattr("app.routers.listing_preflight.OPERATOR_ACCEPTANCE_DIR", tmp_path)

    response = TestClient(app).get("/api/listing-preflight/candidate-queue/low-review-collection-brief/latest")

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["read_only"] is True
    assert data["ozon_write_performed"] is False
    assert data["price_write_performed"] is False
    assert data["stock_write_performed"] is False
    assert data["warehouse_write_performed"] is False
    assert data["collection_item_count"] == 1
    assert data["items"][0]["product_id"] == 5
    assert data["items"][0]["keyword"] == "когтеточка"
    assert "/search/" in data["items"][0]["ozon_search_url"]


def test_category_family_operator_fill_brief_latest_endpoint_reads_report_and_stays_read_only(tmp_path, monkeypatch):
    metadata_dir = tmp_path / "ozon_metadata"
    metadata_dir.mkdir()
    brief = {
        "success": True,
        "generated_at": "2026-06-05T07:22:54Z",
        "read_only": True,
        "focus_run_id": "LP-7-20260603121221",
        "focus_family_key": "игрушка_собак",
        "summary": {
            "pending_row_count": 9,
            "complete_row_count": 0,
            "focus_row_count": 1,
            "rejected_pair_count": 1,
        },
        "focus_rows": [
            {
                "row_id": "FM-004",
                "family_key": "игрушка_собак",
                "sample_run_ids": ["LP-7-20260603121221"],
                "fields_to_fill": [
                    "collected_description_category_id",
                    "collected_type_id",
                    "collected_seller_ui_category_path",
                    "evidence_source",
                    "checked_at",
                ],
            },
        ],
        "rejected_pairs": [
            {
                "description_category_id": 17028968,
                "type_id": 95238,
                "error_code": "description_category_has_no_description_type",
            },
        ],
        "next_local_commands": [
            "python tools\\build_ozon_category_family_mapping_approvals_from_workbook.py",
        ],
    }
    (metadata_dir / "category_family_operator_fill_brief_read_only.json").write_text(
        json.dumps(brief, ensure_ascii=False),
        encoding="utf-8",
    )

    monkeypatch.setattr("app.routers.listing_preflight.OZON_METADATA_DIR", metadata_dir)

    response = TestClient(app).get("/api/listing-preflight/category-family/operator-fill-brief/latest")

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["read_only"] is True
    assert data["ozon_write_performed"] is False
    assert data["price_write_performed"] is False
    assert data["stock_write_performed"] is False
    assert data["warehouse_write_performed"] is False
    assert data["batch_write_performed"] is False
    assert data["focus_run_id"] == "LP-7-20260603121221"
    assert data["focus_rows"][0]["row_id"] == "FM-004"
    assert data["focus_rows"][0]["family_key"] == "игрушка_собак"
    assert data["rejected_pairs"][0]["description_category_id"] == 17028968
    assert data["rejected_pairs"][0]["type_id"] == 95238
    assert data["rejected_pairs"][0]["error_code"] == "description_category_has_no_description_type"


def test_category_family_approval_workbook_validation_latest_endpoint_is_dry_run(tmp_path, monkeypatch):
    metadata_dir = tmp_path / "ozon_metadata"
    metadata_dir.mkdir()
    workbook = {
        "success": True,
        "read_only": True,
        "rows": [
            {
                "family_key": "игрушка_собак",
                "source_family": "игрушка_собак",
                "sample_run_ids": "LP-7-20260603121221",
                "sample_payload_paths": "data/listing_preflight/LP-7-20260603121221/payload.json",
                "required_evidence": "exact_seller_ui_category_path | exact_description_category_id | exact_type_id",
                "collected_description_category_id": "18000002",
                "collected_type_id": "180001",
                "collected_type_name": "Игрушка для собак",
                "collected_seller_ui_category_path": "Товары для животных > Игрушки",
                "evidence_source": "seller_ui_exact_category_selection",
                "checked_at": "2026-06-05T08:00:00Z",
            },
            {
                "family_key": "пеленки_животных",
                "source_family": "пеленки_животных",
                "collected_description_category_id": "",
                "collected_type_id": "",
                "collected_seller_ui_category_path": "",
                "evidence_source": "",
                "checked_at": "",
            },
        ],
    }
    category_tree = {
        "source": "ozon_seller_api",
        "categories": [
            {
                "description_category_id": 18000002,
                "category_name": "Товары для животных",
                "types": [{"type_name": "Игрушка для собак", "type_id": 180001}],
            }
        ],
    }
    positive_pairs = {
        "source": "manual_positive_import_safety_evidence",
        "pairs": [
            {
                "description_category_id": 18000002,
                "type_id": 180001,
                "evidence_source": "seller_ui_exact_category_selection",
                "checked_at": "2026-06-05T08:00:00Z",
            }
        ],
    }
    (metadata_dir / "category_family_approval_workbook_read_only.json").write_text(
        json.dumps(workbook, ensure_ascii=False),
        encoding="utf-8",
    )
    (metadata_dir / "category_tree.json").write_text(json.dumps(category_tree, ensure_ascii=False), encoding="utf-8")
    (metadata_dir / "positive_category_type_pairs.json").write_text(
        json.dumps(positive_pairs, ensure_ascii=False),
        encoding="utf-8",
    )

    monkeypatch.setattr("app.routers.listing_preflight.OZON_METADATA_DIR", metadata_dir)

    response = TestClient(app).get("/api/listing-preflight/category-family/approval-workbook-validation/latest")

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["read_only"] is True
    assert data["summary"]["source_row_count"] == 2
    assert data["summary"]["complete_row_count"] == 1
    assert data["summary"]["skipped_blank_row_count"] == 1
    assert data["summary"]["invalid_row_count"] == 0
    assert data["local_template_write_performed"] is False
    assert data["ozon_write_performed"] is False
    assert data["price_write_performed"] is False
    assert data["stock_write_performed"] is False
    assert data["warehouse_write_performed"] is False
    assert data["batch_write_performed"] is False
    assert not (metadata_dir / "category_family_approval_templates" / "from_workbook").exists()


def test_public_review_evidence_validate_endpoint_rejects_unusable_samples():
    response = TestClient(app).post(
        "/api/listing-preflight/public-review-evidence/validate",
        json={
            "scraped_at": "2026-06-01T08:00:00Z",
            "samples": [
                {"url": "https://www.ozon.ru/product/a-1/", "rating": 4.7, "review_count": 120},
                {"url": "https://www.ozon.ru/product/b-2/", "rating": 4.3, "review_count": 80},
            ],
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "PUBLIC_REVIEW_SAMPLE_TOO_SMALL"


def test_public_review_evidence_validate_endpoint_is_read_only_and_returns_supplement():
    response = TestClient(app).post(
        "/api/listing-preflight/public-review-evidence/validate",
        json={
            "scraped_at": "2026-06-01T08:00:00Z",
            "samples": [
                {"url": "https://www.ozon.ru/product/a-1/", "rating": 4.7, "review_count": 120},
                {"url": "https://www.ozon.ru/product/b-2/", "rating": 4.3, "review_count": 80},
                {"url": "https://www.ozon.ru/product/c-3/", "rating": 3.9, "review_count": 40},
            ],
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["read_only"] is True
    assert data["ozon_write_performed"] is False
    assert data["price_write_performed"] is False
    assert data["stock_write_performed"] is False
    assert data["supplement"]["review_rating_source"] == "public_ozon_scrape"
    assert data["supplement"]["review_rating_sample_size"] == 3


def test_public_review_evidence_import_endpoint_uses_formal_persistence(monkeypatch):
    calls = []

    async def fake_import(**kwargs):
        calls.append(kwargs)
        return {
            "success": True,
            "updated": True,
            "product_id": kwargs["product_id"],
            "evidence_sha256": "abc123",
        }

    monkeypatch.setattr("app.routers.listing_preflight.persist_public_review_evidence_payload", fake_import)

    response = TestClient(app).post(
        "/api/listing-preflight/public-review-evidence/import/6",
        json={
            "scraped_at": "2026-06-01T08:00:00Z",
            "samples": [
                {"url": "https://www.ozon.ru/product/a-1/", "rating": 4.7, "review_count": 120},
                {"url": "https://www.ozon.ru/product/b-2/", "rating": 4.3, "review_count": 80},
                {"url": "https://www.ozon.ru/product/c-3/", "rating": 3.9, "review_count": 40},
            ],
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["ozon_write_performed"] is False
    assert data["price_write_performed"] is False
    assert data["stock_write_performed"] is False
    assert data["acceptance_command"]
    assert calls[0]["product_id"] == 6


def test_public_review_evidence_recheck_endpoint_runs_db_only_acceptance(monkeypatch, tmp_path):
    products = [make_product(idx) for idx in range(1, 13)]
    calls = []

    def fake_load_products(db_path, json_paths, limit, include_json_fallback=False):
        calls.append(
            {
                "db_path": db_path,
                "limit": limit,
                "include_json_fallback": include_json_fallback,
            }
        )
        return products

    def fake_write_artifacts(loaded_products, output_dir, evidence_overrides=None):
        return {
            "pass": False,
            "sample_count": len(loaded_products),
            "global_blockers": ["no_operator_accepted_product"],
            "ready_for_guarded_dry_run_count": 0,
            "highest_confidence_product_id": None,
            "evidence_override_applied_count": 0,
        }

    monkeypatch.setattr("app.routers.listing_preflight.OPERATOR_ACCEPTANCE_DIR", tmp_path)
    monkeypatch.setattr("app.routers.listing_preflight.load_acceptance_products", fake_load_products)
    monkeypatch.setattr("app.routers.listing_preflight.write_operator_acceptance_artifacts", fake_write_artifacts)

    response = TestClient(app).post("/api/listing-preflight/public-review-evidence/recheck")

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["read_only"] is True
    assert data["ozon_write_performed"] is False
    assert data["price_write_performed"] is False
    assert data["stock_write_performed"] is False
    assert data["include_json_fallback"] is False
    assert data["ready_for_guarded_dry_run_count"] == 0
    assert calls[0]["include_json_fallback"] is False
