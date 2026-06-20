# -*- coding: utf-8 -*-
"""Tests for collected-products fact gap queue reporting."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from tools.build_semiauto_collection_fact_gap_report import build_semiauto_collection_fact_gap_report


def _init_db(path: Path) -> None:
    with sqlite3.connect(path) as con:
        con.execute(
            """
            create table collected_products (
                id integer primary key,
                name text,
                price_cny real,
                weight_g real,
                length_cm real,
                width_cm real,
                height_cm real,
                min_order integer,
                supplier text,
                url_1688 text,
                main_image text,
                images text,
                all_images text,
                description text,
                rich_description text,
                page_html text,
                api_data text,
                sku_options text,
                sku_prices text,
                sku_weights text
            )
            """
        )


def _insert_product(
    con: sqlite3.Connection,
    product_id: int,
    *,
    price_cny: float = 9.9,
    weight_g: float = 120,
    length_cm: float = 8,
    width_cm: float = 7,
    height_cm: float = 6,
    min_order: int = 1,
    supplier: str = "真实1688供应商",
    url_1688: str | None = None,
    main_image: str = "https://cbu01.alicdn.com/img/example.jpg",
    description: str = "",
    rich_description: str = "",
    page_html: str = "",
    api_data: str = "",
    sku_options: str = "[]",
    sku_prices: str = "[]",
    sku_weights: str = "[]",
) -> None:
    con.execute(
        """
        insert into collected_products (
            id, name, price_cny, weight_g, length_cm, width_cm, height_cm,
            min_order, supplier, url_1688, main_image, images, all_images, description,
            rich_description, page_html, api_data, sku_options, sku_prices, sku_weights
        )
        values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            product_id,
            f"采集商品 {product_id}",
            price_cny,
            weight_g,
            length_cm,
            width_cm,
            height_cm,
            min_order,
            supplier,
            f"https://detail.1688.com/offer/{product_id}.html" if url_1688 is None else url_1688,
            main_image,
            json.dumps([main_image], ensure_ascii=False) if main_image else "[]",
            "[]",
            description,
            rich_description,
            page_html,
            api_data,
            sku_options,
            sku_prices,
            sku_weights,
        ),
    )


