# -*- coding: utf-8 -*-
"""Merge human/browser-collected 1688 candidate facts into the semi-auto input template."""
from __future__ import annotations

import argparse
import json
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


DEFAULT_TEMPLATE_PATH = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_new_candidate_input_template.json"
)
DEFAULT_INTAKE_PATH = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_new_candidate_manual_intake.json"
)
DEFAULT_OUTPUT_PATH = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_new_candidate_input_template.json"
)
DEFAULT_REPORT_PATH = Path(
    "data/operator_acceptance/SEMIAUTO_REACTIVATION_20260609/semiauto_new_candidate_manual_intake_merge_report.json"
)
SAFETY_FLAGS = {
    "ozon_write_performed": False,
    "price_write_performed": False,
    "stock_write_performed": False,
    "warehouse_write_performed": False,
    "account_write_performed": False,
    "final_upload_performed": False,
    "db_write_performed": False,
    "api_key_or_cookie_read": False,
    "seller_backend_browsed": False,
}
MERGE_FIELDS = {
    "name",
    "category",
    "price_cny",
    "weight_g",
    "length_cm",
    "width_cm",
    "height_cm",
    "supplier",
    "url_1688",
    "main_image",
    "images",
    "description",
    "sales_count",
    "sku_options",
    "sku_prices",
    "sku_weights",
    "source_notes",
}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(path)


def build_empty_manual_intake(
    template_path: Path = DEFAULT_TEMPLATE_PATH,
    output_path: Path = DEFAULT_INTAKE_PATH,
) -> dict[str, Any]:
    """Create a paste-ready manual/browser intake file from the current empty template."""
    template = _read_json(template_path)
    candidates: list[dict[str, Any]] = []
    for item in template.get("candidates", []):
        if not isinstance(item, dict):
            continue
        candidates.append(
            {
                "slot": item.get("slot"),
                "target_keyword_ru": item.get("target_keyword_ru"),
                "name": "",
                "category": "",
                "price_cny": None,
                "weight_g": None,
                "length_cm": None,
                "width_cm": None,
                "height_cm": None,
                "supplier": "",
                "url_1688": "",
                "main_image": "",
                "images": [],
                "description": "",
                "sales_count": None,
                "sku_options": [],
                "sku_prices": [],
                "sku_weights": [],
                "source_notes": "paste real 1688 product page/browser facts only",
            }
        )
    intake = {
        "generated_at": _utc_now(),
        "status": "awaiting_manual_or_browser_1688_facts",
        "read_only": True,
        "source_template": str(template_path),
        "candidate_count": len(candidates),
        "instructions": [
            "fill only real 1688 product facts observed on product/detail pages",
            "do not paste Ozon cookies/tokens/session/API keys/passwords",
            "leave unknown fields empty so validation can block them",
        ],
        "candidates": candidates,
        "safety_flags": SAFETY_FLAGS,
    }
    _write_json_atomic(output_path, intake)
    return intake


def _slot_key(item: dict[str, Any]) -> int | None:
    slot = item.get("slot")
    return slot if isinstance(slot, int) and not isinstance(slot, bool) else None


def _merge_candidate(template_item: dict[str, Any], intake_item: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(template_item)
    for field in sorted(MERGE_FIELDS):
        if field in intake_item:
            merged[field] = intake_item[field]
    return merged


def merge_semiauto_new_candidate_intake(
    template_path: Path = DEFAULT_TEMPLATE_PATH,
    intake_path: Path = DEFAULT_INTAKE_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    report_path: Path = DEFAULT_REPORT_PATH,
) -> dict[str, Any]:
    """Merge intake facts into template slots without validating or importing them."""
    template = _read_json(template_path)
    intake = _read_json(intake_path)
    intake_by_slot = {
        slot: item
        for item in intake.get("candidates", [])
        if isinstance(item, dict) and (slot := _slot_key(item)) is not None
    }
    blockers: list[str] = []
    merged_candidates: list[dict[str, Any]] = []
    merged_slots: list[int] = []
    for item in template.get("candidates", []):
        if not isinstance(item, dict):
            blockers.append("template_candidate_must_be_object")
            continue
        slot = _slot_key(item)
        if slot is None:
            blockers.append("template_slot_missing_or_invalid")
            merged_candidates.append(item)
            continue
        intake_item = intake_by_slot.get(slot)
        if intake_item is None:
            merged_candidates.append(item)
            continue
        merged_candidates.append(_merge_candidate(item, intake_item))
        merged_slots.append(slot)

    merged_template = deepcopy(template)
    merged_template["generated_at"] = _utc_now()
    merged_template["status"] = "manual_intake_merged_pending_validation"
    merged_template["candidates"] = merged_candidates
    merged_template["safety_flags"] = {**SAFETY_FLAGS, "db_write_performed": False}
    merged_template["next_validation_step"] = (
        "run tools/validate_semiauto_new_candidate_input.py before any local SQLite import"
    )
    _write_json_atomic(output_path, merged_template)

    report = {
        "generated_at": _utc_now(),
        "status": "merged_pending_validation" if not blockers else "merged_with_blockers",
        "read_only": True,
        "source_template": str(template_path),
        "source_intake": str(intake_path),
        "output_template": str(output_path),
        "merged_slot_count": len(merged_slots),
        "merged_slots": merged_slots,
        "blockers": blockers,
        "next_step": "run tools/validate_semiauto_new_candidate_input.py",
        "safety_flags": SAFETY_FLAGS,
    }
    _write_json_atomic(report_path, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Build or merge semi-auto new candidate manual intake.")
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE_PATH)
    parser.add_argument("--intake", type=Path, default=DEFAULT_INTAKE_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--build-empty", action="store_true")
    args = parser.parse_args()
    if args.build_empty:
        result = build_empty_manual_intake(template_path=args.template, output_path=args.intake)
        summary = {
            "status": result["status"],
            "candidate_count": result["candidate_count"],
            "intake": str(args.intake),
        }
    else:
        result = merge_semiauto_new_candidate_intake(
            template_path=args.template,
            intake_path=args.intake,
            output_path=args.output,
            report_path=args.report,
        )
        summary = {
            "status": result["status"],
            "merged_slot_count": result["merged_slot_count"],
            "report": str(args.report),
        }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
