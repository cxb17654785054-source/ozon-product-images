import json
import sqlite3

import pytest

from tools import export_product_38_final_ozon_payload_preview as exporter


def _create_db(path):
    with sqlite3.connect(path) as con:
        con.execute(
            """
            create table collected_products (
                id integer primary key,
                name text,
                category text,
                keyword_ru text,
                sell_price_rub real,
                weight_g real,
                length_cm real,
                width_cm real,
                height_cm real,
                title_ru_seo text,
                rich_description text,
                ozon_category_id integer,
                ozon_attributes text
            )
            """
        )
        con.execute(
            """
            insert into collected_products (
                id,
                name,
                category,
                keyword_ru,
                sell_price_rub,
                weight_g,
                length_cm,
                width_cm,
                height_cm,
                title_ru_seo,
                rich_description,
                ozon_category_id,
                ozon_attributes
            )
            values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                38,
                "slow feeder bowl",
                "pet supplies",
                "интерактивная кормушка для собак и кошек",
                735.0,
                660.0,
                20.0,
                20.0,
                5.0,
                "Миска для медленного кормления",
                "Миска для медленного кормления домашних животных.",
                17028673,
                json.dumps({"_type_id": 95189}, ensure_ascii=False),
            ),
        )
        con.commit()


def _payload():
    return {
        "offer_id": "PLATFORM-38",
        "name": "Миска для медленного кормления",
        "description_category_id": 17028673,
        "type_id": 95189,
        "price": "735",
        "description": "Миска для медленного кормления домашних животных.",
        "attributes": [
            {"id": 8229, "values": [{"dictionary_value_id": 95189, "value": "Миска для животных"}]},
            {"id": 85, "values": [{"dictionary_value_id": 126745801, "value": "Нет бренда"}]},
            {"id": 9048, "values": [{"value": "Миска для медленного кормления"}]},
            {"id": 4389, "values": [{"dictionary_value_id": 90296, "value": "Китай"}]},
        ],
    }


def _audit():
    return {
        "ready_for_dry_run": True,
        "ready_for_high_quality_submit": True,
        "quality_level": "HIGH",
        "score": 100,
        "blockers": [],
        "warnings": [],
    }


def test_exporter_rejects_non_product_38(tmp_path):
    db_path = tmp_path / "ozon.db"
    _create_db(db_path)

    with pytest.raises(ValueError, match="only supports --product-id 38"):
        exporter.build_product_38_final_ozon_payload_preview(
            db_path=db_path,
            output_path=tmp_path / "payload.json",
            product_id=39,
        )


def test_exporter_writes_preview_with_false_execution_guards(monkeypatch, tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "product_38_final_ozon_payload_preview.json"
    _create_db(db_path)
    monkeypatch.setattr(exporter, "build_listing_payload", lambda product, use_ai_enrichment=False: _payload())
    monkeypatch.setattr(exporter, "audit_listing_payload", lambda product, payload: _audit())
    monkeypatch.setattr(exporter, "_source_commit", lambda: "testcommit")
    monkeypatch.setattr(exporter, "_utc_now", lambda: "2026-06-20T00:00:00Z")

    artifact = exporter.build_product_38_final_ozon_payload_preview(
        db_path=db_path,
        output_path=output_path,
        product_id=38,
    )

    assert output_path.exists()
    assert artifact["product_id"] == 38
    assert artifact["source_commit"] == "testcommit"
    assert artifact["payload_generated"] is True
    assert artifact["ready_for_dry_run"] is True
    assert artifact["ready_for_high_quality_submit"] is True
    assert artifact["quality_level"] == "HIGH"
    assert artifact["score"] == 100
    assert artifact["blockers"] == []
    assert artifact["warnings"] == []
    assert artifact["execution_guards"] == {
        "actual_publish_allowed": False,
        "ozon_api_allowed": False,
        "db_write_allowed": False,
        "image_execution_allowed": False,
        "real_adapter_execution_allowed": False,
    }
    assert artifact["safety_scope"]["db_write_performed"] is False
    assert artifact["safety_scope"]["ozon_api_called"] is False
    assert artifact["safety_scope"]["image_read_performed"] is False
    assert artifact["field_summary"]["sell_price_rub"] == 735.0
    assert artifact["field_summary"]["description_category_id"] == 17028673
    assert artifact["field_summary"]["ozon_category_id"] == 17028673
    assert artifact["field_summary"]["type_id"] == 95189
    assert artifact["field_summary"]["title_ru"] == "Миска для медленного кормления"
    assert artifact["field_summary"]["description_ru"]
    assert artifact["field_summary"]["keyword_ru"] == "интерактивная кормушка для собак и кошек"
    assert set(artifact["field_summary"]["required_attributes"]) == {"8229", "85", "9048", "4389"}


def test_exporter_uses_read_only_connection(monkeypatch, tmp_path):
    db_path = tmp_path / "ozon.db"
    output_path = tmp_path / "payload.json"
    _create_db(db_path)
    monkeypatch.setattr(exporter, "build_listing_payload", lambda product, use_ai_enrichment=False: _payload())
    monkeypatch.setattr(exporter, "audit_listing_payload", lambda product, payload: _audit())
    monkeypatch.setattr(exporter, "_source_commit", lambda: "testcommit")

    exporter.build_product_38_final_ozon_payload_preview(
        db_path=db_path,
        output_path=output_path,
        product_id=38,
    )

    with sqlite3.connect(db_path) as con:
        count = con.execute("select count(*) from collected_products").fetchone()[0]
    assert count == 1