def test_fact_gap_report_routes_ready_extraction_manual_and_legacy(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(con, 3)
        _insert_product(
            con,
            15,
            page_html="起批 1 件，重量 120g，包装尺寸 8 x 7 x 6 cm",
            sku_weights=json.dumps([120], ensure_ascii=False),
        )
        _insert_product(con, 16, weight_g=0, description="详情里有尺寸和重量文本")
        _insert_product(
            con,
            17,
            price_cny=0,
            weight_g=0,
            length_cm=0,
            width_cm=0,
            height_cm=0,
            supplier="",
            url_1688="",
            main_image="",
            description="",
        )

    report = build_semiauto_collection_fact_gap_report(db_path=db_path, output_path=output_path)

    assert report["rule"] == "wide_intake_strict_preflight"
    assert report["queues"]["legacy_excluded"] == [3]
    assert report["queues"]["collected_raw"] == [15, 16, 17]
    assert report["queues"]["ready_for_local_import"] == [15]
    assert report["queues"]["needs_fact_extraction"] == [16]
    assert report["queues"]["needs_manual_fact_repair"] == [17]
    extraction_item = next(item for item in report["items"] if item["product_id"] == 16)
    assert extraction_item["missing_facts"] == ["weight_g", "length_cm", "width_cm", "height_cm"]
    assert extraction_item["source_availability"]["description"] is True
    manual_item = next(item for item in report["items"] if item["product_id"] == 17)
    assert set(manual_item["missing_facts"]) == {
        "price_cny",
        "weight_g",
        "length_cm",
        "width_cm",
        "height_cm",
        "supplier",
        "url_1688",
        "image",
    }
    assert report["safety_flags"]["db_write_performed"] is False
    assert output_path.exists()


def test_fact_gap_report_uses_sku_and_detail_sources_for_extraction_queue(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            18,
            length_cm=0,
            sku_options=json.dumps([{"name": "规格", "value": "大号"}], ensure_ascii=False),
            sku_prices=json.dumps([{"price": 12.5}], ensure_ascii=False),
            sku_weights=json.dumps([{"weight_g": 790}], ensure_ascii=False),
            api_data=json.dumps({"detail": "captured"}, ensure_ascii=False),
        )

    report = build_semiauto_collection_fact_gap_report(db_path=db_path, output_path=output_path)

    assert report["queues"]["needs_fact_extraction"] == [18]
    item = report["items"][0]
    assert item["source_availability"]["sku_options"] is True
    assert item["source_availability"]["sku_prices"] is True
    assert item["source_availability"]["sku_weights"] is True
    assert item["source_availability"]["api_data"] is True


def test_fact_gap_report_blocks_polluted_default_weight_without_source_evidence(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(con, 42, weight_g=500, page_html="<html>商品详情无重量</html>")

    report = build_semiauto_collection_fact_gap_report(db_path=db_path, output_path=output_path)

    assert report["queues"]["ready_for_local_import"] == []
    assert report["queues"]["needs_fact_extraction"] == [42]
    item = report["items"][0]
    assert "weight_g_default_500_without_explicit_source" in item["fact_quality_blockers"]
    assert "weight_g" in item["missing_facts"]


def test_fact_gap_report_warns_high_min_order_without_order_source_evidence(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            43,
            min_order=502,
            page_html="<html>库存 502 件，重量 120g，包装尺寸 8 x 7 x 6 cm</html>",
            sku_weights=json.dumps([120], ensure_ascii=False),
        )

    report = build_semiauto_collection_fact_gap_report(db_path=db_path, output_path=output_path)

    assert report["queues"]["ready_for_local_import"] == [43]
    assert report["queues"]["needs_fact_extraction"] == []
    item = report["items"][0]
    assert "min_order_high_without_explicit_source" in item["fact_quality_warnings"]
    assert "min_order_high_without_explicit_source" not in item["fact_quality_blockers"]
    assert "min_order" not in item["missing_facts"]


def test_fact_gap_report_accepts_min_order_evidence_from_api_data_snapshot(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            46,
            min_order=2,
            api_data=json.dumps(
                {
                    "visibleFactSnapshot": {
                        "minOrder": 2,
                        "minOrderText": "2个起批",
                        "minOrderSource": "visible keyword-near text",
                    }
                },
                ensure_ascii=False,
            ),
        )

    report = build_semiauto_collection_fact_gap_report(db_path=db_path, output_path=output_path)

    item = report["items"][0]
    assert "min_order_without_explicit_source" not in item["fact_quality_blockers"]
    assert "min_order_without_explicit_source" not in item["fact_quality_warnings"]
    assert "min_order" not in item["missing_facts"]


def test_fact_gap_report_blocks_complete_values_without_source_backing(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            45,
            price_cny=35,
            weight_g=790,
            min_order=1,
            length_cm=36.5,
            width_cm=26.5,
            height_cm=31,
            sku_options=json.dumps(["木桶款绿色>彩盒装"], ensure_ascii=False),
            sku_prices=json.dumps([35.0], ensure_ascii=False),
            sku_weights="[]",
        )

    report = build_semiauto_collection_fact_gap_report(db_path=db_path, output_path=output_path)

    assert report["queues"]["ready_for_local_import"] == []
    assert report["queues"]["needs_fact_extraction"] == [45]
    item = report["items"][0]
    assert "weight_g_without_explicit_source" in item["fact_quality_blockers"]
    assert "min_order_without_explicit_source" in item["fact_quality_warnings"]
    assert "min_order_without_explicit_source" not in item["fact_quality_blockers"]
    assert "length_cm_without_explicit_source" in item["fact_quality_blockers"]
    assert "width_cm_without_explicit_source" in item["fact_quality_blockers"]
    assert "height_cm_without_explicit_source" in item["fact_quality_blockers"]
    assert set(["weight_g", "length_cm", "width_cm", "height_cm"]).issubset(set(item["missing_facts"]))
    assert "min_order" not in item["missing_facts"]


def test_fact_gap_report_allows_500g_and_high_min_order_with_explicit_source_evidence(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            44,
            weight_g=500,
            min_order=300,
            length_cm=10,
            width_cm=20,
            height_cm=30,
            sku_weights=json.dumps([{"weight_g": 500}], ensure_ascii=False),
            page_html="最小起订量 300 件，重量 500g，包装尺寸 10 x 20 x 30 cm",
        )

    report = build_semiauto_collection_fact_gap_report(db_path=db_path, output_path=output_path)

    assert report["queues"]["ready_for_local_import"] == [44]
    item = report["items"][0]
    assert item["fact_quality_blockers"] == []


def test_fact_gap_report_accepts_mm_triplet_as_cm_dimension_evidence(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            51,
            weight_g=348,
            length_cm=15.5,
            width_cm=13.5,
            height_cm=18.8,
            min_order=1,
            sku_weights=json.dumps([348], ensure_ascii=False),
            api_data=json.dumps(
                {
                    "specSnapshot": [
                        {"key": "包装体积", "value": "155*135*188mm"},
                        {"key": "产品净重", "value": "348g"},
                    ]
                },
                ensure_ascii=False,
            ),
        )

    report = build_semiauto_collection_fact_gap_report(db_path=db_path, output_path=output_path)

    assert report["queues"]["ready_for_local_import"] == [51]
    item = report["items"][0]
    assert item["fact_quality_blockers"] == []
    assert "min_order_without_explicit_source" in item["fact_quality_warnings"]


def test_fact_gap_report_does_not_accept_mm_triplet_stored_as_centimeters(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            52,
            weight_g=800,
            length_cm=90,
            width_cm=90,
            height_cm=315,
            min_order=1,
            sku_weights=json.dumps([800], ensure_ascii=False),
            api_data=json.dumps({"specSnapshot": [{"key": "尺寸", "value": "90*90*315mm"}]}, ensure_ascii=False),
        )

    report = build_semiauto_collection_fact_gap_report(db_path=db_path, output_path=output_path)

    assert report["queues"]["ready_for_local_import"] == []
    item = report["items"][0]
    assert "length_cm_without_explicit_source" in item["fact_quality_blockers"]
    assert "width_cm_without_explicit_source" in item["fact_quality_blockers"]
    assert "height_cm_without_explicit_source" in item["fact_quality_blockers"]


def test_fact_gap_report_routes_capacity_only_dimensions_to_ocr_or_manual_repair(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            47,
            weight_g=125,
            length_cm=0,
            width_cm=0,
            height_cm=0,
            min_order=50,
            page_html="商品件重尺 重量(g) 125，规格 400ml/200ml，50个起批",
            api_data=json.dumps(
                {
                    "productPackInfo": {"fields": {"unitWeight": 0.125}},
                    "visibleFactSnapshot": {"minOrderText": "50个起批"},
                },
                ensure_ascii=False,
            ),
            sku_options=json.dumps(["400ml", "200ml"], ensure_ascii=False),
            sku_weights=json.dumps([125], ensure_ascii=False),
        )

    report = build_semiauto_collection_fact_gap_report(db_path=db_path, output_path=output_path)

    assert report["queues"]["ready_for_local_import"] == []
    assert report["queues"]["needs_fact_extraction"] == [47]
    item = report["items"][0]
    assert item["recommended_repair_path"] == "ocr_or_manual_dimension_repair"
    assert item["non_dimension_capacity_terms_seen"] == ["400ml", "200ml"]
    assert item["missing_facts"] == ["length_cm", "width_cm", "height_cm"]
    assert item["plain_zh"] == "页面有重量/起订强证据，但没有长宽高文字证据；400ml/200ml 这类容量不能当尺寸，需要 OCR 图片或人工补长宽高。"
    assert report["repair_path_counts"]["ocr_or_manual_dimension_repair"] == 1


def test_fact_gap_report_accepts_audited_manual_dimension_evidence(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "report.json"
    manual_report_path = tmp_path / "manual_dimension_repair_report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            48,
            weight_g=125,
            length_cm=12,
            width_cm=8,
            height_cm=5,
            min_order=50,
            page_html="商品件重尺 重量(g) 125，50个起批",
            sku_weights=json.dumps([125], ensure_ascii=False),
        )
    manual_report_path.write_text(
        json.dumps(
            {
                "repairs": [
                    {
                        "product_id": 48,
                        "status": "applied",
                        "values": {"length_cm": 12, "width_cm": 8, "height_cm": 5},
                        "source_type": "detail_image",
                        "source_note": "详情图标注 12 x 8 x 5 cm",
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    report = build_semiauto_collection_fact_gap_report(
        db_path=db_path,
        output_path=output_path,
        manual_dimension_repair_report_path=manual_report_path,
    )

    assert report["queues"]["ready_for_local_import"] == [48]
    item = report["items"][0]
    assert item["fact_quality_blockers"] == []
    assert item["manual_dimension_evidence"]["source_type"] == "detail_image"


def test_fact_gap_report_accepts_audited_manual_min_order_evidence(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "report.json"
    min_order_report_path = tmp_path / "manual_min_order_repair_report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            50,
            weight_g=125,
            length_cm=12,
            width_cm=8,
            height_cm=5,
            min_order=60,
            page_html="商品件重尺 重量(g) 125，包装尺寸 12 x 8 x 5 cm",
            sku_weights=json.dumps([125], ensure_ascii=False),
        )
    min_order_report_path.write_text(
        json.dumps(
            {
                "repairs": [
                    {
                        "product_id": 50,
                        "status": "applied",
                        "min_order": 60,
                        "source_type": "operator_page_review",
                        "source_note": "1688 页面价格区显示 60 个起批",
                        "before": 0,
                        "after": 60,
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    report = build_semiauto_collection_fact_gap_report(
        db_path=db_path,
        output_path=output_path,
        manual_min_order_repair_report_path=min_order_report_path,
    )

    assert report["queues"]["ready_for_local_import"] == [50]
    item = report["items"][0]
    assert item["fact_quality_blockers"] == []
    assert item["manual_min_order_evidence"]["source_type"] == "operator_page_review"


def test_fact_gap_report_accepts_audited_ai_fact_repair_evidence(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "report.json"
    ai_report_path = tmp_path / "semiauto_ai_fact_audited_repair_report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            49,
            weight_g=70,
            length_cm=13,
            width_cm=8.5,
            height_cm=5,
            min_order=60,
            page_html="<html>页面有商品详情，但不含结构化物流数字</html>",
        )
    ai_report_path.write_text(
        json.dumps(
            {
                "repairs": [
                    {
                        "product_id": 49,
                        "field": field,
                        "status": "applied",
                        "source_type": "api_data",
                        "source_note": f"audited SKU selection source for {field}",
                        "after": value,
                    }
                    for field, value in {
                        "weight_g": 70,
                        "min_order": 60,
                        "length_cm": 13,
                        "width_cm": 8.5,
                        "height_cm": 5,
                    }.items()
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    report = build_semiauto_collection_fact_gap_report(
        db_path=db_path,
        output_path=output_path,
        ai_fact_repair_report_path=ai_report_path,
    )

    assert report["queues"]["ready_for_local_import"] == [49]
    item = report["items"][0]
    assert item["fact_quality_blockers"] == []
    assert sorted(item["ai_repair_evidence"]) == ["height_cm", "length_cm", "min_order", "weight_g", "width_cm"]


def test_fact_gap_report_accepts_ai_repair_ledger_when_latest_report_was_overwritten(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "report.json"
    ai_report_path = tmp_path / "semiauto_ai_fact_audited_repair_report.json"
    ai_ledger_path = tmp_path / "semiauto_ai_fact_audited_repair_ledger.jsonl"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            54,
            weight_g=70,
            length_cm=13,
            width_cm=8.5,
            height_cm=5,
            min_order=60,
            page_html="<html>页面有商品详情，但最新报告已经不含本商品</html>",
        )
    ai_report_path.write_text(
        json.dumps({"repairs": [{"product_id": 39, "field": "width_cm", "status": "applied", "after": 10}]}),
        encoding="utf-8",
    )
    ai_ledger_path.write_text(
        json.dumps(
            {
                "product_id": 54,
                "field": "width_cm",
                "status": "applied",
                "source_type": "api_data",
                "source_note": "sku spec table: 宽(cm) -> 8.5",
                "after": 8.5,
            },
            ensure_ascii=False,
        )
        + "\n"
        + "\n".join(
            json.dumps(
                {
                    "product_id": 54,
                    "field": field,
                    "status": "applied",
                    "source_type": "api_data",
                    "source_note": f"audited source for {field}",
                    "after": value,
                },
                ensure_ascii=False,
            )
            for field, value in {"weight_g": 70, "min_order": 60, "length_cm": 13, "height_cm": 5}.items()
        )
        + "\n",
        encoding="utf-8",
    )

    report = build_semiauto_collection_fact_gap_report(
        db_path=db_path,
        output_path=output_path,
        ai_fact_repair_report_path=ai_report_path,
        ai_fact_repair_ledger_path=ai_ledger_path,
    )

    assert report["queues"]["ready_for_local_import"] == [54]
    item = report["items"][0]
    assert item["fact_quality_blockers"] == []
    assert sorted(item["ai_repair_evidence"]) == ["height_cm", "length_cm", "min_order", "weight_g", "width_cm"]


def test_fact_gap_report_accepts_audited_source_repair_evidence(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "report.json"
    source_report_path = tmp_path / "collected_product_fact_source_repair_report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            53,
            weight_g=800,
            length_cm=9,
            width_cm=9,
            height_cm=31.5,
            min_order=1,
            description="尺寸90*90*315",
            sku_weights=json.dumps([800], ensure_ascii=False),
        )
    source_report_path.write_text(
        json.dumps(
            {
                "repaired": [
                    {
                        "product_id": 53,
                        "status": "applied",
                        "repaired_fields": ["length_cm", "width_cm", "height_cm"],
                        "source_fields_used": ["description"],
                        "after": {"weight_g": 800, "min_order": 1, "length_cm": 9, "width_cm": 9, "height_cm": 31.5},
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    report = build_semiauto_collection_fact_gap_report(
        db_path=db_path,
        output_path=output_path,
        source_fact_repair_report_path=source_report_path,
    )

    assert report["queues"]["ready_for_local_import"] == [53]
    item = report["items"][0]
    assert item["fact_quality_blockers"] == []
    assert sorted(item["source_repair_evidence"]) == ["height_cm", "length_cm", "width_cm"]


def test_fact_gap_report_accepts_source_repair_ledger_and_rejects_stale_mismatch(tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "report.json"
    source_report_path = tmp_path / "collected_product_fact_source_repair_report.json"
    source_ledger_path = tmp_path / "collected_product_fact_source_repair_ledger.jsonl"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            55,
            weight_g=800,
            length_cm=9,
            width_cm=9,
            height_cm=31.5,
            min_order=1,
            description="尺寸90*90*315",
            sku_weights=json.dumps([800], ensure_ascii=False),
        )
        _insert_product(
            con,
            56,
            weight_g=800,
            length_cm=10,
            width_cm=9,
            height_cm=31.5,
            min_order=1,
            description="尺寸90*90*315",
            sku_weights=json.dumps([800], ensure_ascii=False),
        )
    source_report_path.write_text(json.dumps({"repaired": []}), encoding="utf-8")
    ledger_item = {
        "status": "applied",
        "repaired_fields": ["length_cm", "width_cm", "height_cm"],
        "source_fields_used": ["description"],
        "after": {"weight_g": 800, "min_order": 1, "length_cm": 9, "width_cm": 9, "height_cm": 31.5},
    }
    source_ledger_path.write_text(
        json.dumps({"product_id": 55, **ledger_item}, ensure_ascii=False)
        + "\n"
        + json.dumps({"product_id": 56, **ledger_item}, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
    )

    report = build_semiauto_collection_fact_gap_report(
        db_path=db_path,
        output_path=output_path,
        source_fact_repair_report_path=source_report_path,
        source_fact_repair_ledger_path=source_ledger_path,
    )

    assert report["queues"]["ready_for_local_import"] == [55]
    stale_item = next(item for item in report["items"] if item["product_id"] == 56)
    assert "length_cm_without_explicit_source" in stale_item["fact_quality_blockers"]
