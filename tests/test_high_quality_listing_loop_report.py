import json

from tools.build_high_quality_listing_loop_report import build_high_quality_listing_loop_report


def _write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_high_quality_listing_loop_report_requires_recommend_click_conversion_and_safety(tmp_path):
    run_id = "LP-7-TEST"
    package_dir = tmp_path / "listing_preflight" / run_id
    optimization = {
        "keyword_plan": {
            "primary_keyword": "игрушка для собак",
            "primary_keyword_source": "ozon_seller_evidence",
            "search_volume_backed": True,
            "search_volume_evidence_source": "ozon_seller",
        },
        "title_quality": {
            "passed": True,
            "primary_keyword_at_front": True,
        },
        "attribute_package": {
            "professional_completeness_percent": 100,
        },
        "listing_fact_package": {
            "passed": True,
        },
        "image_plan": {
            "hero_image": {
                "prompt": "Product: игрушка для собак, high-end professional product photography",
                "overlay_text_terms": ["игрушка для собак"],
            },
            "detail_images": [
                {"type": "selling_point"},
                {"type": "size"},
                {"type": "scenario"},
                {"type": "comparison"},
            ],
        },
        "content_keyword_alignment": {
            "passed": True,
        },
        "recommendation_evidence": {
            "recommendation": "recommend",
            "top_recommend_reasons": [{"code": "market_demand_supported"}],
            "next_operator_action": "run_guarded_preflight",
        },
    }
    _write_json(
        package_dir / "preflight_report.json",
        {
            "product_id": 7,
            "score": 100,
            "quality_level": "HIGH",
            "ready_for_high_quality_submit": True,
            "operational_optimization": optimization,
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
        },
    )
    _write_json(package_dir / "operational_package.json", {"package_version": "1.0.0"})
    _write_json(package_dir / "payload.json", {"items": [{"attributes": [{"id": 85, "values": [{"value": "Нет бренда"}]}]}]})
    _write_json(
        package_dir / "guarded_submit_dry_run.json",
        {
            "success": True,
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
            "no_stock_mutation": True,
        },
    )
    acceptance_report = tmp_path / "operator_acceptance_report.json"
    _write_json(
        acceptance_report,
        {
            "pass": True,
            "ready_for_guarded_dry_run_count": 1,
            "highest_confidence_product_id": 7,
        },
    )

    report = build_high_quality_listing_loop_report(
        run_id,
        preflight_dir=tmp_path / "listing_preflight",
        acceptance_report=acceptance_report,
        output=tmp_path / "loop_report.json",
    )

    assert report["closed_loop_passed"] is True
    assert report["checks"]["recommendation"]["passed"] is True
    assert report["checks"]["click"]["passed"] is True
    assert report["checks"]["conversion"]["passed"] is True
    assert report["checks"]["safety"]["passed"] is True
    assert report["ozon_write_performed"] is False
    assert (tmp_path / "loop_report.json").exists()


def test_high_quality_listing_loop_report_blocks_stock_payload_keys(tmp_path):
    run_id = "LP-7-TEST"
    package_dir = tmp_path / "listing_preflight" / run_id
    _write_json(
        package_dir / "preflight_report.json",
        {
            "product_id": 7,
            "ready_for_high_quality_submit": True,
            "operational_optimization": {
                "keyword_plan": {"search_volume_backed": True},
                "title_quality": {"passed": True, "primary_keyword_at_front": True},
                "attribute_package": {"professional_completeness_percent": 100},
                "listing_fact_package": {"passed": True},
                "image_plan": {"hero_image": {"prompt": "ok", "overlay_text_terms": ["ok"]}, "detail_images": [{}, {}, {}, {}]},
                "content_keyword_alignment": {"passed": True},
                "recommendation_evidence": {"recommendation": "recommend"},
            },
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
        },
    )
    _write_json(package_dir / "operational_package.json", {})
    _write_json(package_dir / "payload.json", {"items": [{"stock": 1}]})
    _write_json(
        package_dir / "guarded_submit_dry_run.json",
        {
            "success": True,
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
            "no_stock_mutation": True,
        },
    )

    report = build_high_quality_listing_loop_report(run_id, preflight_dir=tmp_path / "listing_preflight")

    assert report["closed_loop_passed"] is False
    assert report["checks"]["safety"]["passed"] is False
    assert report["checks"]["safety"]["forbidden_payload_keys"] == ["stock"]
