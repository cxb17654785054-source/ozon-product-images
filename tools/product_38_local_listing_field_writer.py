# -*- coding: utf-8 -*-
"""Write the explicitly authorized local listing fields for Product 38 only."""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "ozon.db"
AUTHORIZED_PRODUCT_ID = 38

LOCAL_DESCRIPTION_RU = (
    "Интерактивная миска для медленного кормления собак и кошек. "
    "Помогает питомцу принимать пищу медленнее и спокойнее, делает ежедневное кормление "
    "более размеренным и аккуратным.\n\n"
    "Особенности использования:\n"
    "- подходит для сухого корма;\n"
    "- подходит для ежедневного кормления;\n"
    "- можно использовать для собак и кошек, если формат миски соответствует размеру порции "
    "и привычкам питомца.\n\n"
    "Рекомендации по уходу:\n"
    "- перед первым использованием промойте миску тёплой водой;\n"
    "- после кормления рекомендуется очищать изделие от остатков корма;\n"
    "- регулярная чистка помогает поддерживать миску в аккуратном состоянии.\n\n"
    "Интерактивная форма миски распределяет корм по поверхности и помогает занять питомца "
    "во время еды. Товар представлен без бренда, страна изготовления — Китай."
)

AUTHORIZED_FIELD_VALUES: dict[str, Any] = {
    "sell_price_rub": 735.0,
    "ozon_category_id": 17028673,
    "title_ru_seo": "Миска для медленного кормления",
    "rich_description": LOCAL_DESCRIPTION_RU,
    "keyword_ru": "интерактивная кормушка для собак и кошек",
}

AUTHORIZED_ATTRIBUTE_VALUES: dict[str, Any] = {
    "_type_id": 95189,
    "_required_attribute_ids": [8229, 85, 9048, 4389],
    "8229": {
        "dictionary_value_id": 95189,
        "value": "Миска для животных",
    },
    "85": {
        "dictionary_value_id": 126745801,
        "value": "Нет бренда",
    },
    "9048": "Миска для медленного кормления",
    "4389": {
        "dictionary_value_id": 90296,
        "value": "Китай",
    },
}

AUTHORIZED_OPTIONAL_ATTRIBUTE_VALUES: dict[str, Any] = {
    "5028": {
        "dictionary_value_id": 11878,
        "value": "\u0418\u043d\u0442\u0435\u0440\u0430\u043a\u0442\u0438\u0432\u043d\u0430\u044f",
    },
}

AUTHORIZED_DESCRIPTION_FIELD_VALUES: dict[str, Any] = {
    "rich_description": LOCAL_DESCRIPTION_RU,
}

FIELD_SOURCES: dict[str, str] = {
    "sell_price_rub": "user_explicit_authorization",
    "ozon_category_id": "user_explicit_authorization",
    "title_ru_seo": "local_rule_product_38_title_ru",
    "rich_description": "user_explicit_authorization_product_38_description_quality_lift",
    "description_ru": "user_explicit_authorization_product_38_description_quality_lift",
    "keyword_ru": "local_rule_product_38_keyword_ru",
    "ozon_attributes._type_id": "user_explicit_authorization",
    "ozon_attributes._required_attribute_ids": "user_explicit_authorization",
    "ozon_attributes.8229": "user_explicit_authorization",
    "ozon_attributes.85": "user_explicit_authorization",
    "ozon_attributes.9048": "user_explicit_authorization",
    "ozon_attributes.4389": "user_explicit_authorization",
    "ozon_attributes.5028": "local_product_fact_and_metadata",
}

FIELD_REASONS: dict[str, str] = {
    "sell_price_rub": "Set approved local listing price for Product 38.",
    "ozon_category_id": "Map description_category_id to collected_products.ozon_category_id.",
    "title_ru_seo": "Map title_ru to collected_products.title_ru_seo.",
    "rich_description": "Improve Product 38 Russian description quality and length.",
    "description_ru": "Improve Product 38 Russian description quality and length.",
    "keyword_ru": "Replace corrupted/CJK keyword_ru with approved Russian keyword.",
    "ozon_attributes._type_id": "Store Product 38 type_id in ozon_attributes.",
    "ozon_attributes._required_attribute_ids": "Store required attribute ids for local preflight.",
    "ozon_attributes.8229": "Store required Тип attribute.",
    "ozon_attributes.85": "Store required Бренд attribute.",
    "ozon_attributes.9048": "Store required Название модели attribute.",
    "ozon_attributes.4389": "Store required Страна-изготовитель attribute.",
}


