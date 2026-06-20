# -*- coding: utf-8 -*-
"""Export the final Product 38 Ozon payload preview from local read-only DB state."""
from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.listing_preflight import audit_listing_payload, build_listing_payload  # noqa: E402
from tools.run_operator_acceptance import _product_from_mapping  # noqa: E402


AUTHORIZED_PRODUCT_ID = 38
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "ozon.db"
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "data" / "operator_acceptance" / "product_38_final_ozon_payload_preview.json"
REQUIRED_ATTRIBUTE_IDS = ("8229", "85", "9048", "4389")


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _source_commit() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=PROJECT_ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return result.stdout.strip() or "unknown"


def _connect_read_only(db_path: Path) -> sqlite3.Connection:
    uri = db_path.resolve().as_posix()
    return sqlite3.connect(f"file:{uri}?mode=ro", uri=True)


def _fetch_product_row(db_path: Path, product_id: int) -> dict[str, Any]:
    if product_id != AUTHORIZED_PRODUCT_ID:
        raise ValueError("This exporter only supports --product-id 38")
    with _connect_read_only(db_path) as con:
        con.row_factory = sqlite3.Row
        row = con.execute("select * from collected_products where id = ?", (product_id,)).fetchone()
    if row is None:
        raise ValueError("Product 38 not found in collected_products")
    return {key: row[key] for key in row.keys()}


def _attribute_lookup(payload: dict[str, Any]) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for item in payload.get("attributes") or []:
        attr_id = item.get("id")
        if attr_id in (None, ""):
            continue
        attr_values = item.get("values") or []
        values[str(attr_id)] = attr_values[0] if attr_values else None
    return values


def _field_summary(row: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    attrs = _attribute_lookup(payload)
    return {
        "sell_price_rub": row.get("sell_price_rub"),
        "description_category_id": payload.get("description_category_id"),
        "ozon_category_id": row.get("ozon_category_id"),
        "type_id": payload.get("type_id"),
        "title_ru": payload.get("name"),
        "title_ru_seo": row.get("title_ru_seo"),
        "description_ru": payload.get("description"),
        "rich_description": row.get("rich_description"),
        "keyword_ru": row.get("keyword_ru"),
        "required_attributes": {attr_id: attrs.get(attr_id) for attr_id in REQUIRED_ATTRIBUTE_IDS},
    }


def build_product_38_final_ozon_payload_preview(
    *,
    db_path: Path = DEFAULT_DB_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    product_id: int = AUTHORIZED_PRODUCT_ID,
) -> dict[str, Any]:
    row = _fetch_product_row(db_path, product_id)
    product = _product_from_mapping(row, product_id)
    payload = build_listing_payload(product, use_ai_enrichment=False)
    audit = audit_listing_payload(product, payload)
    artifact = {
        "product_id": product_id,
        "generated_at": _utc_now(),
        "source_commit": _source_commit(),
        "payload_generated": True,
        "ready_for_dry_run": bool(audit.get("ready_for_dry_run")),
        "ready_for_high_quality_submit": bool(audit.get("ready_for_high_quality_submit")),
        "quality_level": audit.get("quality_level"),
        "score": audit.get("score"),
        "blockers": audit.get("blockers", []),
        "warnings": audit.get("warnings", []),
        "final_payload_preview": payload,
        "field_summary": _field_summary(row, payload),
        "execution_guards": {
            "actual_publish_allowed": False,
            "ozon_api_allowed": False,
            "db_write_allowed": False,
            "image_execution_allowed": False,
            "real_adapter_execution_allowed": False,
        },
        "safety_scope": {
            "db_access": "read_only_single_row",
            "sql_scope": "select * from collected_products where id = ?",
            "ozon_api_called": False,
            "image_read_performed": False,
            "external_api_called": False,
            "db_write_performed": False,
        },
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(artifact, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return artifact


def main() -> int:
    parser = argparse.ArgumentParser(description="Export Product 38 final Ozon payload preview.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--product-id", type=int, required=True)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()

    artifact = build_product_38_final_ozon_payload_preview(
        db_path=args.db,
        output_path=args.output,
        product_id=args.product_id,
    )
    print(json.dumps({
        "artifact": str(args.output),
        "product_id": artifact["product_id"],
        "payload_generated": artifact["payload_generated"],
        "ready_for_dry_run": artifact["ready_for_dry_run"],
        "ready_for_high_quality_submit": artifact["ready_for_high_quality_submit"],
        "quality_level": artifact["quality_level"],
        "score": artifact["score"],
        "blockers": artifact["blockers"],
        "warnings": artifact["warnings"],
        "execution_guards": artifact["execution_guards"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
