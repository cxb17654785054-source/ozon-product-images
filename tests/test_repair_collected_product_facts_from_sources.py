# -*- coding: utf-8 -*-
"""Tests for local source-based collected-product fact repairs."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from tools.repair_collected_product_facts_from_sources import repair_collected_product_facts_from_sources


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
                sku_weights text,
                updated_at text
            )
            """
        )


def _insert_product(
    con: sqlite3.Connection,
    product_id: int,
    *,
    weight_g: float = 0,
    length_cm: float = 0,
    width_cm: float = 0,
    height_cm: float = 0,
    min_order: int = 0,
    description: str = "",
    rich_description: str = "",
    page_html: str = "",
    api_data: str = "",
    sku_weights: str = "[]",
) -> None:
    main_image = "https://cbu01.alicdn.com/img/example.jpg"
    con.execute(
        """
        insert into collected_products (
            id, name, price_cny, weight_g, length_cm, width_cm, height_cm,
            min_order, supplier, url_1688, main_image, images, all_images, description,
            rich_description, page_html, api_data, sku_options, sku_prices,
            sku_weights, updated_at
        )
        values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            product_id,
            f"采集商品 {product_id}",
            12.5,
            weight_g,
            length_cm,
            width_cm,
            height_cm,
            min_order,
            "真实1688供应商",
            f"https://detail.1688.com/offer/{product_id}.html",
            main_image,
            json.dumps([main_image], ensure_ascii=False),
            "[]",
            description,
            rich_description,
            page_html,
            api_data,
            "[]",
            "[]",
            sku_weights,
            "",
        ),
    )


def _read_facts(path: Path, product_id: int) -> dict[str, float]:
    with sqlite3.connect(path) as con:
        con.row_factory = sqlite3.Row
        row = con.execute(
            "select weight_g, min_order, length_cm, width_cm, height_cm from collected_products where id = ?",
            (product_id,),
        ).fetchone()
    return {key: row[key] for key in row.keys()}


def test_repairs_missing_dimensions_from_api_data_and_sku_weight(tmp_path):
    db_path = tmp_path / "ozon.db"
    report_path = tmp_path / "repair.json"
    gap_path = tmp_path / "gap.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            15,
            api_data=json.dumps({"specSnapshot": {"pairs": [{"key": "包装尺寸", "value": "100*200*300mm"}]}}),
            sku_weights=json.dumps([{"weight_g": 790}], ensure_ascii=False),
        )

    report = repair_collected_product_facts_from_sources(
        db_path=db_path,
        output_path=report_path,
        gap_report_path=gap_path,
    )

    assert report["status"] == "repaired_from_sources"
    assert report["repaired_product_ids"] == [15]
    assert report["safety_flags"]["ozon_write_performed"] is False
    assert report["safety_flags"]["local_db_write_performed"] is True
    assert _read_facts(db_path, 15) == {
        "weight_g": 790,
        "min_order": 0,
        "length_cm": 10,
        "width_cm": 20,
        "height_cm": 30,
    }


def test_does_not_repair_from_unrelated_layout_html(tmp_path):
    db_path = tmp_path / "ozon.db"
    report_path = tmp_path / "repair.json"
    gap_path = tmp_path / "gap.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            16,
            page_html='<canvas width="100" height="40"></canvas><div style="width: 100%; height: 40px"></div>',
        )

    report = repair_collected_product_facts_from_sources(
        db_path=db_path,
        output_path=report_path,
        gap_report_path=gap_path,
    )

    assert report["status"] == "no_source_repairs_available"
    assert report["unrepaired_product_ids"] == [16]
    assert _read_facts(db_path, 16) == {
        "weight_g": 0,
        "min_order": 0,
        "length_cm": 0,
        "width_cm": 0,
        "height_cm": 0,
    }


def test_repairs_dimensions_from_1688_compact_size_weight_table(tmp_path):
    db_path = tmp_path / "ozon.db"
    report_path = tmp_path / "repair.json"
    gap_path = tmp_path / "gap.json"
    _init_db(db_path)
    table_text = (
        "颜色长(cm)宽(cm)高(cm)体积(cm³)重量(g)"
        "蹭毛器【灰色】小号138552070"
        "蹭毛器【灰色】大号15.508562090"
    )
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            18,
            weight_g=120,
            min_order=1,
            api_data=json.dumps({"detail": table_text}, ensure_ascii=False),
        )

    report = repair_collected_product_facts_from_sources(
        db_path=db_path,
        output_path=report_path,
        gap_report_path=gap_path,
    )

    assert report["repaired_product_ids"] == [18]
    assert _read_facts(db_path, 18) == {
        "weight_g": 120,
        "min_order": 1,
        "length_cm": 13,
        "width_cm": 8,
        "height_cm": 5,
    }


def test_repairs_suspicious_default_weight_and_is_idempotent(tmp_path):
    db_path = tmp_path / "ozon.db"
    report_path = tmp_path / "repair.json"
    gap_path = tmp_path / "gap.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            17,
            weight_g=500,
            min_order=1,
            length_cm=11,
            page_html="起批 1 件 length: 11 cm width: 8 cm height: 3 cm netWeight: 200g",
        )

    first = repair_collected_product_facts_from_sources(
        db_path=db_path,
        output_path=report_path,
        gap_report_path=gap_path,
    )
    second = repair_collected_product_facts_from_sources(
        db_path=db_path,
        output_path=report_path,
        gap_report_path=gap_path,
    )

    assert first["repaired_product_ids"] == [17]
    assert second["target_count"] == 0
    assert _read_facts(db_path, 17) == {
        "weight_g": 200,
        "min_order": 1,
        "length_cm": 11,
        "width_cm": 8,
        "height_cm": 3,
    }


def test_does_not_count_same_suspicious_500g_as_repaired(tmp_path):
    db_path = tmp_path / "ozon.db"
    report_path = tmp_path / "repair.json"
    gap_path = tmp_path / "gap.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            19,
            weight_g=500,
            length_cm=11,
            width_cm=8,
            height_cm=3,
            description="页面只有普通商品描述，没有明确重量事实",
        )

    report = repair_collected_product_facts_from_sources(
        db_path=db_path,
        output_path=report_path,
        gap_report_path=gap_path,
    )

    assert report["repaired_product_ids"] == []
    assert report["unrepaired_product_ids"] == [19]
    assert report["unrepaired"][0]["missing_before"] == ["min_order", "weight_g"]
    assert _read_facts(db_path, 19) == {
        "weight_g": 500,
        "min_order": 0,
        "length_cm": 11,
        "width_cm": 8,
        "height_cm": 3,
    }


def test_does_not_repair_logistics_facts_from_plain_description_only(tmp_path):
    db_path = tmp_path / "ozon.db"
    report_path = tmp_path / "repair.json"
    gap_path = tmp_path / "gap.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            38,
            weight_g=790,
            length_cm=36.5,
            width_cm=26.5,
            height_cm=31,
            description="旧插件描述里残留 重量(g) 790 起批 1 件 长 36.5 宽 26.5 高 31",
            api_data="",
            page_html="",
            sku_weights="[]",
        )

    report = repair_collected_product_facts_from_sources(
        db_path=db_path,
        output_path=report_path,
        gap_report_path=gap_path,
    )

    assert report["repaired_product_ids"] == []
    assert report["unrepaired_product_ids"] == [38]
    assert set(report["unrepaired"][0]["fact_quality_blockers"]) == {
        "weight_g_without_explicit_source",
        "length_cm_without_explicit_source",
        "width_cm_without_explicit_source",
        "height_cm_without_explicit_source",
    }
    assert _read_facts(db_path, 38) == {
        "weight_g": 790,
        "min_order": 0,
        "length_cm": 36.5,
        "width_cm": 26.5,
        "height_cm": 31,
    }


def test_ignores_missing_min_order_from_api_visible_snapshot_when_other_facts_are_ready(tmp_path):
    db_path = tmp_path / "ozon.db"
    report_path = tmp_path / "repair.json"
    gap_path = tmp_path / "gap.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            20,
            weight_g=125,
            length_cm=8,
            width_cm=7,
            height_cm=6,
            min_order=0,
            page_html="商品件重尺 重量(g) 125，包装尺寸 8 x 7 x 6 cm",
            api_data=json.dumps(
                {
                    "visibleFactSnapshot": {
                        "minOrder": 50,
                        "minOrderText": "50个起批",
                    },
                    "minOrderEvidence": {
                        "value": 50,
                        "text": "50个起批",
                    },
                },
                ensure_ascii=False,
            ),
            sku_weights=json.dumps([125], ensure_ascii=False),
        )

    report = repair_collected_product_facts_from_sources(
        db_path=db_path,
        output_path=report_path,
        gap_report_path=gap_path,
    )

    assert report["repaired_product_ids"] == []
    assert report["unrepaired_product_ids"] == []
    assert _read_facts(db_path, 20) == {
        "weight_g": 125,
        "min_order": 0,
        "length_cm": 8,
        "width_cm": 7,
        "height_cm": 6,
    }


def test_does_not_repair_min_order_from_plain_description_only(tmp_path):
    db_path = tmp_path / "ozon.db"
    report_path = tmp_path / "repair.json"
    gap_path = tmp_path / "gap.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            21,
            weight_g=125,
            length_cm=8,
            width_cm=7,
            height_cm=6,
            min_order=0,
            description="普通描述里写 50个起批，但不是插件保存的强来源",
            page_html="商品件重尺 重量(g) 125，包装尺寸 8 x 7 x 6 cm",
            sku_weights=json.dumps([125], ensure_ascii=False),
        )

    report = repair_collected_product_facts_from_sources(
        db_path=db_path,
        output_path=report_path,
        gap_report_path=gap_path,
    )

    assert report["repaired_product_ids"] == []
    assert report["unrepaired_product_ids"] == []
    assert _read_facts(db_path, 21)["min_order"] == 0


def test_does_not_repair_weight_from_risky_sku_weights_only(tmp_path):
    db_path = tmp_path / "ozon.db"
    report_path = tmp_path / "repair.json"
    gap_path = tmp_path / "gap.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            122,
            weight_g=0,
            length_cm=8,
            width_cm=7,
            height_cm=6,
            min_order=1,
            page_html="包装信息 商品件重尺 重量(g) 2500 商品详情",
            api_data=json.dumps(
                {
                    "contextFacts": {
                        "productPackInfo": {"fields": {"unitWeight": "2.500"}},
                    }
                },
                ensure_ascii=False,
            ),
            sku_weights=json.dumps([2500], ensure_ascii=False),
        )

    report = repair_collected_product_facts_from_sources(
        db_path=db_path,
        output_path=report_path,
        gap_report_path=gap_path,
    )

    assert report["repaired_product_ids"] == []
    assert _read_facts(db_path, 122)["weight_g"] == 0


def test_does_not_repair_weight_from_pending_weight_fact_status_note(tmp_path):
    db_path = tmp_path / "ozon.db"
    report_path = tmp_path / "repair.json"
    gap_path = tmp_path / "gap.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            123,
            weight_g=0,
            length_cm=8,
            width_cm=7,
            height_cm=6,
            min_order=1,
            page_html="包装信息 商品件重尺 重量(g) 2500 商品详情",
            api_data=json.dumps(
                {
                    "weightFactStatus": {
                        "status": "pending_detail_image_ocr_or_manual_fact",
                        "expected_visible_detail_fact": "净重650g / 毛总750g",
                    },
                    "contextFacts": {
                        "productPackInfo": {"fields": {"unitWeight": "2.500"}},
                    },
                },
                ensure_ascii=False,
            ),
            sku_weights="[]",
        )

    report = repair_collected_product_facts_from_sources(
        db_path=db_path,
        output_path=report_path,
        gap_report_path=gap_path,
    )

    assert report["repaired_product_ids"] == []
    assert _read_facts(db_path, 123)["weight_g"] == 0


def test_repairs_labeled_no_unit_description_dimensions_as_millimeters_when_large(tmp_path):
    db_path = tmp_path / "ozon.db"
    report_path = tmp_path / "repair.json"
    gap_path = tmp_path / "gap.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            22,
            weight_g=860,
            length_cm=13.1,
            width_cm=13.5,
            height_cm=33.8,
            min_order=5,
            description="净重(含底座)0.86产地中国大陆尺寸131*125*338",
            sku_weights=json.dumps([860], ensure_ascii=False),
        )

    report = repair_collected_product_facts_from_sources(
        db_path=db_path,
        output_path=report_path,
        gap_report_path=gap_path,
    )

    assert report["repaired_product_ids"] == [22]
    assert _read_facts(db_path, 22) == {
        "weight_g": 860,
        "min_order": 5,
        "length_cm": 13.1,
        "width_cm": 12.5,
        "height_cm": 33.8,
    }


def test_repairs_existing_centimeter_pollution_from_labeled_mm_description(tmp_path):
    db_path = tmp_path / "ozon.db"
    report_path = tmp_path / "repair.json"
    gap_path = tmp_path / "gap.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            40,
            weight_g=800,
            length_cm=90,
            width_cm=90,
            height_cm=315,
            description="净重(含底座)0.58产地中国大陆尺寸90*90*315",
            sku_weights=json.dumps([800], ensure_ascii=False),
        )

    report = repair_collected_product_facts_from_sources(
        db_path=db_path,
        output_path=report_path,
        gap_report_path=gap_path,
    )

    assert report["repaired_product_ids"] == [40]
    assert _read_facts(db_path, 40) == {
        "weight_g": 800,
        "min_order": 0,
        "length_cm": 9,
        "width_cm": 9,
        "height_cm": 31.5,
    }


def test_labeled_description_dimension_repair_keeps_unchanged_audit_on_rerun(tmp_path):
    db_path = tmp_path / "ozon.db"
    report_path = tmp_path / "repair.json"
    gap_path = tmp_path / "gap.json"
    ledger_path = tmp_path / "collected_product_fact_source_repair_ledger.jsonl"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            40,
            weight_g=800,
            length_cm=90,
            width_cm=90,
            height_cm=315,
            description="净重(含底座)0.58产地中国大陆尺寸90*90*315",
            sku_weights=json.dumps([800], ensure_ascii=False),
        )

    first = repair_collected_product_facts_from_sources(
        db_path=db_path,
        output_path=report_path,
        gap_report_path=gap_path,
        ledger_path=ledger_path,
    )
    second = repair_collected_product_facts_from_sources(
        db_path=db_path,
        output_path=report_path,
        gap_report_path=gap_path,
        ledger_path=ledger_path,
    )

    assert first["repaired"][0]["status"] == "applied"
    assert second["repaired"][0]["status"] == "unchanged"
    assert second["repaired"][0]["repaired_fields"] == ["height_cm", "length_cm", "width_cm"]
    ledger_entries = [json.loads(line) for line in ledger_path.read_text(encoding="utf-8").splitlines()]
    assert len(ledger_entries) == 2
    assert [entry["status"] for entry in ledger_entries] == ["applied", "unchanged"]
    assert all(entry["product_id"] == 40 for entry in ledger_entries)


def test_does_not_repair_two_part_spec_as_full_dimensions(tmp_path):
    db_path = tmp_path / "ozon.db"
    report_path = tmp_path / "repair.json"
    gap_path = tmp_path / "gap.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(
            con,
            41,
            weight_g=500,
            description="产品分类毛皮护理规格13*12货号YL-1264",
            sku_weights="[]",
        )

    report = repair_collected_product_facts_from_sources(
        db_path=db_path,
        output_path=report_path,
        gap_report_path=gap_path,
    )

    assert report["repaired_product_ids"] == []
    assert report["unrepaired_product_ids"] == [41]
    assert _read_facts(db_path, 41)["length_cm"] == 0