FIELD_REASONS.update({
    "ozon_attributes.5028": (
        "Store optional Vid miski from Product 38 slow-feeder classification "
        "and cached Ozon dictionary."
    ),
})


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse_json_object(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return dict(value)
    if not isinstance(value, str) or not value.strip():
        return {}
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return {}
    return dict(parsed) if isinstance(parsed, dict) else {}


def _fetch_product(con: sqlite3.Connection, product_id: int) -> sqlite3.Row:
    columns = {str(row[1]) for row in con.execute("pragma table_info(collected_products)").fetchall()}
    selected_fields = [
        "id",
        "sell_price_rub",
        "ozon_category_id",
        "title_ru_seo",
        "rich_description",
        "keyword_ru",
        "ozon_attributes",
        "updated_at",
    ]
    if "description_ru" in columns:
        selected_fields.insert(5, "description_ru")
    row = con.execute(
        f"select {', '.join(selected_fields)} from collected_products where id = ?",
        (product_id,),
    ).fetchone()
    if row is None:
        raise ValueError(f"Product {product_id} not found in collected_products")
    return row


def _target_attributes(row: sqlite3.Row) -> dict[str, Any]:
    attributes = _parse_json_object(row["ozon_attributes"])
    attributes.update(AUTHORIZED_ATTRIBUTE_VALUES)
    return attributes


def _target_optional_attributes(row: sqlite3.Row) -> dict[str, Any]:
    attributes = _parse_json_object(row["ozon_attributes"])
    sources = attributes.get("_attribute_sources")
    if not isinstance(sources, dict):
        sources = {}
    attributes.update(AUTHORIZED_OPTIONAL_ATTRIBUTE_VALUES)
    sources["5028"] = {
        "source_type": "local_product_fact_and_metadata",
        "source_field": "Product 38 accepted slow-feeder classification + metadata 5028/11878",
        "confidence": 0.9,
    }
    attributes["_attribute_sources"] = sources
    return attributes


def _diff_item(field: str, old_value: Any, new_value: Any) -> dict[str, Any]:
    return {
        "field": field,
        "old_value": old_value,
        "new_value": new_value,
        "source": FIELD_SOURCES[field],
        "reason": FIELD_REASONS[field],
        "changed": old_value != new_value,
    }


def build_product_38_listing_field_diff(row: sqlite3.Row) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    attributes_before = _parse_json_object(row["ozon_attributes"])
    attributes_after = _target_attributes(row)
    diffs = [
        _diff_item(field, row[field], value)
        for field, value in AUTHORIZED_FIELD_VALUES.items()
    ]
    for key, value in AUTHORIZED_ATTRIBUTE_VALUES.items():
        diffs.append(_diff_item(f"ozon_attributes.{key}", attributes_before.get(key), value))
    return diffs, {
        **AUTHORIZED_FIELD_VALUES,
        "ozon_attributes": json.dumps(attributes_after, ensure_ascii=False, sort_keys=True),
    }


def build_product_38_optional_attribute_diff(row: sqlite3.Row) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    attributes_before = _parse_json_object(row["ozon_attributes"])
    attributes_after = _target_optional_attributes(row)
    diffs = [
        _diff_item(f"ozon_attributes.{key}", attributes_before.get(key), value)
        for key, value in AUTHORIZED_OPTIONAL_ATTRIBUTE_VALUES.items()
    ]
    return diffs, {
        "ozon_attributes": json.dumps(attributes_after, ensure_ascii=False, sort_keys=True),
    }


def build_product_38_description_diff(row: sqlite3.Row) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    description_fields = dict(AUTHORIZED_DESCRIPTION_FIELD_VALUES)
    if "description_ru" in row.keys():
        description_fields["description_ru"] = LOCAL_DESCRIPTION_RU
    diffs = [
        _diff_item(field, row[field], value)
        for field, value in description_fields.items()
    ]
    return diffs, description_fields


def write_product_38_local_listing_fields(
    *,
    db_path: Path = DEFAULT_DB_PATH,
    product_id: int = AUTHORIZED_PRODUCT_ID,
    apply: bool = False,
) -> dict[str, Any]:
    if product_id != AUTHORIZED_PRODUCT_ID:
        raise ValueError("This controlled writer only supports --product-id 38")

    with sqlite3.connect(db_path) as con:
        con.row_factory = sqlite3.Row
        before = _fetch_product(con, product_id)
        diffs, updates = build_product_38_listing_field_diff(before)
        changed_fields = [item["field"] for item in diffs if item["changed"]]

        if apply and changed_fields:
            columns = {str(row[1]) for row in con.execute("pragma table_info(collected_products)").fetchall()}
            set_parts = [f"{field} = ?" for field in AUTHORIZED_FIELD_VALUES]
            values: list[Any] = [updates[field] for field in AUTHORIZED_FIELD_VALUES]
            set_parts.append("ozon_attributes = ?")
            values.append(updates["ozon_attributes"])
            if "updated_at" in columns:
                set_parts.append("updated_at = ?")
                values.append(_utc_now())
            values.append(product_id)
            con.execute(
                f"update collected_products set {', '.join(set_parts)} where id = ?",
                values,
            )
            con.commit()

        after = _fetch_product(con, product_id)

    return {
        "product_id": product_id,
        "mode": "apply" if apply else "dry-run",
        "applied": bool(apply and changed_fields),
        "changed_fields": changed_fields,
        "diff": diffs,
        "before": {key: before[key] for key in before.keys()},
        "after": {key: after[key] for key in after.keys()},
        "safety_flags": {
            "local_db_write_performed": bool(apply and changed_fields),
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
            "account_write_performed": False,
            "external_api_called": False,
            "image_file_read": False,
            "provider_execution": False,
        },
        "sql_scope": "update collected_products set ... where id = ?",
    }


def write_product_38_description_quality(
    *,
    db_path: Path = DEFAULT_DB_PATH,
    product_id: int = AUTHORIZED_PRODUCT_ID,
    apply: bool = False,
) -> dict[str, Any]:
    if product_id != AUTHORIZED_PRODUCT_ID:
        raise ValueError("This controlled writer only supports --product-id 38")

    with sqlite3.connect(db_path) as con:
        con.row_factory = sqlite3.Row
        before = _fetch_product(con, product_id)
        diffs, updates = build_product_38_description_diff(before)
        changed_fields = [item["field"] for item in diffs if item["changed"]]

        if apply and changed_fields:
            columns = {str(row[1]) for row in con.execute("pragma table_info(collected_products)").fetchall()}
            set_parts = [f"{field} = ?" for field in updates]
            values: list[Any] = [updates[field] for field in updates]
            if "updated_at" in columns:
                set_parts.append("updated_at = ?")
                values.append(_utc_now())
            values.append(product_id)
            con.execute(
                f"update collected_products set {', '.join(set_parts)} where id = ?",
                values,
            )
            con.commit()

        after = _fetch_product(con, product_id)

    sql_fields = ", ".join(f"{field} = ?" for field in updates)
    return {
        "product_id": product_id,
        "mode": "apply" if apply else "dry-run",
        "operation": "description_only",
        "applied": bool(apply and changed_fields),
        "description_length": len(LOCAL_DESCRIPTION_RU),
        "changed_fields": changed_fields,
        "diff": diffs,
        "before": {key: before[key] for key in before.keys()},
        "after": {key: after[key] for key in after.keys()},
        "safety_flags": {
            "local_db_write_performed": bool(apply and changed_fields),
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
            "account_write_performed": False,
            "external_api_called": False,
            "image_file_read": False,
            "provider_execution": False,
        },
        "sql_scope": f"update collected_products set {sql_fields} where id = ?",
    }


def write_product_38_optional_attributes(
    *,
    db_path: Path = DEFAULT_DB_PATH,
    product_id: int = AUTHORIZED_PRODUCT_ID,
    apply: bool = False,
) -> dict[str, Any]:
    if product_id != AUTHORIZED_PRODUCT_ID:
        raise ValueError("This controlled writer only supports --product-id 38")

    with sqlite3.connect(db_path) as con:
        con.row_factory = sqlite3.Row
        before = _fetch_product(con, product_id)
        diffs, updates = build_product_38_optional_attribute_diff(before)
        changed_fields = [item["field"] for item in diffs if item["changed"]]

        if apply and changed_fields:
            columns = {str(row[1]) for row in con.execute("pragma table_info(collected_products)").fetchall()}
            set_parts = ["ozon_attributes = ?"]
            values: list[Any] = [updates["ozon_attributes"]]
            if "updated_at" in columns:
                set_parts.append("updated_at = ?")
                values.append(_utc_now())
            values.append(product_id)
            con.execute(
                f"update collected_products set {', '.join(set_parts)} where id = ?",
                values,
            )
            con.commit()

        after = _fetch_product(con, product_id)

    return {
        "product_id": product_id,
        "mode": "apply" if apply else "dry-run",
        "operation": "optional_attributes_only",
        "applied": bool(apply and changed_fields),
        "changed_fields": changed_fields,
        "diff": diffs,
        "before": {key: before[key] for key in before.keys()},
        "after": {key: after[key] for key in after.keys()},
        "safety_flags": {
            "local_db_write_performed": bool(apply and changed_fields),
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
            "account_write_performed": False,
            "external_api_called": False,
            "image_file_read": False,
            "provider_execution": False,
        },
        "sql_scope": "update collected_products set ozon_attributes = ? where id = ?",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Write authorized Product 38 local listing fields.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--product-id", type=int, required=True)
    parser.add_argument("--apply", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--optional-attributes-only", action="store_true")
    mode.add_argument("--description-only", action="store_true")
    args = parser.parse_args()

    if args.description_only:
        report = write_product_38_description_quality(
            db_path=args.db,
            product_id=args.product_id,
            apply=args.apply,
        )
    elif args.optional_attributes_only:
        report = write_product_38_optional_attributes(
            db_path=args.db,
            product_id=args.product_id,
            apply=args.apply,
        )
    else:
        report = write_product_38_local_listing_fields(
            db_path=args.db,
            product_id=args.product_id,
            apply=args.apply,
        )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
