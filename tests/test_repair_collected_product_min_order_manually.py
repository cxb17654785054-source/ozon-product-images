# -*- coding: utf-8 -*-
"""Tests for audited manual collected-product min-order repairs."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from tools.repair_collected_product_min_order_manually import repair_collected_product_min_order_manually


def _init_db(path: Path) -> None:
    with sqlite3.connect(path) as con:
        con.execute(
            """
            create table collected_products (
                id integer primary key,
                name text,
                min_order integer,
                updated_at text
            )
            """
        )


def _insert_product(con: sqlite3.Connection, product_id: int, min_order: int = 0) -> None:
    con.execute(
        """
        insert into collected_products (id, name, min_order, updated_at)
        values (?, ?, ?, '')
        """,
        (product_id, f"采集商品 {product_id}", min_order),
    )


def _read_min_order(path: Path, product_id: int) -> int:
    with sqlite3.connect(path) as con:
        row = con.execute("select min_order from collected_products where id = ?", (product_id,)).fetchone()
    return int(row[0])


def test_applies_manual_min_order_with_audit_and_is_idempotent(tmp_path):
    db_path = tmp_path / "ozon.db"
    input_path = tmp_path / "manual_min_order_repairs.json"
    output_path = tmp_path / "manual_min_order_repair_report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(con, 19, min_order=0)
    input_path.write_text(
        json.dumps(
            [
                {
                    "product_id": 19,
                    "min_order": 60,
                    "source_type": "operator_page_review",
                    "source_note": "1688 页面价格区显示 60 个起批",
                    "source_url": "https://detail.1688.com/offer/19.html",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    first = repair_collected_product_min_order_manually(
        db_path=db_path,
        input_path=input_path,
        output_path=output_path,
    )
    second = repair_collected_product_min_order_manually(
        db_path=db_path,
        input_path=input_path,
        output_path=output_path,
    )

    assert first["status"] == "applied"
    assert first["applied_count"] == 1
    assert first["safety_flags"]["ozon_write_performed"] is False
    assert second["status"] == "unchanged"
    assert second["unchanged_count"] == 1
    assert _read_min_order(db_path, 19) == 60
    assert output_path.exists()


def test_rejects_manual_min_order_without_source_note(tmp_path):
    db_path = tmp_path / "ozon.db"
    input_path = tmp_path / "manual_min_order_repairs.json"
    output_path = tmp_path / "manual_min_order_repair_report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(con, 20)
    input_path.write_text(
        json.dumps(
            [
                {
                    "product_id": 20,
                    "min_order": 50,
                    "source_type": "operator_page_review",
                    "source_note": "",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    try:
        repair_collected_product_min_order_manually(
            db_path=db_path,
            input_path=input_path,
            output_path=output_path,
        )
    except ValueError as exc:
        assert "source_note is required" in str(exc)
    else:
        raise AssertionError("manual min-order repair without source_note should fail")


def test_rejects_non_integer_min_order(tmp_path):
    db_path = tmp_path / "ozon.db"
    input_path = tmp_path / "manual_min_order_repairs.json"
    output_path = tmp_path / "manual_min_order_repair_report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(con, 21)
    input_path.write_text(
        json.dumps(
            [
                {
                    "product_id": 21,
                    "min_order": 1.5,
                    "source_type": "operator_page_review",
                    "source_note": "页面显示 1.5 个起批",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    try:
        repair_collected_product_min_order_manually(
            db_path=db_path,
            input_path=input_path,
            output_path=output_path,
        )
    except ValueError as exc:
        assert "min_order must be a positive integer" in str(exc)
    else:
        raise AssertionError("manual min-order repair with decimal value should fail")
