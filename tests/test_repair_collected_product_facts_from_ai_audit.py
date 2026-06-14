# -*- coding: utf-8 -*-
"""Tests for audited AI fact repairs into local collected products."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from tools.repair_collected_product_facts_from_ai_audit import repair_collected_product_facts_from_ai_audit


def _init_db(path: Path) -> None:
    with sqlite3.connect(path) as con:
        con.execute(
            """
            create table collected_products (
                id integer primary key,
                name text,
                weight_g real,
                min_order integer,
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
        insert into collected_products (
            id, name, weight_g, min_order, length_cm, width_cm, height_cm, updated_at
        )
        values (?, ?, 0, 0, 0, 0, 0, '')
        """,
        (product_id, f"采集商品 {product_id}"),
    )


def _read_product(path: Path, product_id: int) -> dict[str, float]:
    with sqlite3.connect(path) as con:
        con.row_factory = sqlite3.Row
        row = con.execute(
            """
            select weight_g, min_order, length_cm, width_cm, height_cm
            from collected_products
            where id = ?
            """,
            (product_id,),
        ).fetchone()
    return {key: row[key] for key in row.keys()}


def test_applies_validated_ai_fact_repair_and_is_idempotent(tmp_path):
    db_path = tmp_path / "ozon.db"
    input_path = tmp_path / "semiauto_ai_fact_audited_repair_input.json"
    output_path = tmp_path / "semiauto_ai_fact_audited_repair_report.json"
    ledger_path = tmp_path / "semiauto_ai_fact_audited_repair_ledger.jsonl"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(con, 15)
    input_path.write_text(
        json.dumps(
            {
                "status": "ready_for_audited_repair",
                "repairs": [
                    {
                        "product_id": 15,
                        "field": "weight_g",
                        "value": 125,
                        "unit": "g",
                        "confidence": 0.95,
                        "source_type": "api_data",
                        "source_note": "specSnapshot.text: 重量(g)125",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    first = repair_collected_product_facts_from_ai_audit(
        db_path=db_path,
        input_path=input_path,
        output_path=output_path,
        ledger_path=ledger_path,
    )
    second = repair_collected_product_facts_from_ai_audit(
        db_path=db_path,
        input_path=input_path,
        output_path=output_path,
        ledger_path=ledger_path,
    )

    assert first["status"] == "applied"
    assert first["applied_count"] == 1
    assert first["safety_flags"]["ozon_write_performed"] is False
    assert first["safety_flags"]["local_db_write_performed"] is True
    assert second["status"] == "unchanged"
    assert second["unchanged_count"] == 1
    assert _read_product(db_path, 15)["weight_g"] == 125
    assert output_path.exists()
    ledger_entries = [json.loads(line) for line in ledger_path.read_text(encoding="utf-8").splitlines()]
    assert len(ledger_entries) == 2
    assert [entry["status"] for entry in ledger_entries] == ["applied", "unchanged"]
    assert all(entry["product_id"] == 15 and entry["field"] == "weight_g" for entry in ledger_entries)


def test_rejects_ai_repair_without_source_note(tmp_path):
    db_path = tmp_path / "ozon.db"
    input_path = tmp_path / "semiauto_ai_fact_audited_repair_input.json"
    output_path = tmp_path / "semiauto_ai_fact_audited_repair_report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(con, 16)
    input_path.write_text(
        json.dumps(
            {
                "status": "ready_for_audited_repair",
                "repairs": [
                    {
                        "product_id": 16,
                        "field": "width_cm",
                        "value": 8.5,
                        "unit": "cm",
                        "confidence": 0.8,
                        "source_type": "sku_snapshot",
                        "source_note": "",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    try:
        repair_collected_product_facts_from_ai_audit(
            db_path=db_path,
            input_path=input_path,
            output_path=output_path,
        )
    except ValueError as exc:
        assert "source_note is required" in str(exc)
    else:
        raise AssertionError("AI repair without source_note should fail")


def test_rejects_unvalidated_conflicting_repair_shape(tmp_path):
    db_path = tmp_path / "ozon.db"
    input_path = tmp_path / "semiauto_ai_fact_audited_repair_input.json"
    output_path = tmp_path / "semiauto_ai_fact_audited_repair_report.json"
    _init_db(db_path)
    with sqlite3.connect(db_path) as con:
        _insert_product(con, 19)
    input_path.write_text(
        json.dumps(
            {
                "status": "ready_for_audited_repair",
                "repairs": [
                    {
                        "product_id": 19,
                        "field": "weight_g",
                        "value": 120,
                        "unit": "g",
                        "confidence": 0.8,
                        "source_type": "sku_snapshot",
                        "source_note": "SKU A 重量 120g",
                    },
                    {
                        "product_id": 19,
                        "field": "weight_g",
                        "value": 180,
                        "unit": "g",
                        "confidence": 0.8,
                        "source_type": "sku_snapshot",
                        "source_note": "SKU B 重量 180g",
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    try:
        repair_collected_product_facts_from_ai_audit(
            db_path=db_path,
            input_path=input_path,
            output_path=output_path,
        )
    except ValueError as exc:
        assert "conflicting repair values" in str(exc)
    else:
        raise AssertionError("conflicting product-level AI repairs should fail")
