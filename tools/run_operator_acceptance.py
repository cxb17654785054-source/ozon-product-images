# -*- coding: utf-8 -*-
"""Run the professional operator acceptance matrix from local collected data."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.models.collected_product import CollectedProduct  # noqa: E402
from app.services.operator_acceptance import write_operator_acceptance_artifacts  # noqa: E402


DEFAULT_JSON_INPUTS = [
    PROJECT_ROOT.parent / "all_products.json",
    PROJECT_ROOT.parent / "recent_products.json",
    PROJECT_ROOT.parent / "products.json",
    PROJECT_ROOT.parent / "latest_products.json",
    PROJECT_ROOT.parent / "final_check.json",
    PROJECT_ROOT.parent / "product52.json",
    PROJECT_ROOT.parent / "product52_full.json",
    PROJECT_ROOT.parent / "product63.json",
    PROJECT_ROOT.parent / "product65.json",
]


def _json_text(value: Any, default: Any) -> str:
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith("[") or stripped.startswith("{"):
            return stripped
        return json.dumps(value, ensure_ascii=False)
    if value in (None, ""):
        return json.dumps(default, ensure_ascii=False)
    return json.dumps(value, ensure_ascii=False)


def _float(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _int_or_none(value: Any) -> int | None:
    try:
        if value in (None, ""):
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _bool(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _product_from_mapping(raw: dict, fallback_id: int) -> CollectedProduct:
    return CollectedProduct(
        id=int(raw.get("id") or fallback_id),
        name=str(raw.get("name") or raw.get("product_name") or f"collected product {fallback_id}"),
        category=str(raw.get("category") or ""),
        keyword_ru=str(raw.get("keyword_ru") or ""),
        price_cny=_float(raw.get("price_cny")),
        price_range_min=_float(raw.get("price_range_min")),
        price_range_max=_float(raw.get("price_range_max")),
        weight_g=_float(raw.get("weight_g")),
        length_cm=_float(raw.get("length_cm")),
        width_cm=_float(raw.get("width_cm")),
        height_cm=_float(raw.get("height_cm")),
        sell_price_rub=_float(raw.get("sell_price_rub")),
        supplier=str(raw.get("supplier") or ""),
        url_1688=str(raw.get("url_1688") or ""),
        shipping_fee=_float(raw.get("shipping_fee")) if raw.get("shipping_fee") not in (None, "") else -1,
        main_image=str(raw.get("main_image") or ""),
        images=_json_text(raw.get("images"), []),
        description=str(raw.get("description") or ""),
        sales_count=int(_float(raw.get("sales_count"))),
        sku_options=_json_text(raw.get("sku_options"), []),
        sku_prices=_json_text(raw.get("sku_prices"), []),
        sku_weights=_json_text(raw.get("sku_weights"), []),
        sku_images=_json_text(raw.get("sku_images"), []),
        sku_selected_index=_int_or_none(raw.get("sku_selected_index")),
        main_sku_name=str(raw.get("main_sku_name") or ""),
        main_sku_price=_float(raw.get("main_sku_price")),
        needs_manual_selection=_bool(raw.get("needs_manual_selection")),
        sku_yinliu_flags=_json_text(raw.get("sku_yinliu_flags"), []),
        title_ru_seo=raw.get("title_ru_seo"),
        topic_tags=_json_text(raw.get("topic_tags"), []),
        rich_description=raw.get("rich_description"),
        ozon_category_id=_int_or_none(raw.get("ozon_category_id")),
        ozon_attributes=_json_text(raw.get("ozon_attributes"), {}),
        pipeline_status=str(raw.get("pipeline_status") or "pending"),
        pipeline_result=_json_text(raw.get("pipeline_result"), {}),
        verdict=str(raw.get("verdict") or "unknown"),
        manual_competitors=_json_text(raw.get("manual_competitors"), []),
        page_html=str(raw.get("page_html") or ""),
        all_images=_json_text(raw.get("all_images"), []),
        api_data=str(raw.get("api_data") or ""),
    )


def _extract_products_from_json(path: Path) -> list[dict]:
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("products"), list):
        return data["products"]
    if isinstance(data, dict) and isinstance(data.get("product"), dict):
        return [data["product"]]
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    return []


def load_json_products(paths: list[Path], limit: int) -> list[CollectedProduct]:
    products: list[CollectedProduct] = []
    seen_keys: set[str] = set()
    fallback_id = 100000
    for path in paths:
        for raw in _extract_products_from_json(path):
            key = str(raw.get("id") or raw.get("url_1688") or raw.get("name") or fallback_id)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            products.append(_product_from_mapping(raw, fallback_id))
            fallback_id += 1
            if len(products) >= limit:
                return products
    return products


def load_db_products(db_path: Path, limit: int, product_ids: list[int] | None = None) -> list[CollectedProduct]:
    if not db_path.exists() or db_path.stat().st_size == 0:
        return []
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    if product_ids:
        placeholders = ",".join("?" for _ in product_ids)
        rows = con.execute(
            f"select * from collected_products where id in ({placeholders}) order by id",
            tuple(product_ids),
        ).fetchall()
    else:
        rows = con.execute("select * from collected_products order by id limit ?", (limit,)).fetchall()
    return [_product_from_mapping(dict(row), 200000 + idx) for idx, row in enumerate(rows)]


def load_acceptance_products(
    db_path: Path,
    json_paths: list[Path],
    limit: int,
    include_json_fallback: bool = False,
    product_ids: list[int] | None = None,
) -> list[CollectedProduct]:
    """Load DB-backed samples unless legacy JSON fallback is explicitly requested."""
    if product_ids:
        return load_db_products(db_path, len(product_ids), product_ids=product_ids)
    products = load_db_products(db_path, limit)
    if include_json_fallback and len(products) < limit:
        products.extend(load_json_products(json_paths, limit - len(products)))
    return products[:limit]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run professional operator acceptance matrix.")
    parser.add_argument("--db", type=Path, default=PROJECT_ROOT / "data" / "ozon.db")
    parser.add_argument("--json", type=Path, action="append", default=[])
    parser.add_argument(
        "--include-json-fallback",
        action="store_true",
        help="Include legacy JSON samples when DB rows are insufficient. These samples are not DB truth.",
    )
    parser.add_argument("--evidence-overrides", type=Path, default=None)
    parser.add_argument("--limit", type=int, default=12)
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args()

    inputs = args.json or DEFAULT_JSON_INPUTS
    products = load_acceptance_products(
        args.db,
        inputs,
        args.limit,
        include_json_fallback=args.include_json_fallback,
    )

    run_id = datetime.now(UTC).strftime("OA-%Y%m%d%H%M%S")
    output_dir = args.output_dir or PROJECT_ROOT / "data" / "operator_acceptance" / run_id
    evidence_overrides = None
    if args.evidence_overrides:
        evidence_overrides = json.loads(args.evidence_overrides.read_text(encoding="utf-8"))
    report = write_operator_acceptance_artifacts(
        products[: args.limit],
        output_dir,
        evidence_overrides=evidence_overrides,
    )
    print(json.dumps({
        "output_dir": str(output_dir),
        "pass": report["pass"],
        "sample_count": report["sample_count"],
        "global_blockers": report["global_blockers"],
        "ready_for_guarded_dry_run_count": report["ready_for_guarded_dry_run_count"],
        "highest_confidence_product_id": report["highest_confidence_product_id"],
        "evidence_override_applied_count": report["evidence_override_applied_count"],
        "include_json_fallback": args.include_json_fallback,
    }, ensure_ascii=False, indent=2))
    return 0 if report["sample_count"] >= args.limit else 2


if __name__ == "__main__":
    raise SystemExit(main())
