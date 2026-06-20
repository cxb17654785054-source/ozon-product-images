import json
import sqlite3

import pytest

from tools.product_38_local_listing_field_writer import (
    AUTHORIZED_ATTRIBUTE_VALUES,
    LOCAL_DESCRIPTION_RU,
    AUTHORIZED_FIELD_VALUES,
    AUTHORIZED_OPTIONAL_ATTRIBUTE_VALUES,
    write_product_38_description_quality,
    write_product_38_optional_attributes,
    write_product_38_local_listing_fields,
)


def _create_db(path):
    with sqlite3.connect(path) as con:
        con.execute(
            """
            create table collected_products (
                id integer primary key,
                sell_price_rub real,
                ozon_category_id integer,
                title_ru_seo text,
                rich_description text,
                keyword_ru text,
                ozon_attributes text,
                updated_at text
            )
            """
        )
        con.execute(
            """
            insert into collected_products (
                id,
                sell_price_rub,
                ozon_category_id,
                title_ru_seo,
                rich_description,
                keyword_ru,
                ozon_attributes,
                updated_at
            )
            values (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                38,
                0.0,
                None,
                None,
                None,
                "旧 keyword",
                json.dumps({"season": "all"}, ensure_ascii=False),
                "2026-06-01T00:00:00Z",
            ),
        )
        con.execute(
            """
            insert into collected_products (
                id,
                sell_price_rub,
                ozon_category_id,
                title_ru_seo,
                rich_description,
                keyword_ru,
                ozon_attributes,
                updated_at
            )
            values (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                39,
                123.0,
                1,
                "keep",
                "keep",
                "keep",
                "{}",
                "2026-06-01T00:00:00Z",
            ),
        )
        con.commit()


def _fetch(path, product_id):
    with sqlite3.connect(path) as con:
        con.row_factory = sqlite3.Row
        row = con.execute("select * from collected_products where id = ?", (product_id,)).fetchone()
        return {key: row[key] for key in row.keys()}


def test_product_38_writer_dry_run_reports_diff_without_mutating(tmp_path):
    db_path = tmp_path / "ozon.db"
    _create_db(db_path)
    before = _fetch(db_path, 38)

    report = write_product_38_local_listing_fields(db_path=db_path, product_id=38)

    assert report["mode"] == "dry-run"
    assert report["applied"] is False
    assert report["safety_flags"]["local_db_write_performed"] is False
    assert {item["field"] for item in report["diff"]} >= {
        "sell_price_rub",
        "ozon_category_id",
        "title_ru_seo",
        "rich_description",
        "keyword_ru",
        "ozon_attributes._type_id",
        "ozon_attributes.8229",
        "ozon_attributes.85",
        "ozon_attributes.9048",
        "ozon_attributes.4389",
    }
    assert _fetch(db_path, 38) == before


def test_product_38_writer_apply_updates_only_product_38_and_merges_attributes(tmp_path):
    db_path = tmp_path / "ozon.db"
    _create_db(db_path)
    other_before = _fetch(db_path, 39)

    report = write_product_38_local_listing_fields(db_path=db_path, product_id=38, apply=True)

    after = _fetch(db_path, 38)
    attrs = json.loads(after["ozon_attributes"])
    assert report["mode"] == "apply"
    assert report["applied"] is True
    assert report["safety_flags"]["local_db_write_performed"] is True
    for field, expected in AUTHORIZED_FIELD_VALUES.items():
        assert after[field] == expected
    assert attrs["season"] == "all"
    for field, expected in AUTHORIZED_ATTRIBUTE_VALUES.items():
        assert attrs[field] == expected
    assert _fetch(db_path, 39) == other_before


def test_product_38_optional_writer_dry_run_reports_optional_diff_without_mutating(tmp_path):
    db_path = tmp_path / "ozon.db"
    _create_db(db_path)
    before = _fetch(db_path, 38)

    report = write_product_38_optional_attributes(db_path=db_path, product_id=38)

    assert report["mode"] == "dry-run"
    assert report["operation"] == "optional_attributes_only"
    assert report["applied"] is False
    assert report["safety_flags"]["local_db_write_performed"] is False
    assert report["sql_scope"] == "update collected_products set ozon_attributes = ? where id = ?"
    assert {item["field"] for item in report["diff"]} == {"ozon_attributes.5028"}
    assert _fetch(db_path, 38) == before


