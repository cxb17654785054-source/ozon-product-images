# -*- coding: utf-8 -*-
"""Import validated semi-auto 1688 candidates into local SQLite idempotently."""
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

from sqlalchemy import create_engine  # noqa: E402

from app.database import Base  # noqa: E402
from app.models.collected_product import CollectedProduct  # noqa: E402,F401


DEFAULT_INPUT_PATH = PROJECT_ROOT / "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_new_candidate_input_template.json"
DEFAULT_VALIDATION_REPORT_PATH = (
    PROJECT_ROOT
    / "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_new_candidate_input_validation_report.json"
)
DEFAULT_OUTPUT_PATH = (
    PROJECT_ROOT / "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_new_candidate_import_report.json"
)
DEFAULT_DB_PATH = PROJECT_ROOT / "data/ozon.db"
READY_STATUS = "ready_for_local_import"


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(path)


def _json_text(value: Any, default: Any) -> str:
    if value in (None, ""):
        return json.dumps(default, ensure_ascii=False)
    return json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value


def _float(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _int(value: Any) -> int:
    try:
        return int(float(value or 0))
    except (TypeError, ValueError):
        return 0


def _ensure_schema(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(engine)
    engine.dispose()


def _candidate_to_row(candidate: dict[str, Any]) -> dict[str, Any]:
    images = candidate.get("images") if isinstance(candidate.get("images"), list) else []
    main_image = str(candidate.get("main_image") or (images[0] if images else ""))
    pipeline_result = {
        "source": "semiauto_new_candidate_input",
        "slot": candidate.get("slot"),
        "target_keyword_ru": candidate.get("target_keyword_ru"),
        "source_notes": candidate.get("source_notes", ""),
        "safety_flags": {
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
            "account_write_performed": False,
            "final_upload_performed": False,
            "api_key_or_cookie_read": False,
        },
    }
    return {
        "name": str(candidate.get("name") or f"semiauto candidate slot {candidate.get('slot')}"),
        "category": str(candidate.get("category") or ""),
        "keyword_ru": str(candidate.get("target_keyword_ru") or ""),
        "price_cny": _float(candidate.get("price_cny")),
        "price_range_min": _float(candidate.get("price_cny")),
        "price_range_max": _float(candidate.get("price_cny")),
        "weight_g": _float(candidate.get("weight_g")),
        "length_cm": _float(candidate.get("length_cm")),
        "width_cm": _float(candidate.get("width_cm")),
        "height_cm": _float(candidate.get("height_cm")),
        "sell_price_rub": 0,
        "supplier": str(candidate.get("supplier") or ""),
        "url_1688": str(candidate.get("url_1688") or ""),
        "logistics_type": "express_small",
        "fulfillment": "rfbs",
        "shipping_fee": -1,
        "is_free_shipping": False,
        "main_image": main_image,
        "images": _json_text(images, []),
        "min_order": 1,
        "all_images": _json_text(images, []),
        "description": str(candidate.get("description") or ""),
        "sales_count": _int(candidate.get("sales_count")),
        "sku_options": _json_text(candidate.get("sku_options"), []),
        "sku_prices": _json_text(candidate.get("sku_prices"), []),
        "sku_weights": _json_text(candidate.get("sku_weights"), []),
        "sku_images": _json_text(candidate.get("sku_images"), []),
        "main_sku_name": "",
        "main_sku_price": 0,
        "needs_manual_selection": False,
        "sku_yinliu_flags": _json_text(candidate.get("sku_yinliu_flags"), []),
        "topic_tags": "[]",
        "ozon_attributes": "{}",
        "review_count": 0,
        "page_html": "",
        "api_data": "",
        "price_history": "[]",
        "pipeline_status": "pending",
        "pipeline_result": json.dumps(pipeline_result, ensure_ascii=False),
        "verdict": "unknown",
        "manual_competitors": "[]",
        "collected_at": _utc_now(),
        "updated_at": _utc_now(),
    }


def _insert_candidates(db_path: Path, candidates: list[dict[str, Any]]) -> dict[str, Any]:
    _ensure_schema(db_path)
    inserted_ids: list[int] = []
    skipped_urls: list[str] = []
    with sqlite3.connect(db_path) as con:
        con.row_factory = sqlite3.Row
        for candidate in candidates:
            row = _candidate_to_row(candidate)
            existing = con.execute(
                "select id from collected_products where url_1688 = ? limit 1",
                (row["url_1688"],),
            ).fetchone()
            if existing:
                skipped_urls.append(row["url_1688"])
                continue
            columns = list(row.keys())
            placeholders = ", ".join("?" for _ in columns)
            con.execute(
                f"insert into collected_products ({', '.join(columns)}) values ({placeholders})",
                [row[column] for column in columns],
            )
            inserted_ids.append(int(con.execute("select last_insert_rowid()").fetchone()[0]))
        con.commit()
    return {"inserted_ids": inserted_ids, "skipped_existing_url_1688": skipped_urls}


def import_semiauto_new_candidates(
    input_path: Path = DEFAULT_INPUT_PATH,
    validation_report_path: Path = DEFAULT_VALIDATION_REPORT_PATH,
    db_path: Path = DEFAULT_DB_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
) -> dict[str, Any]:
    """Import only when the validation report has already cleared every candidate."""
    validation_report = _read_json(validation_report_path)
    if validation_report.get("status") != READY_STATUS:
        report = {
            "generated_at": _utc_now(),
            "status": "blocked_by_validation",
            "source_input": str(input_path),
            "source_validation_report": str(validation_report_path),
            "db_path": str(db_path),
            "db_write_performed": False,
            "inserted_count": 0,
            "skipped_existing_count": 0,
            "blockers": ["validation_status_not_ready_for_local_import"],
            "validation_status": validation_report.get("status"),
            "next_step": "fill real 1688 candidate facts and rerun validation before local SQLite import",
            "safety_flags": {
                "ozon_write_performed": False,
                "price_write_performed": False,
                "stock_write_performed": False,
                "warehouse_write_performed": False,
                "account_write_performed": False,
                "final_upload_performed": False,
                "api_key_or_cookie_read": False,
            },
        }
        _write_json_atomic(output_path, report)
        return report

    source = _read_json(input_path)
    candidates = [candidate for candidate in source.get("candidates", []) if isinstance(candidate, dict)]
    result = _insert_candidates(db_path, candidates)
    report = {
        "generated_at": _utc_now(),
        "status": "imported" if result["inserted_ids"] else "already_imported",
        "source_input": str(input_path),
        "source_validation_report": str(validation_report_path),
        "db_path": str(db_path),
        "db_write_performed": bool(result["inserted_ids"]),
        "inserted_count": len(result["inserted_ids"]),
        "inserted_ids": result["inserted_ids"],
        "skipped_existing_count": len(result["skipped_existing_url_1688"]),
        "skipped_existing_url_1688": result["skipped_existing_url_1688"],
        "blockers": [],
        "next_step": "run operator acceptance against local SQLite candidates",
        "safety_flags": {
            "ozon_write_performed": False,
            "price_write_performed": False,
            "stock_write_performed": False,
            "warehouse_write_performed": False,
            "account_write_performed": False,
            "final_upload_performed": False,
            "api_key_or_cookie_read": False,
        },
    }
    _write_json_atomic(output_path, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Import validated semi-auto candidates into local SQLite.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT_PATH)
    parser.add_argument("--validation-report", type=Path, default=DEFAULT_VALIDATION_REPORT_PATH)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()
    report = import_semiauto_new_candidates(
        input_path=args.input,
        validation_report_path=args.validation_report,
        db_path=args.db,
        output_path=args.output,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "db_write_performed": report["db_write_performed"],
                "inserted_count": report["inserted_count"],
                "skipped_existing_count": report["skipped_existing_count"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
