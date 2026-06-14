# -*- coding: utf-8 -*-
"""Tests for audited manual collected-product dimension repairs."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from tools.repair_collected_product_dimensions_manually import repair_collected_product_dimensions_manually


def _init_db(path: Path) -> None:
    with sqlite3.connect(path) as con:
        con.execute(
            """
            create table collected_products (
                id integer primary key,
                name text,
                length_cm real,
                width_cm real,
                height_cm real,
                updated_at text
            )
            """
        )


def _insert_product(con: sqlite3.Connection, product_id: int) -> None:
    con.execute(
        """
        insert into collected_products (id, name, length_cm, width_cm, height_cm, updated_at)
        values (?, ?, 0, 0, 0, '')
        """,
        (product_id, f"采集商品 {product_id}"),
    )


def _read_dimensions(path: Path, product_id: int) -> dict[str, float]:
    with sqlite3.connect(path) as con:
        con.row_factory = sqlite3.Row
        row = con.execute(
            "select length_cm, width_cm, height_cm from collected_products where id = ?",
            (product_id,),
        ).fetchone()
    return {key: row[key] for key in row.keys()}


def test_applies_manual_dimensions_with_audit_and_is_idempotent(tmp_path):
    db_path = tmp_path / "ozon.db"
    input_path = tmp_path / "manual_dimension_repairs.json"
    output_path = tmp_path / "manual_dimension_repair_report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(con, 47)
    input_path.write_text(
        json.dumps(
            [
                {
                    "product_id": 47,
                    "length_cm": 12,
                    "width_cm": 8,
                    "height_cm": 5,
                    "source_type": "detail_image",
                    "source_note": "详情图第 3 张标注 12 x 8 x 5 cm",
                    "source_image": "https://cbu01.alicdn.com/img/detail.jpg",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    first = repair_collected_product_dimensions_manually(
        db_path=db_path,
        input_path=input_path,
        output_path=output_path,
    )
    second = repair_collected_product_dimensions_manually(
        db_path=db_path,
        input_path=input_path,
        output_path=output_path,
    )

    assert first["status"] == "applied"
    assert first["applied_count"] == 1
    assert first["safety_flags"]["ozon_write_performed"] is False
    assert second["status"] == "unchanged"
    assert second["unchanged_count"] == 1
    assert _read_dimensions(db_path, 47) == {"length_cm": 12, "width_cm": 8, "height_cm": 5}
    assert output_path.exists()


def test_rejects_manual_dimensions_without_source_note(tmp_path):
    db_path = tmp_path / "ozon.db"
    input_path = tmp_path / "manual_dimension_repairs.json"
    output_path = tmp_path / "manual_dimension_repair_report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(con, 48)
    input_path.write_text(
        json.dumps(
            [
                {
                    "product_id": 48,
                    "length_cm": 12,
                    "width_cm": 8,
                    "height_cm": 5,
                    "source_type": "detail_image",
                    "source_note": "",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    try:
        repair_collected_product_dimensions_manually(
            db_path=db_path,
            input_path=input_path,
            output_path=output_path,
        )
    except ValueError as exc:
        assert "source_note is required" in str(exc)
    else:
        raise AssertionError("manual dimension repair without source_note should fail")