def test_product_38_optional_writer_apply_updates_only_ozon_attributes(tmp_path):
    db_path = tmp_path / "ozon.db"
    _create_db(db_path)
    before = _fetch(db_path, 38)
    other_before = _fetch(db_path, 39)

    report = write_product_38_optional_attributes(db_path=db_path, product_id=38, apply=True)

    after = _fetch(db_path, 38)
    attrs = json.loads(after["ozon_attributes"])
    assert report["mode"] == "apply"
    assert report["operation"] == "optional_attributes_only"
    assert report["applied"] is True
    assert report["changed_fields"] == ["ozon_attributes.5028"]
    for field in AUTHORIZED_FIELD_VALUES:
        assert after[field] == before[field]
    assert attrs["season"] == "all"
    for field, expected in AUTHORIZED_OPTIONAL_ATTRIBUTE_VALUES.items():
        assert attrs[field] == expected
    assert attrs["_attribute_sources"]["5028"]["source_type"] == "local_product_fact_and_metadata"
    assert _fetch(db_path, 39) == other_before


def test_product_38_description_writer_dry_run_reports_diff_without_mutating(tmp_path):
    db_path = tmp_path / "ozon.db"
    _create_db(db_path)
    before = _fetch(db_path, 38)

    report = write_product_38_description_quality(db_path=db_path, product_id=38)

    assert report["mode"] == "dry-run"
    assert report["operation"] == "description_only"
    assert report["applied"] is False
    assert report["description_length"] == len(LOCAL_DESCRIPTION_RU)
    assert report["safety_flags"]["local_db_write_performed"] is False
    assert report["sql_scope"] == "update collected_products set rich_description = ? where id = ?"
    assert {item["field"] for item in report["diff"]} == {"rich_description"}
    assert _fetch(db_path, 38) == before


def test_product_38_description_writer_apply_updates_only_description_fields(tmp_path):
    db_path = tmp_path / "ozon.db"
    _create_db(db_path)
    with sqlite3.connect(db_path) as con:
        con.execute("alter table collected_products add column description_ru text")
        con.execute("update collected_products set description_ru = ? where id = ?", ("old", 38))
        con.execute("update collected_products set description_ru = ? where id = ?", ("keep", 39))
        con.commit()
    before = _fetch(db_path, 38)
    other_before = _fetch(db_path, 39)

    report = write_product_38_description_quality(db_path=db_path, product_id=38, apply=True)

    after = _fetch(db_path, 38)
    assert report["mode"] == "apply"
    assert report["operation"] == "description_only"
    assert report["applied"] is True
    assert report["changed_fields"] == ["rich_description", "description_ru"]
    assert report["sql_scope"] == (
        "update collected_products set rich_description = ?, description_ru = ? where id = ?"
    )
    assert after["rich_description"] == LOCAL_DESCRIPTION_RU
    assert after["description_ru"] == LOCAL_DESCRIPTION_RU
    for field, value in before.items():
        if field not in {"rich_description", "description_ru", "updated_at"}:
            assert after[field] == value
    assert _fetch(db_path, 39) == other_before


def test_product_38_writer_rejects_non_product_38(tmp_path):
    db_path = tmp_path / "ozon.db"
    _create_db(db_path)

    with pytest.raises(ValueError, match="only supports --product-id 38"):
        write_product_38_local_listing_fields(db_path=db_path, product_id=39, apply=True)

    with pytest.raises(ValueError, match="only supports --product-id 38"):
        write_product_38_optional_attributes(db_path=db_path, product_id=39, apply=True)

    with pytest.raises(ValueError, match="only supports --product-id 38"):
        write_product_38_description_quality(db_path=db_path, product_id=39, apply=True)
