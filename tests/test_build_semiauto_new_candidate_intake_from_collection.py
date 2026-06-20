# -*- coding: utf-8 -*-
"""Tests for filling semi-auto candidate input from collected_products."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from tools.build_semiauto_new_candidate_intake_from_collection import (
    build_semiauto_new_candidate_intake_from_collection,
)


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _template(count: int = 12) -> dict:
    return {
        "status": "awaiting_real_1688_candidate_facts",
        "candidate_count": count,
        "excluded_old_product_ids": list(range(3, 15)),
        "candidates": [
            {
                "slot": index,
                "target_keyword_ru": "игрушка кормушка для кошек",
                "name": "",
                "price_cny": None,
                "weight_g": None,
                "length_cm": None,
                "width_cm": None,
                "height_cm": None,
                "supplier": "",
                "url_1688": "",
                "main_image": "",
                "images": [],
            }
            for index in range(1, count + 1)
        ],
        "safety_flags": {
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
            "account_write_performed": False,
            "final_upload_performed": False,
            "db_write_performed": False,
            "api_key_or_cookie_read": False,
            "seller_backend_browsed": False,
        },
    }


def _init_db(path: Path) -> None:
    with sqlite3.connect(path) as con:
        con.execute(
            """
            create table collected_products (
                id integer primary key,
                name text,
                category text,
                price_cny real,
                weight_g real,
                length_cm real,
                width_cm real,
                height_cm real,
                supplier text,
                url_1688 text,
                main_image text,
                images text,
                description text,
                sales_count integer,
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
    url: str | None = None,
    weight_g: float = 120.0,
    length_cm: float = 8.0,
) -> None:
    description = (
        f"真实页面描述 重量 {weight_g:g}g 包装尺寸 {length_cm:g} x 7 x 6 cm"
        if weight_g > 0 and length_cm > 0
        else "真实页面描述"
    )
    con.execute(
        """
        insert into collected_products (
            id, name, category, price_cny, weight_g, length_cm, width_cm, height_cm,
            supplier, url_1688, main_image, images, description, sales_count,
            sku_options, sku_prices, sku_weights
        )
        values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            product_id,
            f"新采集商品 {product_id}",
            "宠物用品",
            9.9,
            weight_g,
            length_cm,
            7,
            6,
            "真实1688供应商",
            url or f"https://detail.1688.com/offer/{product_id}.html",
            "https://cbu01.alicdn.com/img/example.jpg",
            json.dumps(["https://cbu01.alicdn.com/img/example.jpg"], ensure_ascii=False),
            description,
            10,
            json.dumps([f"包装尺寸 {length_cm:g} x 7 x 6 cm"], ensure_ascii=False) if length_cm > 0 else "[]",
            "[]",
            json.dumps([weight_g], ensure_ascii=False) if weight_g > 0 else "[]",
        ),
    )


def test_builds_ready_template_from_12_complete_new_collection_rows(tmp_path):
    db_path = tmp_path / "ozon.db"
    template_path = tmp_path / "template.json"
    output_path = tmp_path / "output.json"
    report_path = tmp_path / "report.json"
    _init_db(db_path)
    _write_json(template_path, _template())
    with sqlite3.connect(db_path) as con:
        for product_id in range(15, 27):
            _insert_product(con, product_id)

    report = build_semiauto_new_candidate_intake_from_collection(
        db_path=db_path,
        template_path=template_path,
        output_path=output_path,
        report_path=report_path,
    )

    output = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["status"] == "collection_intake_ready_for_validation"
    assert report["filled_slot_count"] == 12
    assert report["filled_product_ids"] == list(range(15, 27))
    assert output["candidates"][0]["product_id"] == 15
    assert output["candidates"][0]["target_keyword_ru"] == "игрушка кормушка для кошек"
    assert output["safety_flags"]["db_write_performed"] is False


def test_blocks_incomplete_dimensions_and_duplicate_urls(tmp_path):
    db_path = tmp_path / "ozon.db"
    template_path = tmp_path / "template.json"
    output_path = tmp_path / "output.json"
    report_path = tmp_path / "report.json"
    _init_db(db_path)
    _write_json(template_path, _template())
    with sqlite3.connect(db_path) as con:
        _insert_product(con, 15, length_cm=0)
        _insert_product(con, 16, url="https://detail.1688.com/offer/dup.html")
        _insert_product(con, 17, url="https://detail.1688.com/offer/dup.html")

    report = build_semiauto_new_candidate_intake_from_collection(
        db_path=db_path,
        template_path=template_path,
        output_path=output_path,
        report_path=report_path,
    )

    output = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["status"] == "collection_intake_incomplete"
    assert report["filled_product_ids"] == [16]
    assert report["missing_ready_candidate_count"] == 11
    blocked_15 = next(item for item in report["blocked_new_rows"] if item["product_id"] == 15)
    assert "length_cm_missing" in blocked_15["blockers"]
    assert any(item["product_id"] == 17 and "duplicate_url_1688" in item["blockers"] for item in report["blocked_new_rows"])
    assert output["candidates"][0]["product_id"] == 16
    assert output["candidates"][1]["name"] == ""


def test_blocks_polluted_default_weight_from_collection_gap_report(tmp_path):
    db_path = tmp_path / "ozon.db"
    template_path = tmp_path / "template.json"
    output_path = tmp_path / "output.json"
    report_path = tmp_path / "report.json"
    gap_report_path = tmp_path / "gap.json"
    _init_db(db_path)
    _write_json(template_path, _template())
    with sqlite3.connect(db_path) as con:
        _insert_product(con, 15, weight_g=500)
        con.execute("update collected_products set description = ?, sku_weights = ? where id = 15", ("真实页面描述", "[]"))

    report = build_semiauto_new_candidate_intake_from_collection(
        db_path=db_path,
        template_path=template_path,
        output_path=output_path,
        report_path=report_path,
        gap_report_path=gap_report_path,
    )

    output = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["filled_product_ids"] == []
    assert report["missing_ready_candidate_count"] == 12
    assert any(
        item["product_id"] == 15 and "weight_g_default_500_without_explicit_source" in item["blockers"]
        for item in report["blocked_new_rows"]
    )
    assert output["candidates"][0]["name"] == ""
