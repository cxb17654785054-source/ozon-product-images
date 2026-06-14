# -*- coding: utf-8 -*-
"""Build an auditable market-evidence override draft from local history DBs.

This script never invents missing Ozon fields. It copies only fields present in
local competitor history and marks gaps that still require Seller evidence.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tools.run_operator_acceptance import DEFAULT_JSON_INPUTS, load_acceptance_products  # noqa: E402

REQUIRED_MARKET_FIELDS = ["search_count", "seller_count", "conversion_rate", "market_avg_price"]
REQUIRED_REVIEW_RISK_FIELDS = ["avg_review_count", "avg_rating"]


def _clean_text(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()


def _load_competitor_rows(db_path: Path) -> list[dict]:
    if not db_path.exists() or db_path.stat().st_size == 0:
        return []
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            """
            select keyword, data_source, competitor_count, avg_price_rub, search_volume, analyzed_at
            from competitor_history
            order by analyzed_at desc
            """
        ).fetchall()
    except sqlite3.Error:
        return []
    return [dict(row) for row in rows]


def _score_match(product, row: dict) -> int:
    keyword = _clean_text(row.get("keyword")).lower()
    if not keyword:
        return 0
    score = 0
    for candidate in [product.keyword_ru, product.name, product.url_1688]:
        text = _clean_text(candidate).lower()
        if not text:
            continue
        if keyword == text:
            score = max(score, 100)
        elif keyword in text or text in keyword:
            score = max(score, 60)
    return score


def _best_row(product, rows: list[dict]) -> tuple[dict | None, int]:
    best = None
    best_score = 0
    for row in rows:
        score = _score_match(product, row)
        if score > best_score:
            best = row
            best_score = score
    return best, best_score


def build_draft(products, competitor_rows: list[dict]) -> dict:
    result = {
        "source": "local_competitor_history_draft",
        "warning": "Draft only. Missing fields must be filled from Ozon Seller before acceptance can pass.",
        "required_market_fields": REQUIRED_MARKET_FIELDS,
        "products": {},
        "unmatched_product_ids": [],
    }
    for product in products:
        row, score = _best_row(product, competitor_rows)
        key = str(product.id)
        if not row or score < 60:
            result["unmatched_product_ids"].append(product.id)
            result["products"][key] = {
                "market_evidence_gaps": REQUIRED_MARKET_FIELDS,
                "note": "No reliable local competitor-history match. Fill all fields from Ozon Seller export.",
            }
            continue

        search_count = int(row.get("search_volume") or 0)
        seller_count = int(row.get("competitor_count") or 0)
        market_avg_price = float(row.get("avg_price_rub") or 0)
        gaps = []
        if search_count <= 0:
            gaps.append("search_count")
        if seller_count <= 0:
            gaps.append("seller_count")
        gaps.append("conversion_rate")
        if market_avg_price <= 0:
            gaps.append("market_avg_price")

        result["products"][key] = {
            "market_evidence": {
                "keyword": row.get("keyword") or product.keyword_ru or product.name,
                "search_count": search_count,
                "seller_count": seller_count,
                "conversion_rate": 0,
                "market_avg_price": market_avg_price,
                "data_source": f"local_competitor_history:{row.get('data_source') or 'unknown'}",
            },
            "market_evidence_gaps": gaps,
            "review_risk_evidence_gaps": REQUIRED_REVIEW_RISK_FIELDS,
            "review_risk_note": (
                "Local competitor history is not verified Ozon Seller review/rating evidence. "
                "Fill review fields only from confirmed Seller export fields."
            ),
            "matched_at": row.get("analyzed_at"),
            "match_score": score,
        }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Build local market evidence override draft.")
    parser.add_argument("--products-db", type=Path, default=PROJECT_ROOT / "data" / "ozon.db")
    parser.add_argument("--competitor-db", type=Path, default=PROJECT_ROOT / "data" / "competitor_history.db")
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "data" / "operator_acceptance" / "local-market-evidence-draft.json")
    parser.add_argument("--limit", type=int, default=12)
    parser.add_argument(
        "--include-json-fallback",
        action="store_true",
        help="Include legacy JSON samples when DB rows are insufficient. These samples are not DB truth.",
    )
    args = parser.parse_args()

    products = load_acceptance_products(
        args.products_db,
        DEFAULT_JSON_INPUTS,
        args.limit,
        include_json_fallback=args.include_json_fallback,
    )
    draft = build_draft(products, _load_competitor_rows(args.competitor_db))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {
        "output": str(args.output),
        "product_count": len(draft["products"]),
        "unmatched_count": len(draft["unmatched_product_ids"]),
        "products_with_complete_market_evidence": sum(
            1 for item in draft["products"].values() if not item.get("market_evidence_gaps")
        ),
        "include_json_fallback": args.include_json_fallback,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
